import { useState } from "react";
import { ScanText } from "lucide-react";
import { api, read, useLoad, useWork, type Model } from "./client";
import { useText } from "./i18n";
import { useRefresh } from "./knowledge";
import { RegionImage } from "./formats";
import {
  Actions,
  Confirm,
  Feedback,
  Loading,
  Modal,
  type Close,
} from "./shared";
import { statuses } from "./page-report";
import "./recognition.css";

const endpoint =
  "/api/v1/organizations/{org_id}/documents/{document_id}/versions/{version}/recognitions";
type Version = { org_id: string; document_id: string; version: number };
type Request = Model["RecognitionRequest"];
type Action = Model["RecognitionDecision"]["action"];
const modes = ["auto", "force", "disabled"] as const;
const languages = ["auto", "fr", "en", "fr+en"] as const;

export function SelectPages({
  parts,
  path,
  title,
  review,
  close,
  queued,
}: {
  parts: boolean;
  path: Version;
  title: string;
  review: Pick<
    Model["ReviewPage"],
    | "revision"
    | "priorities"
    | "recovery"
    | "physical_pages"
    | "image_pages"
    | "excluded_pages"
  >;
  close: Close;
  queued: Close;
}) {
  const { t, number } = useText();
  const [mode, setMode] = useState<Request["mode"]>("auto");
  const [language, setLanguage] = useState<Request["language"]>("auto");
  const [pages, select] = useState<number[]>([]);
  const [key, rekey] = useState(() => crypto.randomUUID());
  const work = useWork();
  const recovery = review.recovery;
  const count =
    recovery?.pages.length ??
    review.image_pages?.length ??
    review.physical_pages ??
    0;
  const priority = new Set([
    ...(recovery?.pages ?? review.excluded_pages ?? []),
    ...review.priorities.map((p) => p.page),
  ]);
  const candidates =
    recovery?.pages ??
    (
      review.image_pages?.slice() ??
      Array.from({ length: count }, (_, i) => i + 1)
    ).sort((a, b) => Number(priority.has(b)) - Number(priority.has(a)));
  const change = () => {
    rekey(crypto.randomUUID());
    work.clear();
  };
  async function start() {
    await read(
      api.POST(endpoint, {
        params: { path, header: { "Idempotency-Key": key } },
        body: { pages, mode, language, revision: review.revision },
      }),
    );
    queued();
  }
  return (
    <Modal
      title={parts ? t.readPictures : t.readAgain}
      busy={work.busy}
      close={close}
    >
      <form
        className="rereadForm"
        onSubmit={(event) => {
          event.preventDefault();
          if (pages.length) void work.run(start);
        }}
      >
        <h3>
          {title} · v{number(path.version)}
        </h3>
        <p>{parts ? t.pictureChoose : t.readChoose}</p>
        <fieldset disabled={work.busy}>
          <legend>
            {parts ? t.pictureSelection : t.readSelection} ·{" "}
            {number(pages.length)} / {number(count)}
          </legend>
          <div className="rereadPages">
            {candidates.map((page) => (
              <label className="check" key={page}>
                <input
                  type="checkbox"
                  checked={pages.includes(page)}
                  disabled={pages.length >= 100 && !pages.includes(page)}
                  onChange={(event) => {
                    change();
                    select(
                      event.target.checked
                        ? [...pages, page].sort((a, b) => a - b)
                        : pages.filter((n) => n !== page),
                    );
                  }}
                />
                {parts ? t.logicalPart : review.image_pages ? t.slide : t.page}{" "}
                {number(page)}
                {priority.has(page) && <small>{t.pageNeedsReview}</small>}
              </label>
            ))}
          </div>
        </fieldset>
        <div className="two">
          <label>
            {t.readRule}
            <select
              disabled={work.busy}
              value={mode}
              onChange={(event) => {
                const next = modes.find(
                  (value) => value === event.target.value,
                );
                if (next) {
                  change();
                  setMode(next);
                }
              }}
            >
              <option value="auto">{t.automaticLanguage}</option>
              <option value="force">{t.readForce}</option>
              {!recovery && <option value="disabled">{t.readOff}</option>}
            </select>
          </label>
          <label>
            {t.captureLanguage}
            <select
              disabled={work.busy || mode === "disabled"}
              value={language}
              onChange={(event) => {
                const next = languages.find(
                  (value) => value === event.target.value,
                );
                if (next) {
                  change();
                  setLanguage(next);
                }
              }}
            >
              <option value="auto">{t.automaticLanguage}</option>
              <option value="fr">Français</option>
              <option value="en">English</option>
              <option value="fr+en">Français + English</option>
            </select>
          </label>
        </div>
        <p aria-live="polite">
          {mode === "force"
            ? parts
              ? t.pictureForceHint
              : t.readForceHint
            : mode === "disabled"
              ? parts
                ? t.pictureOffHint
                : t.readOffHint
              : t.readAutoHint}
        </p>
        <Feedback work={work} />
        <Actions busy={work.busy} disabled={!pages.length} close={close}>
          {t.readStart}
        </Actions>
      </form>
    </Modal>
  );
}

