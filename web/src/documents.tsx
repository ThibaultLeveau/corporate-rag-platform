import { CoverageNotice } from "./coverage";
import { versionDetails } from "./client";
import {
  wordParts,
  acceptFiles,
  extension,
  FormatList,
  OriginalPolicy,
  selectionError,
} from "./formats";
import {
  lazy,
  Suspense,
  useEffect,
  useState,
  useRef,
  type DragEvent,
} from "react";
import {
  Inbox,
  CalendarClock,
  FilePenLine,
  FolderPlus,
  FolderInput,
  UsersRound,
  Tags,
  Archive,
  X,
  MessageSquare,
  CheckCircle2,
  Ellipsis,
  FileText,
  FolderOpen,
  Hourglass,
  ScanText,
  SearchCheck,
  LoaderCircle,
  PenLine,
  Replace,
  RotateCcw,
  Trash2,
  Upload,
  TriangleAlert,
  Users,
  Network,
  Building2,
} from "lucide-react";
import {
  api,
  read,
  useLoad,
  useWork,
  useRequestKey,
  reason,
  Failure,
  type Model,
  type Org,
} from "./client";
import {
  Feedback,
  Loading,
  Modal,
  Confirm,
  Actions,
  SearchBox,
  Header,
  useReturnFocus,
  type Close,
} from "./shared";
import {
  Pager,
  ScopeSelect,
  FileLink,
  Passage,
  scopeKey,
  scopeOf,
  useRefresh,
  useScopes,
} from "./knowledge";
import { message, useText } from "./i18n";
import {
  FolderRail,
  Recursive,
  useFolderPath,
  type Directory,
  type Focus,
  selectionOf,
} from "./folders";
import { audiences, FilingDialog, type Batch, type Filing } from "./filing";
import type { Initial } from "./imports";
import { Diagnostic } from "./diagnostics";
import {
  dropped as dropFiles,
  payload,
  archiveExtension,
} from "./import-files";
import { SearchChecks, usePassages } from "./probes";
import { Articles, ArticleLink } from "./articles";
import { Review } from "./review";
import { Maintenance, PolicyDialog } from "./maintenance";
import { AccessPanel, Filters, type Criteria, type View } from "./catalogue";
import { Comparison } from "./versions";
import { maximumSelection, pageSelection } from "./page-selection";
import { BatchReview, useLibraryBatch } from "./library-batch";
import { VersionNote } from "./version-note";

const ImportCenter = lazy(async () => ({
  default: (await import("./imports")).ImportCenter,
}));

type Doc = Model["Document"];
type Stage = Model["VersionDetails"]["state"];
type Mode =
  | "maintenance"
  | "articles"
  | "review"
  | "preview"
  | "more"
  | "rename"
  | "delete"
  | "replaceFile"
  | "import";
const site = "/api/v1/organizations/{org_id}/documents";
const resource = "/api/v1/organizations/{org_id}/documents/{document_id}";
const stages: Stage[] = ["pending", "indexing", "review", "ready", "failed"];
type Props = { org: Org; doc: Doc };
function path(org: Org, doc: Doc) {
  return { path: { org_id: org.id, document_id: doc.id } };
}

