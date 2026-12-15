import { useState } from "react";
import { ListChecks } from "lucide-react";
import {
  api,
  read,
  useLoad,
  versionDetails,
  type Model,
  type Org,
} from "./client";
import type { Option } from "./folders";
import type { Query } from "./catalogue";
import { useText } from "./i18n";
import { scopeKey, useRefresh } from "./knowledge";
import { maximumSelection } from "./page-selection";
import { Actions, Loading, Modal } from "./shared";

export function useLibraryBatch(org: Org, view: Query, picked: string[]) {
  const query = {
    ...view,
    offset: 0,
    limit: maximumSelection,
    batch_ids: picked,
  };
  const path = { org_id: org.id };
  const current = useLoad<Model["Library"]>(
    () =>
      picked.length
        ? read(
            api.GET("/api/v1/organizations/{org_id}/documents", {
              params: { path, query },
            }),
          )
        : Promise.resolve({ items: [], total: 0 }),
    picked.length ? JSON.stringify({ path, query }) : "",
  );
  useRefresh(() => {
    if (picked.length) current.reload();
  }, 5000);
  // Never offer an action on the visible page alone, or on an incomplete response.
  const entries = new Map(current.value?.items.map((doc) => [doc.id, doc]));
  const docs = picked.flatMap((id) => entries.get(id) ?? []);
  const valid =
    picked.length > 0 &&
    !current.error &&
    current.value?.total === picked.length &&
    docs.length === picked.length;
  const invalid =
    current.error === "not_found" ||
    current.error === "forbidden" ||
    (!!picked.length && !!current.value && !valid);
  return { current, valid, invalid, docs: valid ? docs : [] };
}

export function BatchReview({
  batch,
  options,
  apply,
}: {
  batch: ReturnType<typeof useLibraryBatch>;
  options: Option[];
  apply: (ids: string[]) => void;
}) {
  const { t, number } = useText();
  const [remaining, select] = useState<string[]>();
  const { docs, valid, invalid, current } = batch;
  const close = () => select(undefined);
  const status = invalid ? (
    <span role="alert">{t.batchUnavailable}</span>
  ) : !valid ? (
    <Loading state={current} />
  ) : null;
  return (
    <>
      <button
        className="reviewPicks"
        aria-label={t.reviewPicks}
        aria-haspopup="dialog"
        disabled={!valid}
        onClick={() => select(docs.map((doc) => doc.id))}
      >
        <ListChecks />
        {t.reviewPicks}
        <span>
          {valid ? number(docs.length) : "–"} / {number(maximumSelection)}
        </span>
      </button>
      {!remaining && status}
      {remaining && (
        <Modal title={t.reviewPicks} close={close}>
          {status ?? (
            <>
              <div className="selectionList pickedDocuments">
                {docs.map((doc) => {
                  const audience = options.find(
                    (option) => option.key === scopeKey(doc),
                  );
                  const path = [audience?.path ?? t.not_found, doc.folder_name]
                    .filter(Boolean)
                    .join(" / ");
                  const version = versionDetails(doc.latest);
                  return (
                    <label className="check selectionRow" key={doc.id}>
                      <input
                        type="checkbox"
                        checked={remaining.includes(doc.id)}
                        onChange={(event) =>
                          select(
                            event.target.checked
                              ? [...remaining, doc.id]
                              : remaining.filter((id) => id !== doc.id),
                          )
                        }
                      />
                      <span className="grow">
                        <strong>{doc.title}</strong>
                        <small>{path}</small>
                        <small>
                          {doc.article
                            ? t.article
                            : version.format.toUpperCase()}{" "}
                          · {t.version} {number(doc.latest.number)} ·{" "}
                          {doc.archived ? t.archives : t[version.state]}
                        </small>
                      </span>
                    </label>
                  );
                })}
              </div>
              <div className="row split reviewActions">
                <span role="status">
                  {t.selection} · {number(remaining.length)} /{" "}
                  {number(maximumSelection)}
                </span>
                <form
                  onSubmit={(event) => {
                    event.preventDefault();
                    close();
                    apply(remaining);
                  }}
                >
                  <Actions close={close} busy={false}>
                    {remaining.length ? t.applySelection : t.clearSelection}
                  </Actions>
                </form>
              </div>
            </>
          )}
        </Modal>
      )}
    </>
  );
}
