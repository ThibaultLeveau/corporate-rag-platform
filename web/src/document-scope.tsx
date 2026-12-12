import { useEffect, useState } from "react";
import { Files, Network } from "lucide-react";
import { api, read, useLoad, useWork, type Model, type Org } from "./client";
import { useText } from "./i18n";
import { Pager, scopeKey, scopeOf, useRefresh } from "./knowledge";
import { Feedback, Loading, Modal, SearchBox, type Close } from "./shared";

const maximum = 50;
const pageSize = 6;
const endpoint = "/api/v1/organizations/{org_id}/documents";
type Option = { key: string; label: string };

export function DocumentScope({
  org,
  scope,
  options,
  selected,
  close,
  apply,
}: {
  org: Org;
  scope: string;
  options: Option[];
  selected: string[];
  close: Close;
  apply: (ids: string[]) => void;
}) {
  const { t, number } = useText();
  const [picked, pick] = useState(selected);
  const [query, search] = useState("");
  const [title, filter] = useState("");
  const [page, move] = useState(0);
  const [subset, showSubset] = useState(false);
  const work = useWork();
  const audience = options.find((option) => option.key === scope);
  useEffect(() => {
    const timer = setTimeout(() => {
      filter(query.trim());
      move(0);
    }, 200);
    return () => clearTimeout(timer);
  }, [query]);
  const params = {
    path: { org_id: org.id },
    query: {
      ...scopeOf(scope),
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
    JSON.stringify([scope, picked]),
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
    selection.error === "not_found" ||
    listing.error === "not_found" ||
    !audience ||
    work.error === "not_found";
  const active =
    picked.length > 0 &&
    selection.value?.total === picked.length &&
    selection.value.items.every((doc) => picked.includes(doc.id)) &&
    !selection.error &&
    !invalid;
  return (
    <Modal title={t.chooseDocuments} close={close} busy={work.busy}>
      <div className="documentScope">
        {audience && (
          <p className="scopeContext">
            <Network size={16} />
            {audience.label}
          </p>
        )}
        <p>{t.selectionHint}</p>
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
        {selected.length > 0 && (
          <button type="button" disabled={work.busy} onClick={() => apply([])}>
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
                await resolve(picked);
                apply([...picked].sort());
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