export function Documents({
  org,
  ask,
}: {
  org: Org;
  ask: (focus: Focus) => void;
}) {
  const { t, date, number } = useText();
  const { access, options, editors } = useScopes(org);
  const [filter, search] = useState("");
  const [title, apply] = useState("");
  const [scope, choose] = useState("");
  const [status, setStatus] = useState<Stage>();
  const [page, move] = useState(0);
  const [dialog, open] = useState<{
    mode: Mode;
    draft?: Model["ArticleDraft"];
    startNew?: boolean;
    id?: string;
    version?: number;
    files?: File[];
    target?: Directory;
  }>();
  const [action, file] = useState<Filing>();
  const [folder, selectFolder] = useState("");
  const [recursive, include] = useState(false);
  const [criteria, refine] = useState<Criteria>({});
  const [view, setView] = useState<View>("all");
  const [archived, archive] = useState(false);
  const [reviews, showReviews] = useState(false);
  const [center, showCenter] = useState<Initial>();
  const centerButton = useRef<HTMLButtonElement>(null);
  useReturnFocus(!!center, () => centerButton.current);
  useReturnFocus(reviews, () => {
    const menu = document.querySelector<HTMLButtonElement>(".folderToggle");
    return menu?.offsetWidth
      ? menu
      : document.querySelector<HTMLButtonElement>(
          ".railItem[aria-pressed=true]",
        );
  });
  const [picked, pick] = useState<string[]>([]);
  const dragging = useRef<Batch | undefined>(undefined);
  const [dropping, showDrop] = useState(false);
  const folders = useFolderPath(org, scope, folder);
  const current = folders.value?.trail.at(-1);
  const canEdit = folder ? current?.editable : editors.length > 0;
  const work = useWork();
  useEffect(() => {
    if (filter.trim() === title) return;
    const timer = setTimeout(() => {
      apply(filter.trim());
      move(0);
      pick([]);
    }, 225);
    return () => clearTimeout(timer);
  }, [filter, title]);
  const query = {
    ...scopeOf(scope),
    folder_id: folder || undefined,
    include_subfolders: !!folder && recursive,
    query: title,
    ...criteria,
    recent: view === "recent",
    attention: view === "attention",
    due: view === "due" || !!criteria.due,
    archived,
    state: status,
    offset: page * 20,
    limit: 20,
  };
  const listing = useLoad(
    () => read(api.GET(site, { params: { path: { org_id: org.id }, query } })),
    JSON.stringify([org.id, query]),
  );
  const rows = listing.value?.items;
  const active = rows?.some(
    (d) =>
      versionDetails(d.latest).state === "pending" ||
      versionDetails(d.latest).state === "indexing",
  );
  useRefresh(listing.reload, active ? 1200 : 6000);
  const doc = rows?.find((d) => d.id === dialog?.id);
  const batch = useLibraryBatch(org, query, picked);
  const { docs: selection, valid } = batch;
  const onPage = pageSelection(picked, rows?.map((d) => d.id) ?? []);
  const focusPage = useRef(false);
  const list = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!focusPage.current || !rows) return;
    focusPage.current = false;
    const control = list.current?.querySelector<HTMLInputElement>(
      ".docName input:not(:disabled)",
    );
    (control ?? list.current)?.focus();
  }, [rows]);
  const editable = valid && selection.every((d) => d.editable);
  const selectedAudiences = audiences({ docs: selection });
  useEffect(() => {
    if (!action || !picked.length) return;
    const targets =
      action.action === "tags"
        ? action.docs
        : "batch" in action
          ? action.batch.docs
          : undefined;
    if (
      targets?.some((doc) => picked.includes(doc.id)) &&
      (batch.invalid || (valid && !editable))
    )
      file(undefined);
  }, [batch.invalid, editable, valid, action, picked]);
  const close = () => open(undefined);
  const finish = () => {
    close();
    pick([]);
    listing.reload();
  };
  function navigate(id: string, showArchive = false, nextView: View = "all") {
    setView(nextView);
    selectFolder(id);
    archive(showArchive);
    refine({});
    setStatus(undefined);
    include(!!id);
    search("");
    apply("");
    pick([]);
    move(0);
    work.clear();
  }
  function drag(e: DragEvent, batch: Batch) {
    dragging.current = batch;
    e.dataTransfer.effectAllowed = "move";
    e.dataTransfer.setData("application/x-corporate-library", "move");
  }
  function drop(e: DragEvent, target?: Directory) {
    e.preventDefault();
    showDrop(false);
    if (
      e.dataTransfer.files.length &&
      (target ? target.editable : canEdit) &&
      !archived
    ) {
      const transfer = e.dataTransfer;
      const directory = Array.from(transfer.items).some(
        (i) => i.webkitGetAsEntry?.()?.isDirectory,
      );
      if (
        directory ||
        transfer.files.length > 1 ||
        archiveExtension(transfer.files[0]?.name ?? "")
      ) {
        void work.run(async () =>
          showCenter({
            selection: await dropFiles(transfer),
            start: true,
            folder: target ?? current,
          }),
        );
      } else {
        open({
          mode: "import",
          files: Array.from(transfer.files),
          target: target ?? current,
        });
      }
    } else if (
      target &&
      dragging.current &&
      e.dataTransfer.types.includes("application/x-corporate-library")
    ) {
      const sources = audiences(dragging.current);
      file({
        action:
          sources.size === 1 && sources.has(scopeKey(target))
            ? "move"
            : "transfer",
        batch: dragging.current,
        target,
      });
    }
    dragging.current = undefined;
  }
  function askLibrary(ids: string[]) {
    ask({
      scope,
      folder,
      recursive: !!folder && recursive,
      selected: [...ids].sort(),
    });
  }
  const focus: Focus = {
    scope,
    folder,
    recursive: !!folder && recursive,
    selected: picked,
  };
  if (!access.value) return <Loading state={access} />;
  if (reviews && editors.length)
    return (
      <Maintenance
        key={org.id}
        org={org}
        editors={editors}
        close={() => {
          showReviews(false);
          finish();
        }}
      />
    );
  if (center && editors.length)
    return (
      <Suspense fallback={<p role="status">{t.loading}</p>}>
        <ImportCenter
          key={org.id}
          org={org}
          editors={editors}
          options={options}
          initial={center}
          scope={scope}
          close={() => {
            showCenter(undefined);
            folders.reload();
            finish();
          }}
        />
      </Suspense>
    );
  return (
    <>
      <Header title={t.documents}>
        {canEdit && !archived && (
          <div className="row libraryActions">
            <button
              ref={centerButton}
              className="openImports"
              aria-label={t.importCenter}
              title={t.importCenter}
              onClick={() => showCenter({ folder: current, focus })}
            >
              <Inbox />
              <span>{t.importCenter}</span>
            </button>
            <button
              className="newDirectory"
              aria-label={t.newFolder}
              title={t.newFolder}
              onClick={() => file({ action: "new", parent: current })}
            >
              <FolderPlus />
              <span>{t.newFolder}</span>
            </button>
            <button
              className="createArticle"
              aria-label={t.catalogueNew}
              title={t.catalogueNew}
              onClick={() => open({ mode: "articles", startNew: true })}
            >
              <FilePenLine />
              <span>{t.catalogueNew}</span>
            </button>
            <button
              className="primary"
              onClick={() => open({ mode: "import", target: current })}
            >
              <Upload />
              {t.import}
            </button>
          </div>
        )}
      </Header>
      <div
        className="libraryLayout"
        onDragEnd={() => {
          dragging.current = undefined;
          showDrop(false);
        }}
      >
        <FolderRail
          org={org}
          scope={scope}
          state={folders}
          options={options}
          folder={folder}
          archived={archived}
          editing={!!editors.length}
          view={view}
          switchView={(next) => navigate("", false, next)}
          drafts={() => open({ mode: "articles" })}
          reviews={() => showReviews(true)}
          choose={navigate}
          actions={(node) =>
            file(
              archived
                ? { action: "release", batch: { folder: node } }
                : { action: "folder", node },
            )
          }
          drag={(e, node) => drag(e, { folder: node })}
          drop={drop}
        />
        <div
          className="libraryContent"
          onDragOver={(e) => {
            if (
              e.dataTransfer.types.includes("Files") &&
              canEdit &&
              !archived
            ) {
              e.preventDefault();
              showDrop(true);
            }
          }}
          onDragLeave={(e) => {
            if (
              !e.currentTarget.contains(
                e.relatedTarget instanceof Node ? e.relatedTarget : null,
              )
            )
              showDrop(false);
          }}
          onDrop={(e) => drop(e)}
        >
          {dropping && (
            <div className="dropSheet">
              <Upload />
              {t.dropFiles}
            </div>
          )}
          {current && (
            <div className="libraryPath">
              <div className="pathTrail">
                {folders.value?.trail.map((n) => (
                  <button
                    key={n.id}
                    className="link"
                    onClick={() => navigate(n.id)}
                    disabled={n.id === folder}
                  >
                    {n.root && !scopeKey(n) ? t.commonOnly : n.name}
                  </button>
                ))}
              </div>
              <Recursive
                checked={recursive}
                change={(v) => {
                  include(v);
                  pick([]);
                  refine({});
                  move(0);
                }}
              />
              {!archived &&
                org.ready &&
                rows?.some((d) => d.published) &&
                !picked.length && (
                  <button className="link" onClick={() => askLibrary([])}>
                    <MessageSquare />
                    {t.askFolder}
                  </button>
                )}
            </div>
          )}
          {view !== "all" && (
            <div className="viewNote">
              <strong>
                {view === "recent"
                  ? t.catalogueRecent
                  : view === "due"
                    ? t.catalogueReview
                    : t.catalogueAttention}
              </strong>
              <span>
                {view === "recent" ? t.catalogueMonth : t.catalogueEditing}
              </span>
            </div>
          )}
          <div className="docFilters">
            <SearchBox
              value={filter}
              change={(text) => {
                search(text);
                if (text.trim() !== title) pick([]);
              }}
              label={t.catalogueSearch}
              maxLength={96}
            />
            <ScopeSelect
              items={options}
              value={scope}
              change={(key) => {
                choose(key);
                navigate("", archived, view);
              }}
            />
            <select
              value={status ?? ""}
              aria-label={t.status}
              onChange={(e) => {
                setStatus(stages.find((stage) => stage === e.target.value));
                pick([]);
                move(0);
              }}
            >
              <option value="">{t.allStages}</option>
              {stages.map((stage) => (
                <option key={stage} value={stage}>
                  {t[stage]}
                </option>
              ))}
            </select>
            <Filters
              org={org}
              scope={scope}
              query={query}
              options={options}
              criteria={criteria}
              canReview={!!editors.length && !archived && view !== "due"}
              change={(next) => {
                refine(next);
                move(0);
                pick([]);
              }}
            />
          </div>
          <Feedback work={work} />
          {!!picked.length && (
            <div className="selectionBar" role="group" aria-label={t.selection}>
              <BatchReview batch={batch} options={options} apply={pick} />
              <button
                className="icon"
                aria-label={t.clearSelection}
                onClick={() => pick([])}
              >
                <X />
              </button>
              {onPage.exceeds && valid && (
                <span className="pageLimit" role="status">
                  {t.pageOverLimit}
                </span>
              )}
              <div className="batchCommands">
                {valid &&
                  !archived &&
                  selection.every((d) => d.published) &&
                  org.ready && (
                    <button onClick={() => askLibrary(picked)}>
                      <MessageSquare />
                      {t.askFrom}
                    </button>
                  )}
                {editable && !archived && (
                  <>
                    <button
                      onClick={() => file({ action: "tags", docs: selection })}
                    >
                      <Tags />
                      {t.tags}
                    </button>
                    {selectedAudiences.size === 1 && (
                      <button
                        onClick={() =>
                          file({ action: "move", batch: { docs: selection } })
                        }
                      >
                        <FolderInput />
                        {t.transfer}
                      </button>
                    )}
                    {(selectedAudiences.size > 1 ||
                      editors.some((o) => !selectedAudiences.has(o.key))) && (
                      <button
                        onClick={() =>
                          file({
                            action: "transfer",
                            batch: { docs: selection },
                          })
                        }
                      >
                        <UsersRound />
                        {t.changeAudience}
                      </button>
                    )}
                  </>
                )}
                {editable && (
                  <button
                    onClick={() =>
                      file({
                        action: archived ? "release" : "archive",
                        batch: { docs: selection },
                      })
                    }
                  >
                    <Archive />
                    {archived ? t.archiveActions : t.archiveItems}
                  </button>
                )}
              </div>
            </div>
          )}
          {!rows ? (
            <Loading state={listing} />
          ) : (
            <section
              className="box"
              ref={list}
              tabIndex={-1}
              aria-label={t.documents}
            >
              {rows.length ? (
                <>
                  <div
                    className={
                      "docRow docHeading" +
                      (page || (listing.value?.total ?? 0) > 20
                        ? " pageHeading"
                        : "")
                    }
                  >
                    <label className="check">
                      <input
                        type="checkbox"
                        aria-label={t.selectPage}
                        checked={onPage.checked}
                        ref={(node) => {
                          if (node) node.indeterminate = onPage.partial;
                        }}
                        disabled={onPage.exceeds || batch.invalid}
                        onChange={() => pick(onPage.next)}
                      />
                      {t.title} · {number(listing.value?.total ?? 0)}
                    </label>
                    <span>{t.audience}</span>
                    <span>{t.status}</span>
                    <span>{t.version}</span>
                  </div>
                  {rows.map((d) => {
                    const key = scopeKey(d),
                      audience = options.find((o) => o.key === key);
                    const Icon = d.team_id
                      ? Users
                      : d.branch_id
                        ? Network
                        : Building2;
                    const checked = picked.includes(d.id);
                    const location = d.folder_name;
                    const edition = listing.value?.published_editions?.[
                      d.id
                    ] ?? {
                      created: d.latest.created,
                      format: versionDetails(d.latest).format,
                    };
                    const draggable =
                      d.editable && !archived && (!checked || editable);
                    return (
                      <div
                        key={d.id}
                        className={"docRow" + (checked ? " selectedRow" : "")}
                        draggable={draggable}
                        onDragStart={(e) => {
                          if (draggable)
                            drag(e, { docs: checked ? selection : [d] });
                        }}
                      >
                        <div className="docName">
                          <label className="check">
                            <input
                              type="checkbox"
                              aria-label={t.pickFile + " · " + d.title}
                              checked={checked}
                              disabled={
                                batch.invalid ||
                                (!checked && picked.length >= maximumSelection)
                              }
                              onChange={(e) =>
                                pick(
                                  e.target.checked
                                    ? [...picked, d.id]
                                    : picked.filter((id) => id !== d.id),
                                )
                              }
                            />
                          </label>
                          {d.article ? <FilePenLine /> : <FileText />}
                          <div className="grow">
                            {archived ? (
                              <strong>{d.title}</strong>
                            ) : (
                              <button
                                className="fileButton"
                                onClick={() =>
                                  open({
                                    mode: d.published ? "preview" : "more",
                                    id: d.id,
                                  })
                                }
                              >
                                {d.title}
                              </button>
                            )}
                            {d.servicenow && (
                              <small>
                                ServiceNow · {d.servicenow.number} · v
                                {d.servicenow.revision} ·{" "}
                                {d.servicenow.language.toUpperCase()} ·{" "}
                                <a
                                  href={d.servicenow.url}
                                  target="_blank"
                                  rel="noreferrer"
                                >
                                  {t.snOpen}
                                </a>
                              </small>
                            )}
                            <small>
                              {d.article
                                ? t.article
                                : edition.format.toUpperCase()}{" "}
                              · {date(edition.created)}
                              {location && d.folder_id !== folder
                                ? " · " + location
                                : ""}
                            </small>
                            <CoverageNotice
                              compact
                              parts={d.published_logical_parts}
                              pages={d.published_excluded_pages}
                            />
                            {!!d.tags?.length && (
                              <div className="fileTags">
                                {d.tags.map((label) => (
                                  <span key={label}>{label}</span>
                                ))}
                              </div>
                            )}
                          </div>
                        </div>
                        <div className="audience" title={audience?.label}>
                          <Icon size={15} />
                          <span>{key ? audience?.title : t.common}</span>
                        </div>
                        {archived ? (
                          <span className="pill">
                            <Archive />
                            {t.archives}
                          </span>
                        ) : d.editable &&
                          versionDetails(d.latest).state === "review" ? (
                          <button
                            className="reviewPrompt"
                            aria-label={t.reviewOpen + " · " + d.title}
                            onClick={() =>
                              open({
                                mode: "review",
                                id: d.id,
                                version: d.latest.number,
                              })
                            }
                          >
                            <ScanText />
                            {t.review}
                          </button>
                        ) : (
                          <StageLabel version={d.latest} />
                        )}
                        <div className="version">
                          v{number(d.latest.number)}
                          {d.published && d.published !== d.latest.number ? (
                            <small>
                              {t.activeVersion} · v{number(d.published)}
                            </small>
                          ) : null}
                        </div>
                        {archived ? (
                          <button
                            className="icon"
                            aria-label={t.archiveActions + " · " + d.title}
                            onClick={() =>
                              file({ action: "release", batch: { docs: [d] } })
                            }
                          >
                            <Ellipsis />
                          </button>
                        ) : (
                          <button
                            className="icon"
                            aria-label={t.more + " · " + d.title}
                            onClick={() => open({ mode: "more", id: d.id })}
                          >
                            <Ellipsis />
                          </button>
                        )}
                      </div>
                    );
                  })}
                </>
              ) : (
                <div className="empty">
                  <FolderOpen />
                  {title ||
                  status ||
                  Object.values(criteria).some(Boolean) ||
                  view !== "all"
                    ? t.noMatch
                    : archived
                      ? t.emptyArchive
                      : folder
                        ? t.noFolderDocs
                        : scope.startsWith("t")
                          ? t.noTeamDocs
                          : t.noDocs}
                </div>
              )}
              <Pager
                page={page}
                move={(n) => {
                  focusPage.current = true;
                  move(n);
                }}
                more={(page + 1) * 20 < (listing.value?.total ?? 0)}
              />
            </section>
          )}
        </div>
      </div>
      {action && (
        <FilingDialog
          key={action.action}
          org={org}
          editors={editors}
          scope={scope}
          value={action}
          set={file}
          close={() => file(undefined)}
          finish={(notice, id) => {
            file(undefined);
            finish();
            if (id !== undefined) {
              if (id) choose("");
              navigate(id, notice === "archiveSaved" ? false : archived);
            }
            folders.reload();
            work.setNotice(notice);
          }}
        />
      )}
      {dialog?.mode === "articles" && editors.length > 0 && (
        <Articles
          org={org}
          editors={editors}
          scope={scope}
          folder={current}
          initial={dialog.draft}
          startNew={dialog.startNew}
          close={close}
          finish={() => {
            search("");
            refine({});
            setStatus(undefined);
            move(0);
            finish();
            work.setNotice("articleSubmitted");
          }}
        />
      )}
      {dialog?.mode === "import" && (
        <UploadDialog
          org={org}
          bulk={() => {
            showCenter({ start: true, folder: dialog.target });
            close();
          }}
          editors={editors}
          scope={dialog.target ? scopeKey(dialog.target) : scope}
          folder={dialog.target}
          dropped={dialog.files}
          close={close}
          finish={() => {
            search("");
            refine({});
            setStatus(undefined);
            move(0);
            finish();
            work.setNotice("uploaded");
          }}
        />
      )}
      {doc && dialog?.mode === "replaceFile" && (
        <UploadDialog
          org={org}
          doc={doc}
          editors={editors}
          scope={scopeKey(doc)}
          close={close}
          finish={finish}
        />
      )}
      {doc?.editable && dialog?.mode === "maintenance" && (
        <PolicyDialog
          org={org}
          id={doc.id}
          editors={editors}
          close={close}
          done={(result) => {
            finish();
            work.setNotice(result);
          }}
        />
      )}
      {doc && (dialog?.mode === "more" || dialog?.mode === "preview") && (
        <Details
          key={doc.id}
          options={options}
          initial={dialog.mode === "more" ? "versions" : "preview"}
          focus={focus}
          reload={listing.reload}
          editArticle={(draft) => open({ mode: "articles", draft })}
          org={org}
          doc={doc}
          close={close}
          finish={finish}
          change={(mode) =>
            open({ mode, id: doc.id, version: doc.latest.number })
          }
        />
      )}
      {doc?.editable &&
        dialog?.mode === "review" &&
        versionDetails(doc.latest).state === "review" &&
        doc.latest.number === dialog.version && (
          <Review
            queued={() => {
              finish();
              work.setNotice("readWait");
            }}
            org={org}
            doc={doc}
            close={close}
            finish={(approved) => {
              finish();
              work.setNotice(approved ? "reviewApproved" : "reviewRejected");
            }}
          />
        )}
      {doc && dialog?.mode === "rename" && (
        <Rename doc={doc} org={org} close={close} finish={finish} />
      )}
      {doc && dialog?.mode === "delete" && (
        <Confirm
          title={t.confirmFile}
          description={
            <>
              <strong>{doc.title}</strong>
              <br />
              {t.deleteSelectionWarning}
            </>
          }
          label={t.delete}
          close={close}
          submit={async () => {
            await read(api.DELETE(resource, { params: path(org, doc) }));
            finish();
          }}
        />
      )}
    </>
  );
}

