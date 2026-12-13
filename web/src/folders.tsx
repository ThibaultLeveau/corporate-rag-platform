import { useState, type DragEvent } from "react";
import {
  Archive,
  CalendarClock,
  ChevronDown,
  ChevronRight,
  Ellipsis,
  Files,
  Folder,
  FolderOpen,
  FolderTree,
} from "lucide-react";
import { api, read, useLoad, type Org, type Model } from "./client";
import { useText } from "./i18n";
import { scopeKey, scopeOf, useRefresh } from "./knowledge";
import { Loading } from "./shared";

export type Directory = Model["Folder"];
export type Option = { key: string; label: string };
export type Focus = {
  scope: string;
  folder: string;
  recursive: boolean;
  selected: string[];
};

async function pages<T>(
  get: (offset: number) => Promise<{ total: number; items: T[] }>,
) {
  const all: T[] = [];
  for (;;) {
    const { items, total } = await get(all.length);
    all.push(...items);
    if (!items.length || all.length >= total) return all;
  }
}
export function useFolders(org: Org, scope = "", archived = false) {
  const state = useLoad(
    () =>
      pages((offset) =>
        read(
          api.GET("/api/v1/organizations/{org_id}/folders", {
            params: {
              path: { org_id: org.id },
              query: { ...scopeOf(scope), offset, limit: 100, archived },
            },
          }),
        ),
      ),
    JSON.stringify([org.id, scope, archived]),
  );
  useRefresh(state.reload);
  return state;
}
export function useTags(
  org: Org,
  scope: string,
  folder: string,
  recursive: boolean,
  archived: boolean,
) {
  const query = {
    ...scopeOf(scope),
    folder_id: folder || undefined,
    include_subfolders: !!folder && recursive,
  };
  const state = useLoad<string[]>(
    () =>
      archived
        ? Promise.resolve([])
        : pages((offset) =>
            read(
              api.GET("/api/v1/organizations/{org_id}/library/tags", {
                params: {
                  path: { org_id: org.id },
                  query: { ...query, offset, limit: 100 },
                },
              }),
            ),
          ),
    JSON.stringify([org.id, query, archived]),
  );
  useRefresh(state.reload);
  return state;
}
export function folderTrail(items: Directory[], id: string) {
  const path: Directory[] = [];
  let node = items.find((n) => n.id === id);
  while (node && path.length < 12) {
    path.unshift(node);
    const parent = node.parent_id;
    node = items.find((n) => n.id === parent);
  }
  return path;
}
export function FolderChoice({
  items,
  options,
  folder,
  change,
  disabled = false,
  root,
  hideLabel = false,
}: {
  hideLabel?: boolean;
  items: Directory[];
  options?: Option[];
  folder: string;
  change: (id: string) => void;
  disabled?: boolean;
  root: string;
}) {
  const { t } = useText();
  return (
    <label>
      {!hideLabel && t.folderLabel}
      <select
        aria-label={t.chooseFolder}
        disabled={disabled}
        value={folder}
        onChange={(e) => change(e.target.value)}
      >
        <option value="">{root}</option>
        {folder && !items.some((n) => n.id === folder) && (
          <option disabled value={folder}>
            {t.not_found}
          </option>
        )}
        {items.map((n) => {
          const prefix = options?.find((o) => o.key === scopeKey(n))?.label;
          return (
            <option key={n.id} value={n.id}>
              {prefix ? prefix + " · " : ""}
              {folderTrail(items, n.id)
                .map((f) => f.name)
                .join(" / ")}
            </option>
          );
        })}
      </select>
    </label>
  );
}
export function Recursive({
  checked,
  change,
  disabled,
}: {
  checked: boolean;
  change: (value: boolean) => void;
  disabled?: boolean;
}) {
  const { t } = useText();
  return (
    <label className="check recursive">
      <input
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(e) => change(e.target.checked)}
      />
      {t.subfolders}
    </label>
  );
}

