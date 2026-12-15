import { useEffect, useState } from "react";
import { Files, Network } from "lucide-react";
import { api, read, useLoad, useWork, type Model, type Org } from "./client";
import { FolderChoice, Recursive, type useFolders } from "./folders";
import { useText } from "./i18n";
import { Pager, scopeKey, scopeOf, useRefresh } from "./knowledge";
import { Feedback, Loading, Modal, SearchBox, type Close } from "./shared";

import { maximumSelection as maximum } from "./page-selection";
const pageSize = 6;
const endpoint = "/api/v1/organizations/{org_id}/documents";
type Option = { key: string; label: string };

export function DocumentScope({
  org,
  scope,
  options,
  selected,
  folders,
  initialFolder,
  initialRecursive,
  checking = false,
  close,
  apply,
}: {
  org: Org;
  scope: string;
  options: Option[];
  selected: string[];
  folders: ReturnType<typeof useFolders>;
  initialFolder: string;
  initialRecursive: boolean;
  checking?: boolean;
  close: Close;
  apply: (ids: string[], folder: string, recursive: boolean) => void;
}) {
  const { t, number } = useText();
  const [picked, pick] = useState(selected);
  const [folder, choose] = useState(initialFolder),
    [recursive, include] = useState(initialRecursive);
  function changeFolder(id: string, descendants: boolean) {
    choose(id);
    include(!!id && descendants);
    move(0);
    pick([]);
    showSubset(false);
    work.clear();
  }
  const restriction = {
    folder_id: folder || undefined,
    include_subfolders: !!folder && recursive,
  };
  const [query, search] = useState("");
  const [title, filter] = useState("");
  const [page, move] = useState(0);
  const [subset, showSubset] = useState(false);
  const work = useWork();
  const audience = options.find((option) => option.key === scope);
  useEffect(() => {
    // Opening the picker must not rewind a page selected during the debounce.
    if (query.trim() === title) return;
    const timer = setTimeout(() => {
      filter(query.trim());
      move(0);
    }, 200);
    return () => clearTimeout(timer);
  }, [query, title]);
  const params = {
    path: { org_id: org.id },
    query: {
      ...scopeOf(scope),
      ...restriction,
      published_only: true,
      title,
      limit: pageSize,
      offset: page * pageSize,
    },
  };
  const listing = useLoad(
    () => read(api.GET(endpoint, { params })),
    JSON.stringify(params),
  );
  const resolve = (ids: string[]) =>
    read(
      api.GET(endpoint, {
        params: {
          path: params.path,
          query: {
            ...scopeOf(scope),
            ...restriction,
            published_only: true,
            document_ids: ids,
            limit: maximum,
          },
        },
      }),
    );
  const selection = useLoad<Model["Library"]>(
    () =>
      picked.length
        ? resolve(picked)
        : Promise.resolve({ items: [], total: 0 }),
    JSON.stringify([scope, restriction, picked]),
  );
  useRefresh(() => {
    listing.reload();
    if (picked.length) selection.reload();
  }, 5000);
  function toggle(id: string) {
    work.clear();
    if (picked.includes(id)) {
      pick(picked.filter((value) => value !== id));
    } else if (picked.length < maximum) pick([...picked, id]);
  }
  const state = subset ? selection : listing;
  const items = subset
    ? selection.value?.items.filter((doc) => picked.includes(doc.id))
    : listing.value?.items;
  const invalid =
    folders.error === "not_found" ||
    selection.error === "not_found" ||
    listing.error === "not_found" ||
    !audience ||
    (!!folder &&
      !!folders.value &&
      !folders.value.some((f) => f.id === folder)) ||
    work.error === "not_found";
  const active =
    (picked.length > 0 || (!!folder && !!listing.value && !!folders.value)) &&
    selection.value?.total === picked.length &&
    selection.value.items.every((doc) => picked.includes(doc.id)) &&
    !selection.error &&
    !invalid;
  return (
    <Modal title={t.chooseDocuments} close={close} busy={work.busy} focusSearch>
      <div className="documentScope">
        {!invalid && audience && (
          <p className="scopeContext">
            <Network size={16} />
            {audience.label}
          </p>
        )}
        {invalid ? null : !folders.value ? (
          <Loading state={folders} />
        ) : (
          !!(folders.value.length || folder) && (
            <div className="scopeFolder">
              <FolderChoice
                folder={folder}
                items={folders.value}
                options={options}
                root={t.allFolders}
                disabled={work.busy}
                change={(id) => changeFolder(id, true)}
              />
              {!!folder && (
                <Recursive
                  checked={recursive}
                  change={(v) => changeFolder(folder, v)}
                  disabled={work.busy}
                />
              )}
              {!!picked.length && <small>{t.reselectFolder}</small>}
            </div>
          )
        )}
        <p>
          {checking
            ? t.probeSelectionHint
            : folder
              ? t.folderSelectionHint
              : t.selectionHint}
        </p>
        <div
          className="selectionViews"
          role="group"
          aria-label={t.chooseDocuments}
        >
          <button
            type="button"
            aria-pressed={!subset}
            onClick={() => showSubset(false)}
          >
            {t.available}
          </button>
          <button
            type="button"
            aria-pressed={subset}
            onClick={() => showSubset(true)}
          >
            {t.selection} ({number(picked.length)})
          </button>
        </div>
        {!subset && (
          <SearchBox
            label={t.searchDocs}
            value={query}
            change={search}
            maxLength={96}
          />
        )}
        {invalid ? (
          <p role="alert" className="error">
            {t.invalidSelection}
          </p>
        ) : !items ? (
          <Loading state={state} />
        ) : !items.length ? (
          <p className="empty">{subset ? t.emptySelection : t.noPublished}</p>
        ) : (
          <div className="selectionList">
            {items.map((doc) => {
              if (doc.published == null) return null;
              const checked = picked.includes(doc.id);
              const label = options.find(
                (option) => option.key === scopeKey(doc),
              )?.label;
              return (
                <label className="check selectionRow" key={doc.id}>
                  <input
                    type="checkbox"
                    checked={checked}
                    disabled={
                      work.busy || (!checked && picked.length === maximum)
                    }
                    onChange={() => toggle(doc.id)}
                  />
                  <span className="grow">
                    <strong>{doc.title}</strong>
                    <small>
                      {label ?? t.not_found} · {t.version}{" "}
                      {number(doc.published)}
                    </small>
                  </span>
                </label>
              );
            })}
          </div>
        )}
        {!invalid && !subset && (
          <Pager
            page={page}
            move={move}
            more={(page + 1) * pageSize < (listing.value?.total ?? 0)}
          />
        )}
        <div className="row split selectionSummary">
          <span role="status">
            <Files size={16} /> {number(picked.length)} / {number(maximum)}
          </span>
          {!!picked.length && (
            <button
              type="button"
              className="link"
              disabled={work.busy}
              onClick={() => {
                pick([]);
                showSubset(false);
                work.clear();
              }}
            >
              {t.clearSelection}
            </button>
          )}
        </div>
        {!subset && selection.error && !invalid && (
          <Loading state={selection} />
        )}
        {!invalid && <Feedback work={work} />}
      </div>
      <div className="row split selectionActions">
        {(!!initialFolder || selected.length > 0) && (
          <button
            type="button"
            disabled={work.busy}
            onClick={() => apply([], "", false)}
          >
            {t.wholeScope}
          </button>
        )}
        <div className="actions">
          <button type="button" onClick={close} disabled={work.busy}>
            {t.cancel}
          </button>
          <button
            className="primary"
            type="button"
            disabled={work.busy || !active}
            onClick={() =>
              void work.run(async () => {
                if (picked.length) await resolve(picked);
                else await read(api.GET(endpoint, { params }));
                apply([...picked].sort(), folder, recursive);
              })
            }
          >
            {t.applySelection}
          </button>
        </div>
      </div>
    </Modal>
  );
}