function StageLabel({ version }: { version: Model["Version"] }) {
  const { t } = useText();
  const stage = versionDetails(version).state;
  const Icon = {
    pending: Hourglass,
    indexing: LoaderCircle,
    review: ScanText,
    ready: CheckCircle2,
    failed: TriangleAlert,
  }[stage];
  return (
    <span
      className={
        "pill " +
        (stage === "ready" ? "green" : stage === "failed" ? "red" : "")
      }
    >
      <Icon className={stage === "indexing" ? "spin" : ""} />
      {t[stage]}
    </span>
  );
}

type Section = "preview" | "body" | "versions" | "access" | "processing";

function Details({
  focus,
  initial,
  options,
  reload,
  editArticle,
  org,
  doc,
  close,
  change,
  finish,
}: Props & {
  focus: Focus;
  initial: Section;
  options: ReturnType<typeof useScopes>["options"];
  reload: Close;
  editArticle: (entry: Model["ArticleDraft"]) => void;
  close: Close;
  change: (mode: Mode) => void;
  finish: Close;
}) {
  const { t, date, number } = useText();
  const work = useWork();
  const [page, move] = useState(0);
  const openDraft = useRequestKey();
  const [section, browse] = useState(initial);
  const items: Record<Section, string> = {
    preview: t.articlePreview,
    body: t.catalogueBody,
    versions: t.versions,
    access: t.catalogueAccess,
    processing: t.catalogueProcessing,
  };
  const sections: Section[] = [
    "preview",
    "body",
    "versions",
    "access",
    ...(doc.editable ? ["processing" as const] : []),
  ];
  const [report, diagnose] = useState<number>();
  const [note, annotate] = useState<number>();
  const [withdrawn, recover] = useState<{
    version: number;
    latest: number;
    key: string;
  }>();
  const retryKey = useRef<{ version: number; key: string } | undefined>(
    undefined,
  );
  const [comparison, compare] = useState<{
    version: number;
    against?: number;
  }>();
  const versions = useLoad(
    () =>
      section !== "versions"
        ? Promise.resolve([])
        : read(
            api.GET(
              "/api/v1/organizations/{org_id}/documents/{document_id}/versions",
              {
                params: {
                  ...path(org, doc),
                  query: {
                    offset: page * 10,
                    limit: 11,
                    include_notes: doc.editable,
                  },
                },
              },
            ),
          ),
    [
      section,
      page,
      doc.latest.number,
      versionDetails(doc.latest).state,
      doc.editable,
    ].join("-"),
  );
  const browsing = doc.editable && comparison && !comparison.against;
  if (doc.editable && withdrawn) {
    return (
      <Confirm
        title={t.readSlides + " · v" + number(withdrawn.version)}
        danger={false}
        description={
          <>
            <strong>{doc.title}</strong>
            <br />
            {t.readSlidesHint}
          </>
        }
        close={() => recover(undefined)}
        label={t.readSlides}
        submit={async () => {
          await read(
            api.POST(
              "/api/v1/organizations/{org_id}/documents/{document_id}/versions/{version}/restore",
              {
                params: {
                  path: { ...path(org, doc).path, version: withdrawn.version },
                  header: { "Idempotency-Key": withdrawn.key },
                },
                body: { expected_latest: withdrawn.latest },
              },
            ),
          );
          finish();
        }}
      />
    );
  }
  if (doc.editable && comparison?.against) {
    return (
      <Comparison
        key={comparison.version + "-" + comparison.against}
        org={org}
        doc={doc}
        version={comparison.version}
        against={comparison.against}
        finish={finish}
        back={() => compare(undefined)}
        chooseTarget={() => {
          move(0);
          compare({ version: comparison.version });
        }}
      />
    );
  }
  return (
    <Modal
      panel
      title={browsing ? t.chooseTarget : doc.title}
      close={browsing ? () => compare(undefined) : close}
      busy={work.busy}
    >
      {!browsing && (
        <div
          className="detailSections"
          role="group"
          aria-label={t.catalogueTabs}
        >
          {sections.map((name) => (
            <button
              type="button"
              aria-pressed={section === name}
              key={name}
              onClick={() => {
                browse(name);
                move(0);
                work.clear();
              }}
            >
              {items[name]}
            </button>
          ))}
        </div>
      )}
      {section === "access" && (
        <AccessPanel org={org} doc={doc} options={options} reload={reload} />
      )}
      {section === "processing" &&
        (doc.editable ? (
          <Diagnostic
            focus={focus}
            org={org}
            doc={doc.id}
            version={doc.latest.number}
            embedded
            close={close}
            finish={finish}
          />
        ) : (
          <p role="alert">{t.not_found}</p>
        ))}
      {(section === "preview" || section === "body") &&
        (doc.published ? (
          <Preview
            key={section}
            org={org}
            doc={doc}
            focus={focus}
            overview={section === "preview"}
            all={() => browse("body")}
          />
        ) : (
          <p>{t.catalogueNoText}</p>
        ))}
      {section === "versions" && (
        <>
          {!browsing && (
            <>
              <CoverageNotice
                parts={doc.published_logical_parts}
                pages={doc.published_excluded_pages}
              />
              <div className="row">
                {doc.published && (
                  <FileLink
                    org={org}
                    id={doc.id}
                    version={doc.published}
                    restricted={doc.published_preview_only}
                  />
                )}
                {!doc.editable && <span className="pill">{t.readOnly}</span>}
              </div>
              {doc.latest.error && (
                <p className="error">{message(t, doc.latest.error)}</p>
              )}
              {doc.editable && (
                <div className="docActions">
                  {versionDetails(doc.latest).state === "review" && (
                    <button
                      className="primary"
                      onClick={() => change("review")}
                    >
                      <ScanText />
                      {t.reviewOpen}
                    </button>
                  )}
                  {versionDetails(doc.latest).state === "failed" &&
                    doc.latest.retryable && (
                      <button
                        disabled={work.busy}
                        className="primary"
                        onClick={() =>
                          work.run(async () => {
                            if (retryKey.current?.version !== doc.latest.number)
                              retryKey.current = {
                                version: doc.latest.number,
                                key: crypto.randomUUID(),
                              };
                            await read(
                              api.POST(
                                "/api/v1/organizations/{org_id}/documents/{document_id}/retry",
                                {
                                  params: {
                                    ...path(org, doc),
                                    header: {
                                      "Idempotency-Key": retryKey.current.key,
                                    },
                                    query: {
                                      expected_latest: doc.latest.number,
                                    },
                                  },
                                },
                              ),
                            );
                            finish();
                          })
                        }
                      >
                        <RotateCcw />
                        {t.retry}
                      </button>
                    )}
                  <button onClick={() => change("maintenance")}>
                    <CalendarClock />
                    {t.policy}
                  </button>
                  <button onClick={() => change("rename")}>
                    <PenLine />
                    {t.rename}
                  </button>
                  {doc.article ? (
                    (versionDetails(doc.latest).state === "ready" ||
                      versionDetails(doc.latest).state === "failed") && (
                      <button
                        disabled={work.busy}
                        onClick={() =>
                          void work.run(async () =>
                            editArticle(
                              await openDraft(
                                "article",
                                {
                                  ...path(org, doc),
                                  expected_latest: doc.latest.number,
                                },
                                (header) =>
                                  read(
                                    api.POST(
                                      "/api/v1/organizations/{org_id}/documents/{document_id}/draft",
                                      {
                                        params: { ...path(org, doc), header },
                                        body: {
                                          expected_latest: doc.latest.number,
                                        },
                                      },
                                    ),
                                  ),
                              ),
                            ),
                          )
                        }
                      >
                        <FilePenLine />
                        {t.articleEdit}
                      </button>
                    )
                  ) : (
                    <button onClick={() => change("replaceFile")}>
                      <Replace />
                      {t.replaceFile}
                    </button>
                  )}
                  <button
                    className="textDanger"
                    onClick={() => change("delete")}
                  >
                    <Trash2 />
                    {t.delete}
                  </button>
                </div>
              )}
              <Feedback work={work} />
              <h3>{t.versions}</h3>
            </>
          )}
          {browsing && (
            <p>
              {doc.title} · v{number(comparison.version)}
            </p>
          )}
          {versions.value ? (
            <div>
              {versions.value.slice(0, 10).map((v) => (
                <div key={v.number} className="versionLine">
                  <div>
                    <strong>
                      v{number(v.number)} ·{" "}
                      {versionDetails(v).format.toUpperCase()}
                    </strong>
                    {v.number === doc.published ? " · " + t.activeVersion : ""}
                    <small>
                      {date(v.created)}
                      {v.preview_only ? " · " + t.previewOnly : ""}
                    </small>
                    <CoverageNotice
                      compact
                      parts={wordParts(versionDetails(v).format)}
                      pages={v.excluded_pages}
                    />
                    {!!v.ocr_count && (
                      <small>
                        {t.reviewCount} · {number(v.ocr_count)} ·{" "}
                        {t.correctionCount} · {number(v.corrected_count ?? 0)}
                      </small>
                    )}
                    {v.restored_from && (
                      <small>
                        {t.restoredFrom} v{number(v.restored_from)}
                      </small>
                    )}
                    {v.passage_count != null && v.reused_count != null && (
                      <small>
                        {t.reused} {number(v.reused_count)} /{" "}
                        {number(v.passage_count)}
                      </small>
                    )}
                  </div>
                  <div className="versionTools">
                    <StageLabel version={v} />
                    {doc.editable &&
                      !browsing &&
                      !doc.article &&
                      (v.error === "presentation_review" ||
                        v.error === "document_review") &&
                      ["ready", "failed"].includes(
                        versionDetails(doc.latest).state,
                      ) && (
                        <button
                          type="button"
                          className="link"
                          onClick={() =>
                            recover({
                              key: crypto.randomUUID(),
                              version: v.number,
                              latest: doc.latest.number,
                            })
                          }
                        >
                          {t.readSlides} · v{number(v.number)}
                        </button>
                      )}
                    {doc.editable && !browsing && (
                      <button
                        className="link"
                        aria-label={
                          (v.has_note ? t.versionNote : t.noteAdd) +
                          " · v" +
                          number(v.number)
                        }
                        onClick={() => annotate(v.number)}
                      >
                        {v.has_note ? t.versionNote : t.noteAdd}
                      </button>
                    )}
                    {doc.editable && !browsing && (
                      <button
                        className="link"
                        aria-label={t.diagnostic + " · v" + number(v.number)}
                        onClick={() => diagnose(v.number)}
                      >
                        {t.diagnostic}
                      </button>
                    )}
                    {doc.editable &&
                      v.state === "ready" &&
                      doc.published &&
                      (browsing
                        ? v.number !== comparison.version && (
                            <button
                              type="button"
                              className="link"
                              onClick={() =>
                                compare({
                                  version: comparison.version,
                                  against: v.number,
                                })
                              }
                            >
                              {t.chooseVersion} v{number(v.number)}
                            </button>
                          )
                        : v.number !== doc.published && (
                            <button
                              type="button"
                              className="link"
                              onClick={() =>
                                compare({
                                  version: v.number,
                                  against: doc.published ?? undefined,
                                })
                              }
                            >
                              {t.compare} v{number(v.number)}
                            </button>
                          ))}
                  </div>
                </div>
              ))}
              <Pager
                page={page}
                move={move}
                more={versions.value.length > 10}
              />
            </div>
          ) : (
            <Loading state={versions} />
          )}
        </>
      )}
      {doc.editable && note != null && (
        <VersionNote
          org={org}
          doc={doc}
          version={note}
          close={() => {
            annotate(undefined);
            versions.reload();
          }}
          saved={(present) => {
            work.setNotice(present ? "noteSaved" : "noteRemoved");
            versions.setValue((items) =>
              items?.map((v) =>
                v.number === note ? { ...v, has_note: present } : v,
              ),
            );
            annotate(undefined);
          }}
        />
      )}
      {doc.editable && report != null && (
        <Diagnostic
          focus={focus}
          org={org}
          doc={doc.id}
          version={report}
          close={() => diagnose(undefined)}
          finish={finish}
        />
      )}
    </Modal>
  );
}

