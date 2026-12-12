import { useEffect, useState } from "react";
import {
  CheckCircle2,
  Ellipsis,
  FileText,
  FolderOpen,
  Hourglass,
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
import { Comparison } from "./versions";

type Doc = Model["Document"];
type Stage = Model["Version"]["state"];
type Mode = "preview" | "more" | "rename" | "delete" | "replaceFile" | "import";
const site = "/api/v1/organizations/{org_id}/documents";
const resource = "/api/v1/organizations/{org_id}/documents/{document_id}";
const stages: Stage[] = ["pending", "indexing", "ready", "failed"];
type Props = { org: Org; doc: Doc };
function path(org: Org, doc: Doc) {
  return { path: { org_id: org.id, document_id: doc.id } };
}

export function Documents({ org }: { org: Org }) {
  const { t, date, number } = useText();
  const { access, options, editors } = useScopes(org);
  const [filter, search] = useState("");
  const [title, apply] = useState("");
  const [scope, choose] = useState("");
  const [status, setStatus] = useState<Stage>();
  const [page, move] = useState(0);
  const [dialog, open] = useState<{ mode: Mode; id?: string }>();
  const work = useWork();
  useEffect(() => {
    const timer = setTimeout(() => {
      apply(filter.trim());
      move(0);
    }, 225);
    return () => clearTimeout(timer);
  }, [filter]);
  const query = {
    ...scopeOf(scope),
    title,
    state: status,
    offset: page * 20,
    limit: 20,
  };
  const listing = useLoad(
    () => read(api.GET(site, { params: { path: { org_id: org.id }, query } })),
    JSON.stringify(query),
  );
  const rows = listing.value?.items;
  const active = rows?.some(
    (d) => d.latest.state === "pending" || d.latest.state === "indexing",
  );
  useRefresh(listing.reload, active ? 1200 : 6000);
  const doc = rows?.find((d) => d.id === dialog?.id);
  const close = () => open(undefined);
  const finish = () => {
    close();
    listing.reload();
  };
  if (!access.value) return <Loading state={access} />;
  return (
    <>
      <Header title={t.documents}>
        {editors.length > 0 && (
          <button className="primary" onClick={() => open({ mode: "import" })}>
            <Upload />
            {t.import}
          </button>
        )}
      </Header>
      <div className="docFilters">
        <SearchBox value={filter} change={search} label={t.searchDocs} />
        <ScopeSelect
          items={options}
          value={scope}
          change={(k) => {
            choose(k);
            move(0);
          }}
        />
        <select
          value={status ?? ""}
          aria-label={t.status}
          onChange={(e) => {
            setStatus(stages.find((stage) => stage === e.target.value));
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
      </div>
      <Feedback work={work} />
      {!rows ? (
        <Loading state={listing} />
      ) : (
        <section className="box">
          {rows.length ? (
            <>
              <div className="docRow docHeading">
                <span>
                  {t.title} · {number(listing.value?.total ?? 0)}
                </span>
                <span>{t.audience}</span>
                <span>{t.status}</span>
                <span>{t.version}</span>
              </div>
              {rows.map((d) => {
                const key = scopeKey(d);
                const audience = options.find((o) => o.key === key);
                const Icon = d.team_id
                  ? Users
                  : d.branch_id
                    ? Network
                    : Building2;
                return (
                  <div key={d.id} className="docRow">
                    <div className="docName">
                      <FileText />
                      <div className="grow">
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
                        <small>
                          {d.latest.format.toUpperCase()} ·{" "}
                          {date(d.latest.created)}
                        </small>
                      </div>
                    </div>
                    <div className="audience" title={audience?.label}>
                      <Icon size={15} />
                      <span>{key ? audience?.title : t.common}</span>
                    </div>
                    <StageLabel version={d.latest} />
                    <div className="version">
                      v{number(d.latest.number)}
                      {d.published && d.published !== d.latest.number ? (
                        <small>
                          {t.activeVersion} · v{number(d.published)}
                        </small>
                      ) : null}
                    </div>
                    <button
                      className="icon"
                      aria-label={t.more + " · " + d.title}
                      onClick={() => open({ mode: "more", id: d.id })}
                    >
                      <Ellipsis />
                    </button>
                  </div>
                );
              })}
            </>
          ) : (
            <div className="empty">
              <FolderOpen />
              {title || status
                ? t.noMatch
                : scope.startsWith("t")
                  ? t.noTeamDocs
                  : t.noDocs}
            </div>
          )}
          <Pager
            page={page}
            move={move}
            more={(page + 1) * 20 < (listing.value?.total ?? 0)}
          />
        </section>
      )}
      {dialog?.mode === "import" && (
        <UploadDialog
          org={org}
          editors={editors}
          scope={scope}
          close={close}
          finish={() => {
            search("");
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
      {doc && dialog?.mode === "more" && (
        <Details
          org={org}
          doc={doc}
          close={close}
          finish={finish}
          change={(mode) => open({ mode, id: doc.id })}
        />
      )}
      {doc && dialog?.mode === "preview" && (
        <Preview org={org} doc={doc} close={close} />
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
  const stage = version.state;
  const Icon = {
    pending: Hourglass,
    indexing: LoaderCircle,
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

function Details({
  org,
  doc,
  close,
  change,
  finish,
}: Props & { close: Close; change: (mode: Mode) => void; finish: Close }) {
  const { t, date, number } = useText();
  const work = useWork();
  const [page, move] = useState(0);
  const [comparison, compare] = useState<{
    version: number;
    against?: number;
  }>();
  const versions = useLoad(
    () =>
      read(
        api.GET(
          "/api/v1/organizations/{org_id}/documents/{document_id}/versions",
          {
            params: {
              ...path(org, doc),
              query: { offset: page * 10, limit: 11 },
            },
          },
        ),
      ),
    [page, doc.latest.number, doc.latest.state].join("-"),
  );
  const browsing = doc.editable && comparison && !comparison.against;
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
      title={browsing ? t.chooseTarget : doc.title}
      close={browsing ? () => compare(undefined) : close}
      busy={work.busy}
    >
      {!browsing && (
        <>
          <div className="row">
            {doc.published && (
              <FileLink org={org} id={doc.id} version={doc.published} />
            )}
            {!doc.editable && <span className="pill">{t.readOnly}</span>}
          </div>
          {doc.latest.error && (
            <p className="error">{message(t, doc.latest.error)}</p>
          )}
          {doc.editable && (
            <div className="docActions">
              {doc.latest.state === "failed" &&
                doc.latest.error !== "integrity_failed" && (
                  <button
                    disabled={work.busy}
                    className="primary"
                    onClick={() =>
                      work.run(async () => {
                        await read(
                          api.POST(
                            "/api/v1/organizations/{org_id}/documents/{document_id}/retry",
                            { params: path(org, doc) },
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
              <button onClick={() => change("rename")}>
                <PenLine />
                {t.rename}
              </button>
              <button onClick={() => change("replaceFile")}>
                <Replace />
                {t.replaceFile}
              </button>
              <button className="textDanger" onClick={() => change("delete")}>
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
                  v{number(v.number)} · {v.format.toUpperCase()}
                </strong>
                {v.number === doc.published ? " · " + t.activeVersion : ""}
                <small>{date(v.created)}</small>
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
          <Pager page={page} move={move} more={versions.value.length > 10} />
        </div>
      ) : (
        <Loading state={versions} />
      )}
    </Modal>
  );
}

function Preview({ doc, org, close }: Props & { close: Close }) {
  const { t, number } = useText();
  const [page, move] = useState(0);
  const state = useLoad(
    () =>
      read(
        api.GET(
          "/api/v1/organizations/{org_id}/documents/{document_id}/passages",
          { params: { ...path(org, doc), query: { offset: page * 20 } } },
        ),
      ),
    String(page) + "-" + doc.published,
  );
  useRefresh(state.reload);
  return (
    <Modal title={doc.title} close={close} panel>
      {state.value && doc.published ? (
        <>
          <div className="row split">
            <span>
              {t.version} {number(doc.published)}
            </span>
            <FileLink org={org} id={doc.id} version={doc.published} />
          </div>
          {state.value.map((value) => (
            <Passage value={value} key={value.id} />
          ))}
          <Pager page={page} move={move} more={state.value.length === 20} />
        </>
      ) : (
        <Loading state={state} />
      )}
    </Modal>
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
  const format = file.name.split(".").pop()?.toLowerCase();
  if (
    format !== "pdf" &&
    format !== "docx" &&
    format !== "md" &&
    format !== "txt"
  )
    throw new Failure("invalid_file");
  if (!file.size || file.size > 8388608) throw new Failure("too_large_file");
  const bytes = await file.arrayBuffer();
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  const sha256 = Array.from(new Uint8Array(hash), (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
  const content = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] ?? "");
    reader.onerror = () => reject(new Failure("invalid_file"));
    reader.readAsDataURL(new Blob([bytes]));
  });
  return { format, content, sha256 };
}
function UploadDialog({
  org,
  doc,
  scope,
  editors,
  finish,
  close,
}: {
  org: Org;
  doc?: Doc;
  scope: string;
  editors: { key: string; label: string }[];
  finish: Close;
  close: Close;
}) {
  const { t, number } = useText();
  const [audience, choose] = useState(
    editors.some((e) => e.key === scope) ? scope : (editors[0]?.key ?? ""),
  );
  const [files, select] = useState<File[]>([]);
  const [outcomes, update] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState(false);
  const rejected = Object.values(outcomes).filter(
    (status) => status !== "pending" && status !== "queued",
  ).length;
  async function submit() {
    if (busy || !files.length) return;
    setBusy(true);
    let failed = false;
    for (const [index, file] of files.entries()) {
      if (outcomes[index] === "pending") continue;
      update((s) => ({ ...s, [index]: "queued" }));
      try {
        const body = await upload(file);
        if (doc)
          await read(
            api.POST(
              "/api/v1/organizations/{org_id}/documents/{document_id}/versions",
              { params: path(org, doc), body },
            ),
          );
        else
          await read(
            api.POST(site, {
              params: { path: { org_id: org.id } },
              body: {
                ...body,
                ...scopeOf(audience),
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
            disabled={
              !!doc || busy || Object.values(outcomes).includes("pending")
            }
          />
        </div>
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
            required
            disabled={busy}
            multiple={!doc}
            accept=".pdf,.md,.txt,.docx"
            onChange={(e) => {
              select(Array.from(e.target.files ?? []));
              update({});
            }}
          />
          <small>{t.fileHint}</small>
        </label>
        {!!files.length && (
          <div className="fileQueue">
            {files.map((file, i) => {
              const status = outcomes[i];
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
                      {message(t, status)}
                    </small>
                  ) : null}
                </div>
              );
            })}
          </div>
        )}
        <Actions busy={busy} close={close}>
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
