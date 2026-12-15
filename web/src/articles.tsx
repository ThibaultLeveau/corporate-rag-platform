import { lazy, Suspense, useEffect, useRef, useState } from "react";
import {
  BookOpen,
  Paperclip,
  MessagesSquare,
  FileUp,
  Check,
  ChevronRight,
  FilePenLine,
  LockKeyhole,
  Plus,
  Trash2,
  Send,
  Save,
  PenLine,
  Code2,
  Columns2,
  Eye,
  LoaderCircle,
} from "lucide-react";
import {
  api,
  Failure,
  read,
  useLoad,
  useWork,
  reason,
  type Model,
  type Org,
} from "./client";
import {
  FolderChoice,
  folderTrail,
  useFolders,
  type Directory,
  type Option,
} from "./folders";
import { message, useText } from "./i18n";
import { Pager, scopeKey, scopeOf, ScopeSelect, useRefresh } from "./knowledge";
import { Modal, Confirm, Feedback, Loading, type Close } from "./shared";
import { MarkdownImport, MarkdownExport } from "./article-files";
import { DraftComparison, PublicationComparison } from "./draft-comparison";
import "./articles.css";
import { Attachments, AttachmentManager } from "./article-attachments";
import { ReviewInvite, ReviewInbox } from "./article-reviews";

const RichArticle = lazy(() => import("./article-rich"));
const drafts = "/api/v1/organizations/{org_id}/article-drafts";
const draft = "/api/v1/organizations/{org_id}/article-drafts/{draft_id}";
type Summary = Model["DraftSummary"];
type Data = Model["ArticleDraft"];
type Props = {
  org: Org;
  editors: Option[];
  close: Close;
  finish: Close;
  initial?: Data;
  startNew?: boolean;
  scope: string;
  folder?: Directory;
};

function Address({
  entry,
  editors,
  folders,
}: {
  entry: Pick<Summary, "branch_id" | "team_id" | "folder_id"> &
    Partial<Pick<Summary, "base_version">>;
  editors: Option[];
  folders: Directory[];
}) {
  const { t, number } = useText();
  const audience = editors.find((o) => o.key === scopeKey(entry));
  const names = entry.folder_id
    ? folderTrail(folders, entry.folder_id).map((n) => n.name)
    : [];
  return (
    <span className="draftAddress">
      {audience?.path ?? audience?.label ?? t.not_found}
      {entry.folder_id ? " / " + (names.join(" / ") || t.not_found) : ""}
      {entry.base_version ? " · v" + number(entry.base_version) : ""}
    </span>
  );
}

export function Articles({
  org,
  editors,
  scope,
  folder,
  close,
  finish,
  initial,
  startNew = false,
}: Props) {
  const { t, date } = useText();
  const work = useWork();
  const [current, edit] = useState(initial);
  const [creating, create] = useState(startNew);
  const [inbox, browse] = useState(false);
  const [selected, invite] = useState<Summary>();
  const [page, move] = useState(0);
  const [version, remount] = useState(0);
  const listing = useLoad(
    () =>
      read(
        api.GET(drafts, {
          params: {
            path: { org_id: org.id },
            query: { offset: page * 10, limit: 10 },
          },
        }),
      ),
    [org.id, page].join("-"),
  );
  useRefresh(listing.reload);
  const folders = useFolders(org);
  function open(data: Data) {
    create(false);
    edit(data);
    remount((n) => n + 1);
    work.clear();
  }
  if (current || creating) {
    return (
      <DraftEditor
        key={version}
        org={org}
        editors={editors}
        folders={folders.value ?? []}
        initial={current}
        scope={scope}
        folder={folder}
        finish={finish}
        close={() => {
          if (initial) close();
          else {
            create(false);
            edit(undefined);
            listing.reload();
          }
        }}
        reload={open}
      />
    );
  }
  const items = listing.value?.items;
  return (
    <Modal title={t.drafts} busy={work.busy} close={close}>
      <div className="draftShelf">
        <p>{t.draftIntro}</p>
        <div className="row reviewShelfTools">
          <button className="primary" onClick={() => create(true)}>
            <Plus />
            {t.articleNew}
          </button>
          <button onClick={() => browse(true)}>
            <MessagesSquare />
            {t.reviews}
          </button>
        </div>
        {inbox && <ReviewInbox org={org} close={() => browse(false)} />}
        {selected && (
          <ReviewInvite
            org={org}
            draft={selected}
            close={() => {
              invite(undefined);
              listing.reload();
            }}
          />
        )}
        <Feedback work={work} />
        {items ? (
          <>
            {!items.length && <div className="empty">{t.draftEmpty}</div>}
            {items.map((item) => (
              <div className="reviewDraft" key={item.id}>
                <button
                  className="draftResume"
                  disabled={work.busy}
                  onClick={() =>
                    void work.run(async () =>
                      open(
                        await read(
                          api.GET(draft, {
                            params: {
                              path: { org_id: org.id, draft_id: item.id },
                            },
                          }),
                        ),
                      ),
                    )
                  }
                >
                  <FilePenLine />
                  <span>
                    <strong>{item.title}</strong>
                    <small>
                      <Address
                        entry={item}
                        editors={editors}
                        folders={folders.value ?? []}
                      />
                    </small>
                    <small>{date(item.updated)}</small>
                  </span>
                  <ChevronRight />
                </button>
                {!item.outdated && (
                  <button
                    className="reviewAsk"
                    aria-label={t.reviewInvite + " · " + item.title}
                    onClick={() => invite(item)}
                    disabled={work.busy}
                  >
                    <MessagesSquare />
                    {t.reviewInvite}
                  </button>
                )}
              </div>
            ))}
            <Pager
              page={page}
              move={move}
              more={(page + 1) * 10 < (listing.value?.total ?? 0)}
            />
          </>
        ) : (
          <Loading state={listing} />
        )}
      </div>
    </Modal>
  );
}