function Preview({
  doc,
  org,
  overview,
  all,
  focus,
}: Props & { overview: boolean; all: Close; focus: Focus }) {
  const [checking, show] = useState(false);
  const { t, number } = useText();
  const [page, move] = useState(0);
  const state = usePassages(
    org,
    doc.id,
    doc.published,
    page,
    selectionOf(focus),
  );
  if (focus.selected.length && !focus.selected.includes(doc.id))
    return <p role="alert">{t.probeInvalid}</p>;
  if (state.value?.some((passage) => passage.version !== doc.published))
    return <p role="status">{t.probeStale}</p>;
  return (
    <>
      {checking && doc.editable && doc.published != null && (
        <SearchChecks
          org={org}
          doc={doc}
          initial={focus}
          initialPage={page}
          close={() => show(false)}
        />
      )}
      {state.value && doc.published ? (
        <>
          <div className="row split">
            <span>
              {t.version} {number(doc.published)}
            </span>
            <FileLink
              org={org}
              id={doc.id}
              version={doc.published}
              restricted={doc.published_preview_only}
            />
          </div>
          <CoverageNotice
            parts={doc.published_logical_parts}
            pages={doc.published_excluded_pages}
          />
          {doc.article && (
            <ArticleLink org={org} id={doc.id} version={doc.published} />
          )}
          {doc.editable && (
            <button onClick={() => show(true)}>
              <SearchCheck />
              {t.testSearch}
            </button>
          )}
          {(overview ? state.value.slice(0, 3) : state.value).map((value) => (
            <Passage
              value={value}
              key={value.id}
              orgId={org.id}
              illustrated={overview}
            />
          ))}
          {overview ? (
            state.value.length > 3 && (
              <button className="link" onClick={all}>
                {t.catalogueAllText}
              </button>
            )
          ) : (
            <Pager page={page} move={move} more={state.value.length === 20} />
          )}
        </>
      ) : (
        <Loading state={state} />
      )}
    </>
  );
}