export function FolderRail({
  state,
  options,
  folder,
  archived,
  editing,
  reviews,
  choose,
  actions,
  drag,
  drop,
}: {
  state: ReturnType<typeof useFolders>;
  options: Option[];
  folder: string;
  archived: boolean;
  editing: boolean;
  reviews: () => void;
  choose: (id: string, archive: boolean) => void;
  actions: (folder: Directory) => void;
  drag: (e: DragEvent, folder: Directory) => void;
  drop: (e: DragEvent, target: Directory) => void;
}) {
  const { t } = useText();
  const [closed, collapse] = useState<string[]>([]),
    [over, hover] = useState("");
  const [shown, show] = useState(false);
  const items = state.value ?? [];
  const label =
    items.find((n) => n.id === folder)?.name ??
    (folder ? t.not_found : archived ? t.archives : t.allDocs);
  function visit(id: string, archive = false) {
    choose(id, archive);
    show(false);
  }
  function children(parent: string | null, depth: number): React.ReactNode {
    return items
      .filter((n) => (archived ? null : n.parent_id) === parent)
      .map((node) => {
        const nested = !archived && items.some((n) => n.parent_id === node.id),
          expanded = !closed.includes(node.id);
        const active = folder === node.id;
        const Icon = active ? FolderOpen : Folder;
        const audience = options.find((o) => o.key === scopeKey(node))?.label;
        return (
          <li key={node.id}>
            <div
              className={
                "folderLine" +
                (active ? " current" : "") +
                (over === node.id ? " dragOver" : "")
              }
              draggable={node.editable && !archived}
              onDragStart={(e) => drag(e, node)}
              onDragOver={(e) => {
                if (node.editable && !archived) {
                  e.preventDefault();
                  hover(node.id);
                }
              }}
              onDragLeave={(e) => {
                if (
                  !e.currentTarget.contains(
                    e.relatedTarget instanceof Node ? e.relatedTarget : null,
                  )
                )
                  hover("");
              }}
              onDrop={(e) => {
                e.preventDefault();
                e.stopPropagation();
                hover("");
                if (node.editable && !archived) drop(e, node);
              }}
            >
              {nested ? (
                <button
                  className="disclose"
                  aria-expanded={expanded}
                  aria-label={t.subfolders + " · " + node.name}
                  onClick={() =>
                    collapse(
                      expanded
                        ? [...closed, node.id]
                        : closed.filter((id) => id !== node.id),
                    )
                  }
                >
                  {expanded ? <ChevronDown /> : <ChevronRight />}
                </button>
              ) : (
                <span className="indent" />
              )}
              <button
                className="folderEntry"
                aria-label={
                  (archived ? t.releaseItems + " · " : "") + node.name
                }
                aria-current={active ? "location" : undefined}
                title={node.name + " · " + audience}
                onClick={() => (archived ? actions(node) : visit(node.id))}
              >
                <Icon />
                <span>
                  {node.name}
                  {!depth && (
                    <small>{scopeKey(node) ? audience : t.common}</small>
                  )}
                </span>
              </button>
              {node.editable && !archived && (
                <button
                  className="folderMore"
                  aria-label={t.folderOptions + " · " + node.name}
                  onClick={() => actions(node)}
                >
                  <Ellipsis />
                </button>
              )}
            </div>
            {nested && expanded && depth < 12 && (
              <ul>{children(node.id, depth + 1)}</ul>
            )}
          </li>
        );
      });
  }
  return (
    <nav className="folderRail box" aria-label={t.folders}>
      <button
        className="folderToggle"
        aria-expanded={shown}
        aria-label={t.browseFolders}
        onClick={() => show(!shown)}
      >
        <FolderTree />
        <span>{label}</span>
        <ChevronDown />
      </button>
      <div className={"folderMenu" + (shown ? " shown" : "")}>
        <button
          className="railItem"
          aria-pressed={!folder && !archived}
          onClick={() => visit("")}
        >
          <Files />
          {t.allDocs}
        </button>
        {editing && (
          <button className="railItem" onClick={reviews}>
            <CalendarClock />
            {t.maintenance}
          </button>
        )}
        {editing && (
          <button
            className="railItem"
            aria-pressed={archived}
            onClick={() => visit("", true)}
          >
            <Archive />
            {t.archives}
          </button>
        )}
        <h2>{archived ? t.archives : t.folders}</h2>
        {!state.value ? (
          <Loading state={state} />
        ) : items.length ? (
          <ul>{children(null, 0)}</ul>
        ) : (
          <p>{t.noFolders}</p>
        )}
      </div>
    </nav>
  );
}
