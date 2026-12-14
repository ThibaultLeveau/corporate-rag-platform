import { useEffect, useRef, useState } from "react";
import {
  Check,
  Download,
  FileText,
  Paperclip,
  Trash2,
  Upload,
} from "lucide-react";
import {
  api,
  Failure,
  read,
  reason,
  useLoad,
  useWork,
  useRequestKey,
  type Model,
} from "./client";
import { extension, wordParts, MessageSource } from "./formats";
import { message, useText } from "./i18n";
import { checksum, maximumSize } from "./import-files";
import { Pager, useRefresh } from "./knowledge";
import { Confirm, Feedback, Form, Loading, Modal, type Close } from "./shared";
import "./article-attachments.css";

type Item = Model["Attachment"];
type Draft = Model["ArticleDraft"];
type Context =
  | { draft_id: string }
  | { review_id: string }
  | { document_id: string; version: number };
type Selection = { org: string; target: Context; items?: Item[] };
const draftFiles =
  "/api/v1/organizations/{org_id}/article-drafts/{draft_id}/attachments";
const published =
  "/api/v1/organizations/{org_id}/article-attachments/{attachment_id}";
const slot = `${draftFiles}/{attachment_id}` as const;
const progress = {
  waiting: "attachmentWaiting",
  pending: "attachmentQueued",
  checking: "attachmentChecking",
  failed: "attachmentFailed",
  review: "attachmentReview",
  ready: "attachmentReady",
} as const;

export function Attachments({ org, target, items }: Selection) {
  const { t, number } = useText();
  const [active, open] = useState<string>();
  const selected = items?.find((item) => item.id === active);
  if (!items?.length) return null;
  return (
    <section className="annexes" aria-label={t.attachmentsTitle}>
      <strong>
        <Paperclip size={15} />
        {t.attachmentsTitle} ({number(items.length)})
      </strong>
      {items.map((item) => (
        <button
          key={item.id}
          className="annexLink"
          onClick={() => open(item.id)}
        >
          <FileInfo item={item} />
        </button>
      ))}
      {selected && (
        <Preview
          org={org}
          target={target}
          item={selected}
          close={() => open(undefined)}
        />
      )}
    </section>
  );
}

function FileInfo({ item }: { item: Item }) {
  const { t, fileSize } = useText();
  return (
    <span className="annexInfo">
      <FileText size={17} />
      <span>
        <strong>{item.filename}</strong>
        <small>
          {fileSize(item.size)} ·{" "}
          {item.downloadable ? t.attachmentFull : t.attachmentText}
        </small>
      </span>
    </span>
  );
}

export function AttachmentLink({
  org,
  source,
}: {
  org: string;
  source: Model["Passage"];
}) {
  const { t, number } = useText();
  const [shown, open] = useState(false);
  const ref = source.origin?.attachment;
  if (!ref) return null;
  return (
    <>
      <button
        type="button"
        className="attachmentSource"
        onClick={() => open(true)}
        aria-label={t.attachmentOpen + " · " + ref.filename}
      >
        <Paperclip size={16} />
        <span>
          <strong>{ref.filename}</strong>
          <small>
            {t.attachmentOpen} · {t.passage} {number(ref.position)}
          </small>
        </span>
      </button>
      {shown && (
        <Preview
          org={org}
          target={{ document_id: source.document_id, version: source.version }}
          item={ref}
          citation={source}
          close={() => open(false)}
        />
      )}
    </>
  );
}

