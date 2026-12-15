import { useState } from "react";
import { Copy, RotateCw } from "lucide-react";
import { api, read, useLoad, useWork, type Model } from "./client";
import { changedLines } from "./article-changes";
import { useRefresh } from "./knowledge";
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

function VersionSide({
  label,
  text,
  ranges,
  files,
  compact,
}: {
  label: string;
  text: string;
  ranges: Changes;
  files: Model["ComparedAttachment"][];
  compact: boolean;
}) {
  const { t, number } = useText();
  return (
    <section tabIndex={0} aria-label={label}>
      <h3>{label}</h3>
      {compact ? (
        changedLines(text, ranges).map((line) => (
          <div className="comparedLines" key={line.number}>
            <small>
              {t.line} {number(line.number)}
              {line.number !== line.last && "–" + number(line.last)}
            </small>
            <Differences text={line.text} changes={line.changes} />
          </div>
        ))
      ) : (
        <Differences text={text} changes={ranges} />
      )}
      {compact && !ranges.length && !files.length && (
        <small>{t.noChangeHere}</small>
      )}
      {files.length > 0 && (
        <div className="comparedFiles">
          <strong>{t.attachmentsTitle}</strong>
          {files.map((item) => (
            <div key={item.filename}>
              {item.changed ? <mark>{item.filename}</mark> : item.filename}
              <small>
                {item.downloadable ? t.attachmentFull : t.attachmentText}
              </small>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

export function PublicationComparison({
  path,
  revision,
  close,
}: {
  path: { org_id: string; draft_id: string };
  revision: number;
  close: Close;
}) {
  const { t, number } = useText();
  const state = useLoad(
    () =>
      read(
        api.GET(
          "/api/v1/organizations/{org_id}/article-drafts/{draft_id}/publication-comparison",
          {
            params: { path, query: { revision } },
          },
        ),
      ),
    [path.org_id, path.draft_id, revision].join("/"),
  );
  useRefresh(state.reload);
  const [compact, filter] = useState(true);
  const item = state.value;
  const changed =
    item &&
    (item.draft_changes.length > 0 ||
      item.published_changes.length > 0 ||
      [...item.draft_attachments, ...item.published_attachments].some(
        (file) => file.changed,
      ));
  return (
    <Modal title={t.comparePublication} close={close}>
      <div className="draftComparison">
        {item ? (
          <>
            {changed ? (
              <label className="check">
                <input
                  type="checkbox"
                  checked={compact}
                  onChange={(event) => filter(event.target.checked)}
                />
                {t.onlyChanges}
              </label>
            ) : (
              <p>{t.compareUnchanged}</p>
            )}
            <div className="draftSides publicationSides" key={String(compact)}>
              <VersionSide
                label={t.compareReleased + " " + number(item.version)}
                text={item.published}
                ranges={item.published_changes}
                compact={!!changed && compact}
                files={item.published_attachments.filter(
                  (f) => !changed || !compact || f.changed,
                )}
              />
              <VersionSide
                label={t.compareRevision + " " + number(item.revision)}
                text={item.draft}
                ranges={item.draft_changes}
                compact={!!changed && compact}
                files={item.draft_attachments.filter(
                  (f) => !changed || !compact || f.changed,
                )}
              />
            </div>
            <div className="row end">
              <button onClick={close}>{t.backToDraft}</button>
            </div>
          </>
        ) : (
          <Loading state={state} />
        )}
      </div>
    </Modal>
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