function TemplateChoice({
  org,
  apply,
}: {
  org: Org;
  apply: (source: string) => void;
}) {
  const { t, lang } = useText();
  const templates = useLoad(
    () =>
      read(
        api.GET("/api/v1/organizations/{org_id}/article-templates", {
          params: { path: { org_id: org.id }, query: { language: lang } },
        }),
      ),
    org.id + lang,
  );
  if (!templates.value) return <Loading state={templates} />;
  return (
    <label className="templateChoice">
      {t.articleTemplate}
      <select
        value="blank"
        onChange={(event) => {
          const selected = templates.value?.find(
            (template) => template.id === event.target.value,
          );
          if (selected) apply(selected.markdown);
        }}
      >
        {templates.value.map((item) => (
          <option key={item.id} value={item.id}>
            {item.title}
          </option>
        ))}
      </select>
    </label>
  );
}

type Creation = { key: string; body: Model["ArticleStart"] };
function draftParams(org: Org, data: Data) {
  return { path: { org_id: org.id, draft_id: data.id } };
}

type Mode = "rich" | "markdown" | "preview";
type Dialog =
  | "files"
  | "review"
  | "import"
  | "publish"
  | "discard"
  | "exit"
  | "reload"
  | "publication"
  | "compare";

function DraftEditor({
  org,
  initial,
  editors,
  scope,
  folder,
  folders,
  close,
  finish,
  reload,
}: Omit<Props, "startNew"> & {
  folders: Directory[];
  reload: (data: Data) => void;
}) {
  const { t, number } = useText();
  const [stored, remember] = useState(initial);
  const [title, rename] = useState(initial?.title ?? "");
  const [body, write] = useState(initial?.markdown ?? "");
  const [templateVersion, resetSource] = useState(0);
  const [parent, select] = useState(folder?.root ? "" : (folder?.id ?? ""));
  const [target, choose] = useState(
    folder
      ? scopeKey(folder)
      : scope.startsWith("t") && editors.some((o) => o.key === scope)
        ? scope
        : "-",
  );
  const options = folders.filter((f) => f.editable && scopeKey(f) === target);
  const destination =
    editors.some((e) => e.key === target) &&
    (!parent || options.some((f) => f.id === parent));
  // Retain the first request verbatim if a connection drops after commit.
  // Any subsequent edits use PUT on the recovered server revision.
  const creation = useRef<Creation | undefined>(undefined);
  const [mode, show] = useState<Mode>("rich");
  const [dialog, confirm] = useState<Dialog>();
  const [saving, setSaving] = useState(false);
  const [error, warn] = useState("");
  const lock = useRef(false);
  const [denied, deny] = useState(false);
  const name = title.trim() || t.articleUntitled;
  const dirty = stored
    ? name !== stored.title || body !== stored.markdown
    : !!(title.trim() || body || creation.current);
  const stale = stored?.outdated || error === "draft_outdated";
  const conflict = error === "draft_conflict";
  const valid = body.length <= 120000 && !!(stored || destination);
  const incomplete = stored?.attachments?.some(
    (item) => item.state !== "ready",
  );
  const canPost =
    stored &&
    !incomplete &&
    valid &&
    !stale &&
    !conflict &&
    !!body.trim() &&
    !dirty &&
    !saving;
  const finished = useRef(false);
  const publication = useRef<{ revision: number; key: string } | undefined>(
    undefined,
  );
  const [unconfirmed, uncertain] = useState(false);
  const current = useRef(stored);
  current.current = stored;
  useRefresh(() => {
    if (!stored || lock.current || finished.current) return;
    void read(api.GET(draft, { params: draftParams(org, stored) }))
      .then((latest) => {
        if (lock.current || finished.current || !current.current) return;
        if (latest.revision < current.current.revision) return;
        if (
          latest.revision > current.current.revision ||
          latest.title !== current.current.title
        )
          warn("draft_conflict");
        else if (latest.outdated) warn("draft_outdated");
        else if (
          // Uploading bytes and approval do not bump the draft revision.
          // A poll started before a local update cannot replace that update.
          stored === current.current &&
          dialog !== "files" &&
          JSON.stringify(latest.attachments) !==
            JSON.stringify(current.current.attachments)
        )
          remember(latest);
      })
      .catch((e) => {
        if (
          !finished.current &&
          !lock.current &&
          ["unauthorized", "not_found", "forbidden"].includes(reason(e))
        )
          deny(true);
      });
  });
  async function save(forImage = false) {
    if (
      lock.current ||
      (!dirty && !forImage) ||
      !valid ||
      conflict ||
      denied ||
      finished.current
    )
      return;
    if (stored && !dirty) return stored;
    lock.current = true;
    setSaving(true);
    try {
      let data: Data;
      if (stored) {
        data = await read(
          api.PUT(draft, {
            params: draftParams(org, stored),
            body: { title: name, markdown: body, revision: stored.revision },
          }),
        );
      } else {
        const request = creation.current ?? {
          key: crypto.randomUUID(),
          body: {
            title: name,
            markdown: body,
            ...scopeOf(target),
            folder_id: parent || null,
          },
        };
        creation.current = request;
        data = await read(
          api.POST(drafts, {
            params: {
              path: { org_id: org.id },
              header: { "Idempotency-Key": request.key },
            },
            body: request.body,
          }),
        );
        creation.current = undefined;
      }
      current.current = data;
      remember(data);
      const collision = !stored && data.revision !== 1;
      warn(collision ? "draft_conflict" : "");
      if (collision) {
        if (forImage) throw new Failure("draft_conflict");
        return;
      }
      return data;
    } catch (e) {
      const code = reason(e);
      if (["unauthorized", "not_found", "forbidden"].includes(code)) deny(true);
      else {
        if (
          !stored &&
          [
            "draft_limit",
            "storage_limit",
            "file_limit",
            "invalid",
            "too_large",
          ].includes(code)
        )
          creation.current = undefined;
        warn(code);
      }
      if (forImage) throw e;
    } finally {
      lock.current = false;
      setSaving(false);
    }
  }
  useEffect(() => {
    if (!dirty || denied) return;
    const prevent = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = true;
    };
    window.addEventListener("beforeunload", prevent);
    const timer =
      !saving && !error && !dialog && valid
        ? setTimeout(() => void save(), 850)
        : undefined;
    return () => {
      clearTimeout(timer);
      window.removeEventListener("beforeunload", prevent);
    };
  }, [
    dirty,
    title,
    body,
    saving,
    error,
    dialog,
    valid,
    denied,
    target,
    parent,
  ]);
  async function imageTarget() {
    if (denied || finished.current) throw new Failure("not_found");
    if (conflict) throw new Failure("draft_conflict");
    if (stale) throw new Failure("draft_outdated");
    if (!stored && !destination) throw new Failure("articleImageDestination");
    if (!valid) throw new Failure("articleLong");
    const data = await save(true);
    if (!data) throw new Failure("busy");
    if (data.outdated) throw new Failure("draft_outdated");
    return { path: draftParams(org, data).path, revision: data.revision };
  }
  async function publish() {
    if (!stored || finished.current || (!canPost && !unconfirmed))
      throw new Failure("draft_conflict");
    if (publication.current?.revision !== stored.revision) {
      publication.current = {
        revision: stored.revision,
        key: crypto.randomUUID(),
      };
    }
    // A missing draft between POST and its response can be a successful
    // submission. The server verifies access again on every replay.
    lock.current = true;
    try {
      await read(
        api.POST(
          "/api/v1/organizations/{org_id}/article-drafts/{draft_id}/publish",
          {
            params: {
              ...draftParams(org, stored),
              header: { "Idempotency-Key": publication.current.key },
            },
            body: { revision: stored.revision },
          },
        ),
      );
      finished.current = true;
      finish();
    } catch (e) {
      const code = reason(e);
      if (code === "unavailable") {
        uncertain(true);
        if (unconfirmed) throw e;
        return;
      }
      lock.current = false;
      if (["unauthorized", "forbidden", "not_found"].includes(code)) {
        deny(true);
        return;
      }
      if (
        unconfirmed ||
        code === "draft_conflict" ||
        code === "draft_outdated"
      ) {
        uncertain(false);
        confirm(undefined);
        warn(code);
        return;
      }
      throw e;
    }
  }
  function change(text: string) {
    if (error && !conflict && !stale) warn("");
    write(text);
  }
  function leave() {
    if (!lock.current) {
      if (dirty) confirm("exit");
      else close();
    }
  }
  if (denied)
    return (
      <Modal title={t.drafts} close={close}>
        <p className="error" role="alert">
          {t.not_found}
        </p>
      </Modal>
    );
  if (unconfirmed)
    return (
      <Confirm
        title={t.articlePending}
        label={t.articleResend}
        danger={false}
        close={close}
        description={t.articleLostReply}
        submit={publish}
      />
    );
  const modes = [
    [PenLine, "rich", t.articleRich],
    [Code2, "markdown", t.articleMarkdown],
    [Eye, "preview", t.articlePreview],
  ] as const;
  const address = stored ? (
    <Address entry={stored} editors={editors} folders={folders} />
  ) : null;
  return (
    <Modal
      title={stored ? t.draftPrivate : t.catalogueNew}
      busy={saving}
      close={leave}
    >
      <div
        className="draftEditor"
        onKeyDownCapture={(event) => {
          // ProseMirror consumes Escape before the surrounding dialog can cancel.
          if (
            event.key === "Escape" &&
            !event.nativeEvent.isComposing &&
            event.target instanceof HTMLElement &&
            event.target.isContentEditable
          ) {
            event.preventDefault();
            event.stopPropagation();
            leave();
          }
        }}
        onKeyDown={(event) => {
          if (
            (event.metaKey || event.ctrlKey) &&
            event.key.toLowerCase() === "s"
          ) {
            event.preventDefault();
            void save();
          }
        }}
      >
        <div className="draftHead">
          <div className="row">
            <LockKeyhole size={15} />
            {address ?? t.draftPrivate}
            {stored?.document_id && !stale && !conflict && (
              <button
                className="markdownAction"
                type="button"
                disabled={dirty || saving}
                onClick={() => confirm("publication")}
              >
                <Columns2 />
                {t.comparePublication}
              </button>
            )}
            {mode === "preview" && stored && !stale && (
              <button
                className="markdownAction"
                type="button"
                disabled={!canPost}
                onClick={() => confirm("review")}
              >
                <MessagesSquare />
                {t.reviewInvite}
              </button>
            )}
            {!stored && !dirty && (
              <button
                className="markdownAction"
                type="button"
                disabled={!destination || saving}
                onClick={() => confirm("import")}
              >
                <FileUp />
                {t.markdownImport}
              </button>
            )}
          </div>
          <div className="articleModes" role="group" aria-label={t.articleMode}>
            {modes.map(([Icon, value, label]) => (
              <button
                key={value}
                aria-pressed={mode === value}
                onClick={() => show(value)}
              >
                <Icon />
                {label}
              </button>
            ))}
          </div>
        </div>
        {!stored && (
          <div className="draftDestination">
            <div className="draftScope">
              <strong>{t.draftAudience}</strong>
              <ScopeSelect
                items={editors}
                value={target}
                change={(key) => {
                  choose(key);
                  select("");
                }}
                publishing
                disabled={saving || !!creation.current}
              />
            </div>
            <FolderChoice
              folder={parent}
              items={options}
              root={t.rootFolder}
              change={select}
              disabled={target === "-" || saving || !!creation.current}
            />
          </div>
        )}
        {mode === "preview" || stored?.document_id ? (
          <h1>{name}</h1>
        ) : (
          <input
            className="articleTitle"
            aria-label={t.draftTitle}
            placeholder={t.draftTitle}
            value={title}
            maxLength={96}
            onChange={(event) => {
              if (error && !conflict && !stale) warn("");
              rename(event.target.value);
            }}
          />
        )}
        {mode !== "preview" && !body && (
          <TemplateChoice
            org={org}
            apply={(text) => {
              change(text);
              resetSource((value) => value + 1);
            }}
          />
        )}
        {mode === "markdown" ? (
          <div className="articleCode">
            <div className="row split">
              <small>{t.articleFormatHint}</small>
              {stored && (
                <MarkdownExport
                  key={stored.revision}
                  org={org}
                  draft={stored}
                  disabled={!canPost}
                />
              )}
            </div>
            <textarea
              aria-label={t.articleMarkdown}
              value={body}
              onChange={(event) => change(event.target.value)}
              spellCheck={false}
            />
          </div>
        ) : (
          <Suspense fallback={<p role="status">{t.loading}</p>}>
            <RichArticle
              orgId={org.id}
              key={mode + templateVersion}
              focusStart={mode === "rich" && templateVersion > 0}
              source={body}
              layout={stored?.markdown === body ? stored.structure : null}
              media={
                stored
                  ? "/api/v1/organizations/" +
                    org.id +
                    "/article-drafts/" +
                    stored.id
                  : ""
              }
              imageTarget={imageTarget}
              saving={saving}
              change={mode === "rich" ? change : undefined}
            />
          </Suspense>
        )}
        {mode === "preview" && stored && !incomplete && (
          <Attachments
            org={org.id}
            target={{ draft_id: stored.id }}
            items={stored.attachments}
          />
        )}
        <div className="draftStatus">
          <small role="status">
            {saving ? (
              <>
                <LoaderCircle className="spin" size={14} />
                {t.draftSaving}
              </>
            ) : !stored && !destination ? (
              t.chooseImportAudience
            ) : !stored && !dirty ? (
              t.articleBlank
            ) : dirty ? (
              t.draftChanged
            ) : incomplete ? (
              t.attachment_incomplete
            ) : (
              <>
                <Check size={15} />
                {t.draftSaved}
              </>
            )}
          </small>
          <small>
            {number(body.length)} {t.draftChars}
          </small>
        </div>
        {(stale || error || body.length > 120000) && (
          <p className="error" role="alert">
            {body.length > 120000
              ? t.articleLong
              : message(t, stale && !conflict ? "draft_outdated" : error)}
          </p>
        )}
        <div className="row split draftActions">
          {stored && (
            <div className="row draftFiles">
              <button
                className="textDanger"
                disabled={saving || conflict}
                title={t.draftDiscard}
                aria-label={t.draftDiscard}
                onClick={() => confirm("discard")}
              >
                <Trash2 />
                <span>{t.draftDiscard}</span>
              </button>
              <button
                type="button"
                className={incomplete ? "attention" : undefined}
                aria-label={t.attachmentsTitle}
                disabled={dirty || conflict || saving || !!stale}
                title={t.attachmentsTitle}
                onClick={() => confirm("files")}
              >
                <Paperclip />
                <span>{t.attachmentsTitle}</span>
                {!!stored.attachments?.length &&
                  number(stored.attachments.length)}
              </button>
            </div>
          )}
          <div className="row draftCommands">
            {conflict ? (
              <button onClick={() => confirm("reload")}>{t.draftReload}</button>
            ) : (
              <button
                disabled={saving || (dirty && !valid)}
                onClick={() => (dirty ? void save() : leave())}
              >
                {dirty && <Save />}
                {dirty ? t.save : t.close}
              </button>
            )}
            {conflict ? (
              <button
                className="primary"
                disabled={!valid}
                onClick={() => confirm("compare")}
              >
                <Columns2 />
                {t.compare}
              </button>
            ) : (
              <button
                className="primary"
                disabled={!canPost}
                onClick={() => confirm("publish")}
              >
                <Send />
                {t.articlePublish}
              </button>
            )}
          </div>
        </div>
        {dialog === "files" && stored && (
          <AttachmentManager
            org={org.id}
            draft={stored}
            update={(next) => {
              current.current = next;
              remember(next);
              if (!stale) warn("");
            }}
            reject={(code) => {
              confirm(undefined);
              if (code === "draft_conflict") warn(code);
              else deny(true);
            }}
            close={() => confirm(undefined)}
          />
        )}
        {dialog === "import" && !stored && !dirty && (
          <MarkdownImport
            org={org}
            destination={{ ...scopeOf(target), folder_id: parent || null }}
            address={
              <Address
                entry={{ ...scopeOf(target), folder_id: parent || null }}
                editors={editors}
                folders={folders}
              />
            }
            open={reload}
            close={() => confirm(undefined)}
          />
        )}
        {dialog === "publication" && stored && !stale && !conflict && (
          <PublicationComparison
            path={draftParams(org, stored).path}
            revision={stored.revision}
            close={() => confirm(undefined)}
          />
        )}
        {dialog === "compare" && stored && (
          <DraftComparison
            path={draftParams(org, stored).path}
            local={{ title: name, markdown: body, revision: stored.revision }}
            open={reload}
            close={() => confirm(undefined)}
          />
        )}
        {dialog === "exit" && (
          <Confirm
            title={t.draftExit}
            label={t.draftLeave}
            description={t.draftWarning}
            close={() => confirm(undefined)}
            submit={async () => close()}
          />
        )}
        {dialog === "reload" && stored && (
          <Confirm
            title={t.draftReload}
            label={t.draftReload}
            description={t.draftWarning}
            close={() => confirm(undefined)}
            submit={async () =>
              reload(
                await read(
                  api.GET(draft, { params: draftParams(org, stored) }),
                ),
              )
            }
          />
        )}
        {dialog === "discard" && stored && (
          <Confirm
            title={t.draftDelete}
            label={t.draftDiscard}
            description={stored.title}
            close={() => confirm(undefined)}
            submit={async () => {
              await read(
                api.DELETE(draft, {
                  params: {
                    ...draftParams(org, stored),
                    query: { revision: stored.revision },
                  },
                }),
              );
              finished.current = true;
              close();
            }}
          />
        )}
        {dialog === "review" && stored && (
          <ReviewInvite
            org={org}
            draft={stored}
            close={() => confirm(undefined)}
          />
        )}
        {dialog === "publish" && stored && (
          <Confirm
            title={t.articleConfirm}
            label={t.articlePublish}
            danger={false}
            description={
              <>
                <strong>{stored.title}</strong>
                <br />
                {address}
                <br />
                <br />
                {t.articleQueue}
              </>
            }
            close={() => confirm(undefined)}
            submit={publish}
          />
        )}
      </div>
    </Modal>
  );
}