function Rename({
  doc,
  org,
  close,
  finish,
}: Props & { close: Close; finish: Close }) {
  const { t } = useText();
  const work = useWork();
  const [title, set] = useState(doc.title);
  return (
    <Modal title={t.rename} close={close} busy={work.busy}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void work.run(async () => {
            await read(
              api.PUT(resource, { params: path(org, doc), body: { title } }),
            );
            finish();
          });
        }}
      >
        <label>
          {t.title}
          <input
            required
            maxLength={96}
            value={title}
            onChange={(e) => set(e.target.value)}
          />
        </label>
        <Feedback work={work} />
        <Actions busy={work.busy} close={close}>
          {t.save}
        </Actions>
      </form>
    </Modal>
  );
}

export async function upload(file: File): Promise<Model["Upload"]> {
  const format = extension(file.name);
  if (!format) throw new Failure("unsupported_format");
  return { format, ...(await payload(file)) };
}
function UploadDialog({
  org,
  doc,
  scope,
  folder,
  dropped,
  editors,
  finish,
  close,
  bulk,
}: {
  bulk?: Close;
  org: Org;
  doc?: Doc;
  folder?: Directory;
  dropped?: File[];
  scope: string;
  editors: { key: string; label: string }[];
  finish: Close;
  close: Close;
}) {
  const { t, number } = useText();
  const [audience, choose] = useState(
    doc ||
      folder ||
      (scope.startsWith("t") && editors.some((e) => e.key === scope))
      ? scope
      : "-",
  );
  const writable = editors.some((e) => e.key === audience);
  const capability = useLoad(
    () =>
      read(
        api.GET("/api/v1/organizations/{org_id}/ingestion/capabilities", {
          params: { path: { org_id: org.id } },
        }),
      ),
    org.id,
  );
  useRefresh(capability.reload, 30000);
  const policy = capability.value;
  const [files, select] = useState<File[]>(dropped ?? []);
  const locked = !!(doc?.published_preview_only || doc?.latest.preview_only);
  const [restricted, restrict] = useState(false);
  const [outcomes, update] = useState<Record<number, string>>({});
  // Each selection has its own intent. Nothing survives closing this dialog.
  const receipts = useRef(new WeakMap<File, { target: string; key: string }>());
  const uncertain = Object.values(outcomes).includes("unavailable");
  const fixed = uncertain || Object.values(outcomes).includes("pending");
  const [busy, setBusy] = useState(false);
  const rejected = Object.values(outcomes).filter(
    (status) => status !== "pending" && status !== "queued",
  ).length;
  async function submit() {
    if (busy || !writable || !files.length || !policy) return;
    setBusy(true);
    let failed = false;
    for (const [index, file] of files.entries()) {
      if (outcomes[index] === "pending") continue;
      update((s) => ({ ...s, [index]: "queued" }));
      try {
        const issue = selectionError(file, policy);
        if (issue) throw new Failure(issue);
        const body = {
          ...(await upload(file)),
          preview_only: restricted || locked,
        };
        const target = JSON.stringify([
          org.id,
          doc?.id,
          folder?.id,
          audience,
          body.preview_only,
        ]);
        const prior = receipts.current.get(file);
        const key = prior?.target === target ? prior.key : crypto.randomUUID();
        receipts.current.set(file, { target, key });
        const header = { "Idempotency-Key": key };
        if (doc)
          await read(
            api.POST(
              "/api/v1/organizations/{org_id}/documents/{document_id}/versions",
              { params: { ...path(org, doc), header }, body },
            ),
          );
        else
          await read(
            api.POST(site, {
              params: { path: { org_id: org.id }, header },
              body: {
                ...body,
                ...scopeOf(audience),
                folder_id: folder?.id,
                title: file.name.replace(/\.[^.]+$/, "").slice(0, 96),
              },
            }),
          );
        update((s) => ({ ...s, [index]: "pending" }));
      } catch (e) {
        failed = true;
        update((s) => ({ ...s, [index]: reason(e) }));
      }
    }
    setBusy(false);
    if (!failed) finish();
  }
  return (
    <Modal
      title={doc ? t.replaceFile : t.importTitle}
      close={close}
      busy={busy}
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <div className="stack">
          <strong>{t.audience}</strong>
          <ScopeSelect
            items={editors}
            value={audience}
            change={choose}
            publishing
            disabled={!!doc || !!folder || busy || fixed}
          />
        </div>
        {folder && (
          <p>
            {t.folderLabel} · {folder.root ? t.rootFolder : folder.name}
          </p>
        )}
        {doc && (
          <p>
            {doc.title} · {t.publishedHint}
          </p>
        )}
        <label className="filePicker">
          <span>
            <Upload size={17} />
            {t.browse}
          </span>
          <input
            aria-label={t.files}
            type="file"
            required={!files.length}
            disabled={busy || uncertain}
            multiple={!doc}
            accept={
              policy
                ? policy.formats
                    .filter((item) => item.available)
                    .flatMap((item) => item.rule.extensions)
                    .map((ext) => "." + ext)
                    .join(",")
                : acceptFiles
            }
            onChange={(e) => {
              select(Array.from(e.target.files ?? []));
              update({});
            }}
          />
          {policy && (
            <small>
              {t.fileHint.replace(
                "{size}",
                number(Math.min(8, policy.limits.file_mib)),
              )}
            </small>
          )}
        </label>
        {bulk && !files.length && (
          <button type="button" disabled={busy} onClick={bulk}>
            <Inbox />
            {t.bulkImport}
          </button>
        )}
        {policy ? (
          <FormatList policy={policy} file={files[0]} />
        ) : (
          <Loading state={capability} />
        )}
        {!!files.length && (
          <div className="fileQueue">
            {files.map((file, i) => {
              const status =
                outcomes[i] ?? (policy && selectionError(file, policy));
              return (
                <div key={i}>
                  <FileText size={16} />
                  <span className="grow">{file.name}</span>
                  {status === "pending" ? (
                    <small className="pill green" role="status">
                      <CheckCircle2 size={14} /> {t.received}
                    </small>
                  ) : status === "queued" ? (
                    <small role="status">{t.queued}</small>
                  ) : status ? (
                    <small role="alert" className="error">
                      {status === "unavailable"
                        ? t.uploadUnconfirmed
                        : message(t, status)}
                    </small>
                  ) : null}
                </div>
              );
            })}
          </div>
        )}
        {!!files.length && (
          <OriginalPolicy
            restricted={restricted || locked}
            change={restrict}
            disabled={busy || locked || fixed}
          />
        )}
        <Actions
          busy={busy}
          close={close}
          disabled={
            !writable ||
            !files.length ||
            !policy ||
            files.every(
              (file, i) =>
                outcomes[i] === "pending" || selectionError(file, policy),
            )
          }
        >
          {rejected
            ? t.retryUploads + " (" + number(rejected) + ")"
            : doc
              ? t.replaceFile
              : t.import}
        </Actions>
      </form>
    </Modal>
  );
}