function Preview({
  org,
  target,
  item,
  close,
  approve,
  citation,
}: Omit<Selection, "items"> & {
  item: Pick<Item, "id">;
  citation?: Model["Passage"];
  close: Close;
  approve?: (key: string) => Promise<void>;
}) {
  const { t, number } = useText();
  const origin = citation?.origin?.attachment;
  const initial = origin ? Math.floor((origin.position - 1) / 6) : 0;
  const [page, go] = useState(initial);
  const highlighted = useRef<HTMLDivElement>(null);
  const positioned = useRef(false);
  const work = useWork();
  const path = { org_id: org, attachment_id: item.id };
  const confirmation = useRef(crypto.randomUUID());
  const button = useRef<HTMLButtonElement>(null);
  const preview = useLoad(
    () =>
      read(
        api.GET(published, {
          params: { path, query: { ...target, offset: page * 6, limit: 6 } },
        }),
      ),
    JSON.stringify([org, target, item.id, page]),
  );
  useRefresh(preview.reload);
  const data = preview.value;
  const targetBlock = data?.items.find(
    (block) =>
      block.position === origin?.position && block.body === citation?.body,
  );
  const missing = !!data && !!origin && page === initial && !targetBlock;
  useEffect(() => {
    // Keep a reader's scroll and keyboard position across permission checks.
    const element = highlighted.current;
    if (!element || positioned.current) return;
    element.focus({ preventScroll: true });
    element.scrollIntoView({ block: "center" });
    positioned.current = true;
  }, [targetBlock, missing]);
  async function download() {
    if (!data) return;
    const file = data.file;
    const blob = await read(
      api.GET(`${published}/file`, {
        params: { path, query: target },
        parseAs: "blob",
      }),
    );
    if (!button.current) return;
    if (blob.size !== file.size || blob.type !== "application/octet-stream")
      throw new Failure("integrity_failed");
    const link = document.createElement("a");
    link.download = file.filename;
    link.href = URL.createObjectURL(blob);
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }
  return (
    <Modal title={t.articlePreview} close={close} busy={work.busy}>
      {!data ? (
        <Loading state={preview} />
      ) : (
        <div className="annexes">
          <FileInfo item={data.file} />
          <div
            className="annexPages"
            key={page}
            tabIndex={0}
            role="region"
            aria-label={t.articlePreview}
          >
            {missing ? (
              <div ref={highlighted} tabIndex={-1} role="alert">
                <strong>{t.attachmentAnchorMissing}</strong>
                <p>{citation?.body}</p>
              </div>
            ) : (
              data.items.map((block) => (
                <div
                  key={block.position}
                  data-citation={
                    block === targetBlock
                      ? citation?.origin?.block_id
                      : undefined
                  }
                  ref={block === targetBlock ? highlighted : undefined}
                  tabIndex={block === targetBlock ? -1 : undefined}
                >
                  <small>
                    {block.page
                      ? (wordParts(extension(data.file.filename))
                          ? t.logicalPart
                          : t.page) +
                        " " +
                        number(block.page)
                      : "§ " + number(block.position)}
                    {block.section ? " · " + block.section : ""}
                  </small>
                  {block.location?.mail?.skipped?.length ? (
                    <MessageSource mail={block.location.mail} />
                  ) : null}
                  <p>{block.body}</p>
                </div>
              ))
            )}
          </div>
          <Pager page={page} move={go} more={(page + 1) * 6 < data.total} />
          <Feedback work={work} />
          <div className="row annexControls">
            {data.file.downloadable && (
              <button
                type="button"
                ref={button}
                disabled={work.busy}
                onClick={() => void work.run(download)}
              >
                <Download />
                {t.download}
              </button>
            )}
            {approve &&
              data.file.state === "review" &&
              (page + 1) * 6 >= data.total && (
                <button
                  type="button"
                  className="primary"
                  disabled={work.busy}
                  onClick={() =>
                    void work.run(() => approve(confirmation.current))
                  }
                >
                  <Check />
                  {t.attachmentApprove}
                </button>
              )}
          </div>
        </div>
      )}
    </Modal>
  );
}