export function ArticleLink({
  org,
  id,
  version,
  citation,
}: {
  citation?: Model["Passage"];
  org: Pick<Org, "id">;
  id: string;
  version: number;
}) {
  const { t } = useText();
  const [show, open] = useState(false);
  return (
    <>
      <button onClick={() => open(true)}>
        <BookOpen />
        {t.articleOpen}
      </button>
      {show && (
        <Reader
          org={org}
          id={id}
          version={version}
          citation={citation}
          close={() => open(false)}
        />
      )}
    </>
  );
}

function Reader({
  org,
  id,
  version,
  citation,
  close,
}: {
  citation?: Model["Passage"];
  org: Pick<Org, "id">;
  id: string;
  version: number;
  close: Close;
}) {
  const { t } = useText();
  const state = useLoad(
    () =>
      read(
        api.GET(
          "/api/v1/organizations/{org_id}/documents/{document_id}/versions/{version}/article",
          { params: { path: { org_id: org.id, document_id: id, version } } },
        ),
      ),
    [org.id, id, version].join("-"),
  );
  useRefresh(state.reload);
  return (
    <Modal title={state.value?.title ?? t.article} close={close}>
      <div className="articleReader">
        {state.value ? (
          <Suspense fallback={<p role="status">{t.loading}</p>}>
            <RichArticle
              orgId={org.id}
              source={state.value.markdown}
              layout={state.value.structure}
              citation={
                citation?.document_id === id && citation.version === version
                  ? citation
                  : undefined
              }
              media={
                "/api/v1/organizations/" +
                org.id +
                "/documents/" +
                id +
                "/versions/" +
                version +
                "/article"
              }
            />
            <Attachments
              org={org.id}
              target={{ document_id: id, version }}
              items={state.value.attachments}
            />
          </Suspense>
        ) : (
          <Loading state={state} />
        )}
      </div>
    </Modal>
  );
}