function Reading({
  label,
  chunks,
  status,
}: {
  label: string;
  chunks: Model["Chunk"][];
  status?: Model["PageResult"]["status"] | null;
}) {
  const { t } = useText();
  return (
    <section className="rereadFragment">
      <strong>{label}</strong>
      {status && <small>{t[statuses[status]]}</small>}
      {chunks.length ? (
        chunks.map((chunk, i) => <p key={i}>{chunk.body}</p>)
      ) : (
        <p>{t.readNone}</p>
      )}
    </section>
  );
}

export function ComparePages({
  parts,
  path,
  id,
  empty,
  revision,
  title,
  close,
  done,
}: {
  parts: boolean;
  path: Version;
  id: string;
  empty: boolean;
  revision: number;
  title: string;
  close: Close;
  done: (action: Action) => void;
}) {
  const { t, number } = useText();
  const [page, go] = useState<number>();
  const [vote, choose] = useState<{
    action: Action;
    key: string;
    revision: number;
  }>();
  const target = { ...path, run_id: id };
  const state = useLoad(
    () =>
      read(
        api.GET(`${endpoint}/{run_id}`, {
          params: { path: target, query: { page } },
        }),
      ),
    [id, page].join("-"),
  );
  useRefresh(state.reload);
  const result = state.value;
  function confirm(action: Action) {
    choose({ action, key: crypto.randomUUID(), revision });
  }
  const available = result?.state === "ready";
  const discard = empty ? t.readDrop : t.readDiscard;
  return (
    <Modal title={t.readCompare} close={close}>
      {!result ? (
        <>
          <Loading state={state} />
          {state.error && (
            <button onClick={() => confirm("discard")}>{discard}</button>
          )}
        </>
      ) : (
        <>
          <section className="rereadResult">
            <div className="reviewMeta">
              <h3>
                {title} · v{number(path.version)}
              </h3>
              <div className="reviewNav">
                <select
                  aria-label={parts ? t.pictureSelection : t.readSelection}
                  value={result.page}
                  onChange={(event) => go(Number(event.target.value))}
                >
                  {result.pages.map((p) => (
                    <option key={p} value={p}>
                      {parts ? t.logicalPart : t.page} {number(p)}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            {available ? (
              <div className="rereadColumns">
                <RegionImage
                  key={result.page}
                  orgId={path.org_id}
                  doc={path.document_id}
                  version={path.version}
                  position={result.page}
                  recognition={id}
                />
                <div>
                  <Reading
                    label={t.readBefore}
                    chunks={result.before}
                    status={result.previous_status}
                  />
                  <Reading
                    label={t.readAfter}
                    chunks={result.after}
                    status={result.next_status}
                  />
                  {result.next_status &&
                    ["failed", "unreadable", "disabled"].includes(
                      result.next_status,
                    ) && (
                      <p className="pageWarning">
                        {parts ? t.pictureMissing : t.readMissing}
                      </p>
                    )}
                </div>
              </div>
            ) : (
              <p role="alert">{t.review_conflict}</p>
            )}
            {available && (
              <div className="reviewDecision">
                <button onClick={() => confirm("discard")}>{discard}</button>
                <button
                  className="primary"
                  disabled={
                    empty && result.pages.length === 1 && !result.after.length
                  }
                  onClick={() => confirm("apply")}
                >
                  <ScanText />
                  {t.readApply}
                </button>
              </div>
            )}
          </section>
        </>
      )}
      {vote && (
        <Confirm
          title={vote.action === "apply" ? t.readApply : discard}
          label={t.readConfirm}
          danger={false}
          close={() => choose(undefined)}
          description={
            <>
              <strong>
                {title}
                {result &&
                  " · " +
                    (parts ? t.pictureSelection : t.readSelection) +
                    " " +
                    result.pages.map((p) => number(p)).join(", ")}
              </strong>
              <br />
              {vote.action === "apply"
                ? empty
                  ? t.readRestore
                  : parts
                    ? t.pictureReplace
                    : t.readReplace
                : empty
                  ? t.readDropHint
                  : t.readRemove}
            </>
          }
          submit={async () => {
            await read(
              api.PUT(`${endpoint}/{run_id}/decision`, {
                params: {
                  path: target,
                  header: { "Idempotency-Key": vote.key },
                },
                body: { action: vote.action, revision: vote.revision },
              }),
            );
            done(vote.action);
          }}
        />
      )}
    </Modal>
  );
}