type Editing = {
  org: string;
  draft: Draft;
  update: (draft: Draft) => void;
  close: Close;
  reject: (reason: string) => void;
};
export function AttachmentManager({
  org,
  draft,
  update,
  close,
  reject,
}: Editing) {
  const { t, number, fileSize } = useText();
  const work = useWork();
  const recover = useRequestKey();
  const [selected, select] = useState<string>();
  const [deleting, remove] = useState<Item>();
  const [original, allow] = useState(false);
  const [file, choose] = useState<File>();
  const [resend, retry] = useState<Item>();
  const [nonce, reset] = useState(0);
  const request = useRef<
    { key: string; body: Model["Declaration"] } | undefined
  >(undefined);
  const version = useRef(0);
  const items = draft.attachments ?? [];
  const active = items.find((item) => item.id === selected);
  const ready = items.every((item) => item.state === "ready");
  const size = items.reduce((total, item) => total + item.size, 0);
  const path = { org_id: org, draft_id: draft.id };
  const query = { revision: draft.revision };

  function change(item?: Item) {
    request.current = undefined;
    retry(item);
    choose(undefined);
    allow(false);
    work.clear();
    reset((n) => n + 1);
  }
  function apply(status: Model["Status"], added = false) {
    if (status.revision !== draft.revision + (added ? 1 : 0))
      throw new Failure("draft_conflict");
    const list = added
      ? [...items, status]
      : items.map((item) => (item.id === status.id ? status : item));
    update({ ...draft, revision: status.revision, attachments: list });
  }
  // An older poll must never resurrect a file removed by the current interaction.
  useRefresh(() => {
    if (
      work.busy ||
      deleting ||
      active ||
      !items.some(
        (item) => item.state === "pending" || item.state === "checking",
      )
    )
      return;
    const token = ++version.current;
    void read(
      api.GET("/api/v1/organizations/{org_id}/article-drafts/{draft_id}", {
        params: { path },
      }),
    )
      .then((data) => {
        if (version.current !== token) return;
        if (data.revision !== draft.revision) reject("draft_conflict");
        else update(data);
      })
      .catch((e) => {
        if (version.current !== token) return;
        if (["unauthorized", "forbidden", "not_found"].includes(reason(e)))
          reject(reason(e));
        else work.report(e);
      });
  }, 1800);
  async function submit() {
    if (!file) return;
    version.current++;
    if (!file.size) throw new Failure("invalid_file");
    if (file.size > maximumSize || (!resend && size + file.size > maximumSize))
      throw new Failure("attachment_limit");
    const sha256 = await checksum(await file.arrayBuffer());
    let required = resend;
    let revision = draft.revision;
    let next = items;
    if (!required) {
      request.current ??= {
        key: crypto.randomUUID(),
        body: {
          revision,
          filename: file.name,
          downloadable: original,
          size: file.size,
          sha256,
        },
      };
      const { key, body } = request.current;
      const slotInfo = await read(
        api.POST(draftFiles, {
          params: { path, header: { "Idempotency-Key": key } },
          body,
        }),
      );
      apply(slotInfo, true);
      revision = slotInfo.revision;
      next = [...items, slotInfo];
      required = slotInfo;
      retry(required);
      request.current = undefined;
    }
    if (
      file.name.normalize("NFC") !== required.filename ||
      file.size !== required.size
    )
      throw new Failure("attachment_mismatch");
    const target = { ...path, attachment_id: required.id };
    const result = await recover(
      "file-" + required.id,
      { target, revision, sha256 },
      (header) =>
        read(
          api.PUT(`${slot}/file`, {
            params: {
              path: target,
              query: { revision },
              header,
            },
            headers: { "Content-Type": "application/octet-stream" },
            body: file,
            bodySerializer: (data) => data,
          }),
        ),
    );
    if (result.revision !== revision) throw new Failure("draft_conflict");
    update({
      ...draft,
      revision,
      attachments: next.map((item) => (item.id === result.id ? result : item)),
    });
    change();
  }
  return (
    <Modal title={t.attachmentsTitle} close={close} busy={work.busy}>
      <div className="annexes">
        <div className="annexIntro">
          <p>{t.attachmentHint}</p>
          <small>
            {t.attachmentUsage} · {fileSize(size)}　{number(items.length)} / 12
          </small>
        </div>
        <div className="annexRows" aria-live="polite">
          {items.map((item) => {
            const available = item.state === "ready" || item.state === "review";
            const resume = item.state === "waiting" || item.state === "failed";
            return (
              <div key={item.id} className="annexRow">
                {available ? (
                  <button
                    className="annexLink"
                    type="button"
                    disabled={work.busy}
                    onClick={() => select(item.id)}
                  >
                    <FileInfo item={item} />
                  </button>
                ) : (
                  <FileInfo item={item} />
                )}
                <div className="row">
                  {resume ? (
                    <button
                      type="button"
                      aria-label={t.attachmentResume + " · " + item.filename}
                      disabled={work.busy}
                      title={t.attachmentResume}
                      onClick={() => change(item)}
                    >
                      <Upload />
                    </button>
                  ) : null}
                  <button
                    type="button"
                    className="textDanger"
                    title={t.attachmentRemove}
                    aria-label={t.attachmentRemove + " · " + item.filename}
                    disabled={work.busy}
                    onClick={() => remove(item)}
                  >
                    <Trash2 />
                  </button>
                </div>
                {item.state === "review" ? (
                  <button
                    type="button"
                    className="annexCheck"
                    onClick={() => select(item.id)}
                    disabled={work.busy}
                  >
                    {t.attachmentReview}
                  </button>
                ) : (
                  <small className={item.state === "failed" ? "error" : ""}>
                    {t[progress[item.state]]}
                    {item.error && " · " + message(t, item.error)}
                  </small>
                )}
              </div>
            );
          })}
        </div>
        {(resend || (items.length < 12 && size < maximumSize)) && (
          <Form submit={() => void work.run(submit)}>
            <label>
              {resend && (
                <strong>
                  {t.attachmentResume} · {resend.filename}
                </strong>
              )}
              <span className="articlePick">
                <Paperclip size={16} />
                <span>{file?.name ?? t.attachmentChoose}</span>
                <input
                  key={nonce}
                  autoFocus={!!resend}
                  aria-label={t.attachmentChoose}
                  type="file"
                  required
                  disabled={work.busy}
                  onChange={(event) => {
                    request.current = undefined;
                    work.clear();
                    choose(event.target.files?.[0]);
                  }}
                />
              </span>
            </label>
            {(file || resend) && (
              <>
                {!resend && (
                  <label className="check">
                    <input
                      type="checkbox"
                      checked={original}
                      disabled={work.busy}
                      onChange={(event) => {
                        request.current = undefined;
                        allow(event.target.checked);
                      }}
                    />
                    {t.attachmentOriginal}
                  </label>
                )}
                <small>
                  {(resend?.downloadable ?? original)
                    ? t.attachmentWarning
                    : t.attachmentRestricted}
                </small>
                <small>{t.attachmentRevision}</small>
                <div className="row annexControls">
                  {resend && (
                    <button
                      type="button"
                      disabled={work.busy}
                      onClick={() => change()}
                    >
                      {t.cancel}
                    </button>
                  )}
                  <button
                    type="submit"
                    className="primary"
                    disabled={!file || work.busy}
                  >
                    <Upload />
                    {resend ? t.attachmentResume : t.attachmentAdd}
                  </button>
                </div>
              </>
            )}
          </Form>
        )}
        <Feedback work={work} />
        {ready && !!items.length && !file && (
          <button type="button" disabled={work.busy} onClick={close}>
            {t.close}
          </button>
        )}
        {active && (
          <Preview
            org={org}
            item={active}
            target={{ draft_id: draft.id }}
            close={() => select(undefined)}
            approve={async (key) => {
              version.current++;
              const status = await read(
                api.POST(`${slot}/approve`, {
                  params: {
                    path: { ...path, attachment_id: active.id },
                    header: { "Idempotency-Key": key },
                  },
                  body: query,
                }),
              );
              apply(status);
              work.clear();
              select(undefined);
            }}
          />
        )}
        {deleting && (
          <Confirm
            close={() => remove(undefined)}
            label={t.attachmentRemove}
            title={t.attachmentRemove}
            description={
              <>
                {deleting.filename} · {t.attachmentRemovedHint}
              </>
            }
            submit={async () => {
              version.current++;
              update(
                await read(
                  api.DELETE(slot, {
                    params: {
                      path: { ...path, attachment_id: deleting.id },
                      query,
                    },
                  }),
                ),
              );
              change();
              remove(undefined);
            }}
          />
        )}
      </div>
    </Modal>
  );
}
