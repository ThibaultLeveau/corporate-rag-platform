import { useState } from "react";
import { Copy, RotateCw } from "lucide-react";
import { api, read, useLoad, useWork, type Model } from "./client";
import { useText } from "./i18n";
import { Feedback, Loading, Modal, type Close } from "./shared";

type Draft = Model["ArticleDraft"];
type Changes = Model["DraftSpan"][];

function Differences({ text, changes }: { text: string; changes: Changes }) {
  const { t } = useText();
  if (!text) return <small>{t.draftNoText}</small>;
  const points = Array.from(text);
  let from = 0;
  const parts = changes.flatMap(({ start, end }) => {
    const prefix = points.slice(from, start).join("");
    from = end;
    return [
      prefix,
      <mark key={start}>{points.slice(start, end).join("")}</mark>,
    ];
  });
  return (
    <pre>
      {parts}
      {points.slice(from).join("")}
    </pre>
  );
}

function Side({
  item,
  label,
  ranges,
  changed,
}: {
  item: Model["DraftUpdate"];
  label: string;
  ranges: Changes;
  changed: boolean;
}) {
  const { number } = useText();
  return (
    <section tabIndex={0} aria-label={label}>
      <small>
        {label} {number(item.revision)}
      </small>
      <h3>{changed ? <mark>{item.title}</mark> : item.title}</h3>
      <Differences text={item.markdown} changes={ranges} />
    </section>
  );
}

export function DraftComparison({
  path,
  local,
  open,
  close,
}: {
  path: { org_id: string; draft_id: string };
  local: Model["DraftUpdate"];
  open: (draft: Draft) => void;
  close: Close;
}) {
  const { t } = useText();
  const work = useWork();
  const [key, renew] = useState(() => crypto.randomUUID());
  const state = useLoad(
    () =>
      read(
        api.POST(
          "/api/v1/organizations/{org_id}/article-drafts/{draft_id}/comparison",
          {
            params: { path },
            body: local,
          },
        ),
      ),
    path.draft_id,
  );
  const stored = state.value;
  const initial = Array.from(local.title)
    .slice(0, 95 - t.draftCopySuffix.length)
    .join("")
    .trimEnd();
  const [title, rename] = useState(initial + " " + t.draftCopySuffix);
  const stale = work.error === "draft_conflict";
  const inaccessible = ["not_found", "forbidden", "unauthorized"].includes(
    work.error,
  );
  async function copy() {
    if (!stored || stale || !title.trim()) return;
    open(
      await read(
        api.POST(
          "/api/v1/organizations/{org_id}/article-drafts/{draft_id}/copies",
          {
            params: { path, header: { "Idempotency-Key": key } },
            body: {
              title: title.trim(),
              markdown: local.markdown,
              revision: stored.revision,
            },
          },
        ),
      ),
    );
  }
  return (
    <Modal title={t.draftCompare} busy={work.busy} close={close}>
      <div className="draftComparison">
        {inaccessible ? (
          <Feedback work={work} />
        ) : !stored ? (
          <Loading state={state} />
        ) : (
          <>
            <div className="draftSides">
              <Side
                item={local}
                label={t.draftLocal}
                ranges={stored.local_changes}
                changed={stored.title !== local.title}
              />
              <Side
                item={stored}
                label={t.draftStored}
                ranges={stored.stored_changes}
                changed={stored.title !== local.title}
              />
            </div>
            <label>
              {t.draftCopyTitle}
              <input
                value={title}
                maxLength={96}
                disabled={work.busy}
                onChange={(e) => {
                  renew(crypto.randomUUID());
                  rename(e.target.value);
                }}
              />
            </label>
            <p>{t.draftCopyDetail}</p>
            <Feedback work={work} />
            <div className="row end">
              <button disabled={work.busy} onClick={close}>
                {t.cancel}
              </button>
              {stale ? (
                <button
                  className="primary"
                  onClick={() => {
                    work.clear();
                    renew(crypto.randomUUID());
                    state.setValue(undefined);
                    state.reload();
                  }}
                >
                  <RotateCw />
                  {t.compare}
                </button>
              ) : (
                <button
                  className="primary"
                  onClick={() => void work.run(copy)}
                  disabled={!title.trim() || work.busy}
                >
                  <Copy />
                  {t.draftCopy}
                </button>
              )}
            </div>
          </>
        )}
      </div>
    </Modal>
  );
}
