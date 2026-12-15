import { useState, type DragEvent } from "react";
import {
  Archive,
  Clock3,
  CalendarCheck2,
  FilePenLine,
  ScanText,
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
import { Pager, scopeKey, scopeOf, useRefresh } from "./knowledge";
import type { View } from "./catalogue";
import { Loading } from "./shared";

export type Directory = Model["Folder"];
export type Option = {
  key: string;
  label: string;
  path?: string;
  parentPath?: string;
};
export type Focus = {
  scope: string;
  folder: string;
  recursive: boolean;
  selected: string[];
};

export function selectionOf(focus: Focus) {
  return {
    ...scopeOf(focus.scope),
    folder_id: focus.folder || undefined,
    include_subfolders: !!focus.folder && focus.recursive,
    document_ids: focus.selected.length ? focus.selected : undefined,
  };
}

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
const endpoint = "/api/v1/organizations/{org_id}/folders";
export function useFolders(org: Org, scope = "", withRoots = false) {
  function load(roots: boolean) {
    return pages((offset) =>
      read(
        api.GET(endpoint, {
          params: {
            path: { org_id: org.id },
            query: { ...scopeOf(scope), offset, limit: 100, roots },
          },
        }),
      ),
    );
  }
  const state = useLoad(
    async () =>
      withRoots
        ? (await Promise.all([load(true), load(false)])).flat()
        : load(false),
    JSON.stringify([org.id, scope, withRoots]),
  );
  useRefresh(state.reload);
  return state;
}
export function useFolderPath(org: Org, scope: string, folder: string) {
  const [revision, update] = useState(0);
  const state = useLoad<Model["FolderPath"]>(
    () =>
      folder
        ? read(
            api.GET("/api/v1/organizations/{org_id}/folders/{folder_id}", {
              params: {
                path: { org_id: org.id, folder_id: folder },
                query: scopeOf(scope),
              },
            }),
          )
        : Promise.resolve({ trail: [], audience_path: [] }),
    JSON.stringify([org.id, scope, folder]),
  );
  useRefresh(state.reload);
  return {
    ...state,
    revision,
    reload: () => {
      update((n) => n + 1);
      state.reload();
    },
  };
}
export function folderTrail(items: Directory[], id: string) {
  const path: Directory[] = [];
  let node = items.find((n) => n.id === id);
  while (node && path.length < 13) {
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
          if (n.root)
            return (
              <option key={n.id} value={n.id}>
                {scopeKey(n) ? prefix : t.commonOnly}
              </option>
            );
          return (
            <option key={n.id} value={n.id}>
              {prefix ? prefix + " · " : ""}
              {folderTrail(items, n.id)
                .filter((f) => !f.root)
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
    <label
      className="check recursive"
      title={checked ? t.directOnly : t.subfolders}
    >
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
  org,
  scope,
  state,
  options,
  folder,
  archived,
  editing,
  view,
  switchView,
  drafts,
  reviews,
  choose,
  actions,
  drag,
  drop,
}: {
  org: Org;
  scope: string;
  state: ReturnType<typeof useFolderPath>;
  options: Option[];
  folder: string;
  archived: boolean;
  editing: boolean;
  view: View;
  switchView: (view: View) => void;
  drafts: () => void;
  reviews: () => void;
  choose: (id: string, archive: boolean) => void;
  actions: (folder: Directory) => void;
  drag: (e: DragEvent, folder: Directory) => void;
  drop: (e: DragEvent, target: Directory) => void;
}) {
  const { t } = useText();
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [over, hover] = useState("");
  const [shown, show] = useState(false);
  const activePath = state.value?.trail ?? [];
  const selected = activePath.at(-1);
  function name(node: Directory) {
    return node.root && !scopeKey(node) ? t.commonOnly : node.name;
  }
  const titles = {
    all: t.allDocs,
    recent: t.catalogueRecent,
    attention: t.catalogueAttention,
    due: t.catalogueReview,
  };
  function showView(next: View) {
    switchView(next);
    show(false);
  }
  const label = selected
    ? name(selected)
    : folder
      ? state.error
        ? t.not_found
        : t.loading
      : archived
        ? t.catalogueArchive
        : titles[view];
  function visit(id: string, archive = false) {
    setExpanded((prev) => ({
      ...prev,
      ...Object.fromEntries(activePath.map((n) => [n.id, true])),
      [id]: true,
    }));
    choose(id, archive);
    show(false);
  }
  function children(
    parent: string | undefined,
    depth: number,
  ): React.ReactNode {
    return (
      <FolderLevel
        key={JSON.stringify([org.id, scope, archived, parent])}
        org={org}
        scope={scope}
        parent={parent}
        archived={archived}
        revision={state.revision}
        render={(node) => {
          const nested = !archived && node.has_children,
            opened =
              expanded[node.id] ?? activePath.some((n) => n.id === node.id);
          const active = folder === node.id;
          const Icon = active ? FolderOpen : Folder;
          const option = options.find((o) => o.key === scopeKey(node));
          const audience = node.root
            ? [node.team_id ? t.team : t.branch, option?.parentPath]
                .filter(Boolean)
                .join(" · ")
            : option?.label;
          return (
            <li key={node.id}>
              <div
                className={
                  "folderLine" +
                  (active ? " current" : "") +
                  (over === node.id ? " dragOver" : "")
                }
                draggable={!node.root && node.editable && !archived}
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
                    aria-expanded={opened}
                    aria-label={t.subfolders + " · " + name(node)}
                    onClick={() =>
                      setExpanded((prev) => ({ ...prev, [node.id]: !opened }))
                    }
                  >
                    {opened ? <ChevronDown /> : <ChevronRight />}
                  </button>
                ) : (
                  <span className="indent" />
                )}
                <button
                  className="folderEntry"
                  aria-label={
                    (archived ? t.archiveActions + " · " : "") + name(node)
                  }
                  aria-current={active ? "location" : undefined}
                  title={name(node) + " · " + (option?.path ?? audience)}
                  onClick={() => (archived ? actions(node) : visit(node.id))}
                >
                  <Icon />
                  <span>
                    {name(node)}
                    {!depth && (!node.root || !!scopeKey(node)) && (
                      <small>{scopeKey(node) ? audience : t.common}</small>
                    )}
                  </span>
                </button>
                {!node.root && node.editable && !archived && (
                  <button
                    className="folderMore"
                    aria-label={t.folderOptions + " · " + node.name}
                    onClick={() => actions(node)}
                  >
                    <Ellipsis />
                  </button>
                )}
              </div>
              {nested && opened && depth < 12 && children(node.id, depth + 1)}
            </li>
          );
        }}
      />
    );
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
          aria-pressed={!folder && !archived && view === "all"}
          onClick={() => visit("")}
        >
          <Files />
          {t.allDocs}
        </button>
        <button
          className="railItem"
          aria-pressed={view === "recent"}
          onClick={() => showView("recent")}
        >
          <Clock3 />
          {t.catalogueRecent}
        </button>
        {editing && (
          <>
            <button className="railItem" onClick={drafts}>
              <FilePenLine />
              {t.drafts}
            </button>
            <button
              className="railItem"
              aria-pressed={view === "attention"}
              onClick={() => showView("attention")}
            >
              <ScanText />
              {t.catalogueAttention}
            </button>
            <button
              className="railItem"
              aria-pressed={view === "due"}
              onClick={() => showView("due")}
            >
              <CalendarCheck2 />
              {t.catalogueReview}
            </button>
          </>
        )}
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
            {t.catalogueArchive}
          </button>
        )}
        <h2>{archived ? t.archives : t.folders}</h2>
        {children(undefined, 0)}
      </div>
    </nav>
  );
}

function FolderLevel({
  org,
  scope,
  archived,
  parent,
  revision,
  render,
}: {
  org: Org;
  scope: string;
  archived: boolean;
  parent?: string;
  revision: number;
  render: (node: Directory) => React.ReactNode;
}) {
  const { t } = useText();
  const [page, move] = useState(0);
  const query = {
    ...scopeOf(scope),
    archived,
    roots: !archived && !parent,
    parent_id: parent,
    offset: page * 25,
    limit: 25,
  };
  const state = useLoad(
    () =>
      read(api.GET(endpoint, { params: { path: { org_id: org.id }, query } })),
    JSON.stringify([org.id, query, revision]),
  );
  useRefresh(state.reload);
  if (!state.value) return <Loading state={state} />;
  return (
    <>
      {state.value.items.length ? (
        <ul>{state.value.items.map(render)}</ul>
      ) : (
        <p>{t.noFolders}</p>
      )}
      <Pager
        page={page}
        move={move}
        more={state.value.total > (page + 1) * 25}
      />
    </>
  );
}
