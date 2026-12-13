import { lazy, Suspense, useEffect, useRef, useState } from "react";
import {
  BookOpen,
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
  Eye,
  LoaderCircle,
} from "lucide-react";
import {
  api,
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
import {
  Modal,
  Submit,
  Confirm,
  Feedback,
  Loading,
  type Close,
} from "./shared";
import "./articles.css";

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
  scope: string;
  folder?: Directory;
};

function Address({
  entry,
  editors,
  folders,
}: {
  entry: Summary;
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
      {audience?.label ?? t.not_found}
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
}: Props) {
  const { t, date } = useText();
  const work = useWork();
  const [current, edit] = useState(initial);
  const [creating, create] = useState(false);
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
  if (current) {
    return (
      <DraftEditor
        key={version}
        org={org}
        editors={editors}
        folders={folders.value ?? []}
        initial={current}
        finish={finish}
        close={() => {
          if (initial) close();
          else {
            edit(undefined);
            listing.reload();
          }
        }}
        reload={open}
      />
    );
  }
  if (creating)
    return (
      <NewArticle
        org={org}
        editors={editors}
        scope={scope}
        folder={folder}
        open={open}
        close={() => create(false)}
      />
    );
  const items = listing.value?.items;
  return (
    <Modal title={t.drafts} busy={work.busy} close={close}>
      <div className="draftShelf">
        <p>{t.draftIntro}</p>
        <button className="primary" onClick={() => create(true)}>
          <Plus />
          {t.articleNew}
        </button>
        <Feedback work={work} />
        {items ? (
          <>
            {!items.length && <div className="empty">{t.draftEmpty}</div>}
            {items.map((item) => (
              <button
                key={item.id}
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

function NewArticle({
  org,
  editors,
  scope,
  folder,
  close,
  open,
}: Omit<Props, "initial" | "finish"> & { open: (data: Data) => void }) {
  const { t } = useText();
  const work = useWork(),
    folders = useFolders(org);
  const [title, rename] = useState("");
  const [parent, select] = useState(folder?.id ?? "");
  const [target, choose] = useState(
    folder
      ? scopeKey(folder)
      : editors.some((o) => o.key === scope)
        ? scope
        : "-",
  );
  const options =
    folders.value?.filter((f) => f.editable && scopeKey(f) === target) ?? [];
  const valid =
    editors.some((e) => e.key === target) &&
    (!parent || options.some((f) => f.id === parent));
  return (
    <Modal title={t.articleNew} busy={work.busy} close={close}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (valid)
            void work.run(async () =>
              open(
                await read(
                  api.POST(drafts, {
                    params: { path: { org_id: org.id } },
                    body: {
                      title,
                      ...scopeOf(target),
                      folder_id: parent || null,
                    },
                  }),
                ),
              ),
            );
        }}
      >
        <label>
          {t.draftTitle}
          <input
            required
            maxLength={96}
            value={title}
            onChange={(event) => rename(event.target.value)}
          />
        </label>
        <div className="stack">
          <strong>{t.draftAudience}</strong>
          <ScopeSelect
            items={
              target === "-"
                ? [{ key: "-", label: t.chooseImportAudience }, ...editors]
                : editors
            }
            value={target}
            change={(key) => {
              choose(key);
              select("");
            }}
            publishing
          />
        </div>
        <FolderChoice
          folder={parent}
          items={options}
          root={t.rootFolder}
          change={select}
          disabled={!folders.value || target === "-"}
        />
        {folders.error && <Loading state={folders} />}
        <Feedback work={work} />
        <div className="actions">
          <button type="button" onClick={close} disabled={work.busy}>
            {t.cancel}
          </button>
          <Submit busy={work.busy} disabled={!valid || !title.trim()}>
            {t.draftNew}
          </Submit>
        </div>
      </form>
    </Modal>
  );
}

type Mode = "rich" | "markdown" | "preview";
type Dialog = "publish" | "discard" | "exit" | "reload";

function DraftEditor({
  org,
  initial,
  editors,
  folders,
  close,
  finish,
  reload,
}: Pick<Props, "org" | "editors" | "close" | "finish"> & {
  initial: Data;
  folders: Directory[];
  reload: (data: Data) => void;
}) {
  const { t, number } = useText();
  const [stored, remember] = useState(initial);
  const [title, rename] = useState(initial.title);
  const [body, write] = useState(initial.markdown);
  const [mode, show] = useState<Mode>("rich");
  const [dialog, confirm] = useState<Dialog>();
  const [saving, setSaving] = useState(false);
  const [error, warn] = useState("");
  const lock = useRef(false);
  const [denied, deny] = useState(false);
  const params = { path: { org_id: org.id, draft_id: initial.id } };
  const dirty = title.trim() !== stored.title || body !== stored.markdown;
  const stale = stored.outdated || error === "draft_outdated";
  const conflict = error === "draft_conflict";
  const valid = !!title.trim() && body.length <= 120000;
  const canPost =
    valid && !stale && !conflict && !!body.trim() && !dirty && !saving;
  const finished = useRef(false);
  const current = useRef(stored);
  current.current = stored;
  useRefresh(() => {
    if (lock.current || finished.current) return;
    void read(api.GET(draft, { params }))
      .then((latest) => {
        if (lock.current || finished.current) return;
        if (
          latest.revision > current.current.revision ||
          latest.title !== current.current.title
        )
          warn("draft_conflict");
        else if (latest.outdated) warn("draft_outdated");
      })
      .catch((e) => {
        if (
          !finished.current &&
          ["unauthorized", "not_found", "forbidden"].includes(reason(e))
        )
          deny(true);
      });
  });
  async function save() {
    if (
      lock.current ||
      !dirty ||
      !valid ||
      conflict ||
      denied ||
      finished.current
    )
      return;
    lock.current = true;
    setSaving(true);
    try {
      const data = await read(
        api.PUT(draft, {
          params,
          body: { title, markdown: body, revision: stored.revision },
        }),
      );
      current.current = data;
      remember(data);
      warn("");
    } catch (e) {
      if (["unauthorized", "not_found", "forbidden"].includes(reason(e)))
        deny(true);
      else warn(reason(e));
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
  }, [dirty, title, body, saving, error, dialog, valid, denied]);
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
  const modes = [
    [PenLine, "rich", t.articleRich],
    [Code2, "markdown", t.articleMarkdown],
    [Eye, "preview", t.articlePreview],
  ] as const;
  const address = (
    <Address entry={stored} editors={editors} folders={folders} />
  );
  return (
    <Modal title={t.draftPrivate} busy={saving} close={leave}>
      <div
        className="draftEditor"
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
            {address}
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
        {mode === "preview" || stored.document_id ? (
          <h1>{title}</h1>
        ) : (
          <input
            className="articleTitle"
            aria-label={t.draftTitle}
            value={title}
            maxLength={96}
            required
            onChange={(event) => {
              if (error && !conflict && !stale) warn("");
              rename(event.target.value);
            }}
          />
        )}
        {mode === "markdown" ? (
          <label className="articleCode">
            <small>{t.articleFormatHint}</small>
            <textarea
              aria-label={t.articleMarkdown}
              value={body}
              onChange={(event) => change(event.target.value)}
              spellCheck={false}
            />
          </label>
        ) : (
          <Suspense fallback={<p role="status">{t.loading}</p>}>
            <RichArticle
              key={mode}
              source={body}
              media={
                "/api/v1/organizations/" +
                org.id +
                "/article-drafts/" +
                initial.id
              }
              draft={params.path}
              change={mode === "rich" ? change : undefined}
            />
          </Suspense>
        )}
        <div className="draftStatus">
          <small role="status">
            {saving ? (
              <>
                <LoaderCircle className="spin" size={14} />
                {t.draftSaving}
              </>
            ) : dirty ? (
              t.draftChanged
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
        {(stale || error || !valid) && (
          <p className="error" role="alert">
            {!valid
              ? title.trim()
                ? t.articleLong
                : t.draftTitle
              : message(t, stale ? "draft_outdated" : error)}
          </p>
        )}
        <div className="row split draftActions">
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
          <div className="row">
            {conflict ? (
              <button onClick={() => confirm("reload")}>{t.draftReload}</button>
            ) : (
              <button
                disabled={saving || !valid}
                onClick={() => (dirty ? void save() : leave())}
              >
                {dirty && <Save />}
                {dirty ? t.save : t.close}
              </button>
            )}
            <button
              className="primary"
              disabled={!canPost}
              onClick={() => confirm("publish")}
            >
              <Send />
              {t.articlePublish}
            </button>
          </div>
        </div>
        {dialog === "exit" && (
          <Confirm
            title={t.draftExit}
            label={t.draftLeave}
            description={t.draftWarning}
            close={() => confirm(undefined)}
            submit={async () => close()}
          />
        )}
        {dialog === "reload" && (
          <Confirm
            title={t.draftReload}
            label={t.draftReload}
            description={t.draftWarning}
            close={() => confirm(undefined)}
            submit={async () => reload(await read(api.GET(draft, { params })))}
          />
        )}
        {dialog === "discard" && (
          <Confirm
            title={t.draftDelete}
            label={t.draftDiscard}
            description={stored.title}
            close={() => confirm(undefined)}
            submit={async () => {
              await read(
                api.DELETE(draft, {
                  params: { ...params, query: { revision: stored.revision } },
                }),
              );
              finished.current = true;
              close();
            }}
          />
        )}
        {dialog === "publish" && (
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
            submit={async () => {
              await read(
                api.POST(
                  "/api/v1/organizations/{org_id}/article-drafts/{draft_id}/publish",
                  { params, body: { revision: stored.revision } },
                ),
              );
              finished.current = true;
              finish();
            }}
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
}: {
  org: Org;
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
        <Reader org={org} id={id} version={version} close={() => open(false)} />
      )}
    </>
  );
}

function Reader({
  org,
  id,
  version,
  close,
}: {
  org: Org;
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
              source={state.value.markdown}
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
          </Suspense>
        ) : (
          <Loading state={state} />
        )}
      </div>
    </Modal>
  );
}
