import { versionDetails } from "./client";
import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ChevronRight,
  Files,
  FileArchive,
  FileDown,
  Pause,
  Plus,
  RefreshCw,
  Trash2,
  Upload,
  X,
  CheckCircle2,
  AlertCircle,
} from "lucide-react";
import {
  api,
  params,
  read,
  Failure,
  useLoad,
  useRequestKey,
  useWork,
  reason,
  type Model,
  type Org,
} from "./client";
import {
  Confirm,
  Feedback,
  Form,
  Header,
  Loading,
  Submit,
  useReturnFocus,
  type Close,
} from "./shared";
import { useText, message, type Messages } from "./i18n";
import { Pager, ScopeSelect, scopeKey, scopeOf, useRefresh } from "./knowledge";
import {
  folderTrail,
  useFolders,
  type Focus,
  type Option,
  type Directory,
} from "./folders";
import { Review } from "./review";
import {
  manifest,
  type SelectionPolicy,
  reconnect,
  type LocalSet,
} from "./import-files";
import { uploadFile, discardTransfer } from "./transfer";
import { PickFiles } from "./import-controls";
import { useSelection, Selection, AddFiles } from "./import-selection";
import {
  batchLabel,
  ImportReport,
  Progress,
  reportViews,
  stageNames,
} from "./import-report";
import { Processing } from "./diagnostics";
import { OriginalPolicy } from "./formats";
import { Activity } from "lucide-react";

import { ImportPreview, type Simulation } from "./import-preview";

type Info = Model["BatchInfo"];
type Item = Model["ImportItem"];
type Choice = Omit<Model["ImportDecision"], "position">;
type State = Info["status"];
const statuses = ["receiving", "processing", "attention", "completed"] as const;
const stateNames = {
  receiving: "batchReceiving",
  processing: "batchProcessing",
  attention: "batchAttention",
  completed: "batchCompleted",
} as const satisfies Record<State, keyof Messages>;
const collisionNames = {
  duplicate: "sameContent",
  title: "sameName",
  ambiguous: "severalTitles",
  batch: "sameBatch",
} as const satisfies Record<NonNullable<Item["collision"]>, keyof Messages>;
const endpoint = "/api/v1/organizations/{org_id}/imports";
const detail = "/api/v1/organizations/{org_id}/imports/{batch_id}";
const submit =
  "/api/v1/organizations/{org_id}/imports/{batch_id}/items/{position}";
type Target = {
  org: Org;
  editors: Option[];
  scope: string;
  folder?: Directory;
};
export type Initial = {
  focus?: Focus;
  selection?: LocalSet;
  start?: boolean;
  folder?: Directory;
};

function Destination({
  info,
  editors,
  folders,
}: {
  info: Info;
  editors: Option[];
  folders: Directory[];
}) {
  const { t } = useText();
  const scope = editors.find((e) => e.key === scopeKey(info));
  const trail = folderTrail(folders, info.folder_id ?? "");
  return (
    <small className="importTarget">
      {[
        scope?.path ?? scope?.label ?? t.not_found,
        ...trail.map((n) => n.name),
      ].join(" / ")}
    </small>
  );
}

export function ImportCenter({
  org,
  options,
  editors,
  scope,
  initial,
  close,
}: {
  org: Org;
  editors: Option[];
  scope: string;
  options: Option[];
  initial: Initial;
  close: Close;
}) {
  const { t, number, date } = useText();
  const [page, move] = useState(0);
  const [filter, choose] = useState<State>();
  const [creating, create] = useState(!!initial.start);
  const [selection, select] = useState(initial.selection);
  const [id, open] = useState("");
  const [busy, lock] = useState(false);
  const handle = useRef<HTMLButtonElement>(null);
  const [processing, track] = useState(false);
  const monitor = useRef<HTMLButtonElement>(null);
  useReturnFocus(processing, () => monitor.current);
  const scopes = useFolders(org);
  const history = useLoad(
    () =>
      read(
        api.GET(endpoint, {
          params: {
            ...params(org.id),
            query: { offset: page * 20, limit: 20, status: filter },
          },
        }),
      ),
    JSON.stringify([org.id, page, filter]),
  );
  useRefresh(() => {
    if (!creating && !id && !processing) history.reload();
  }, 5000);
  useEffect(() => {
    handle.current?.focus();
  }, [id, creating]);
  const back = () => {
    if (!creating && !id) {
      close();
      return;
    }
    create(false);
    select(undefined);
    open("");
    history.reload();
  };
  const rows = history.value;
  if (processing)
    return (
      <Processing
        org={org}
        options={options}
        initial={
          initial.focus ?? {
            scope,
            folder: initial.folder?.id ?? "",
            recursive: false,
            selected: [],
          }
        }
        close={() => {
          track(false);
          history.reload();
        }}
      />
    );
  return (
    <section className="importCenter">
      <button className="batchBack" disabled={busy} ref={handle} onClick={back}>
        <ArrowLeft />
        {creating || id ? t.importCenter : t.documents}
      </button>
      <Header
        title={creating ? t.batchNew : id ? t.batchDetail : t.importCenter}
      >
        {!creating && !id && (
          <div className="row monitorActions">
            <button ref={monitor} onClick={() => track(true)}>
              <Activity />
              {t.monitor}
            </button>
            <button className="primary" onClick={() => create(true)}>
              <Plus />
              {t.batchNew}
            </button>
          </div>
        )}
      </Header>
      {id ? (
        <BatchPage
          key={id}
          id={id}
          policy={rows}
          org={org}
          editors={editors}
          folders={scopes.value ?? []}
          selection={selection}
          lock={lock}
          close={back}
        />
      ) : !rows ? (
        <Loading state={history} />
      ) : creating ? (
        <CreateBatch
          org={org}
          editors={editors}
          scope={scope}
          folder={initial.folder}
          initial={selection}
          policy={rows}
          lock={lock}
          done={(batch, files) => {
            select(files);
            create(false);
            open(batch);
            move(0);
            choose(undefined);
          }}
        />
      ) : (
        <>
          <div className="row split importFilter">
            <p>{t.batchHistory}</p>
            <select
              aria-label={t.batchFilter}
              value={filter ?? ""}
              onChange={(e) => {
                choose(statuses.find((s) => s === e.target.value));
                move(0);
              }}
            >
              <option value="">{t.allStages}</option>
              {statuses.map((status) => (
                <option key={status} value={status}>
                  {t[stateNames[status]]}
                </option>
              ))}
            </select>
          </div>
          {!rows.items.length ? (
            <div className="box empty">
              <p>{filter ? t.batchNoResults : t.batchEmpty}</p>
            </div>
          ) : (
            <div className="box batchRows">
              {rows.items.map((item) => {
                const Icon =
                  item.archive_format || item.source === "zip"
                    ? FileArchive
                    : item.source === "direct"
                      ? Upload
                      : Files;
                return (
                  <button
                    key={item.id}
                    className="batchLine"
                    onClick={() => open(item.id)}
                  >
                    <Icon />
                    <span className="batchName">
                      <strong>
                        {item.first_path}
                        {item.total > 1 ? " +" + number(item.total - 1) : ""}
                      </strong>
                      <Destination
                        info={item}
                        editors={editors}
                        folders={scopes.value ?? []}
                      />
                    </span>
                    <span className="batchCounts">
                      <strong>
                        {number(item.ready)} / {number(item.total)}{" "}
                        {t.batchPublished}
                      </strong>
                      <small>
                        {item.failed + item.review > 0
                          ? number(item.failed + item.review) +
                            " " +
                            t.batchIssues
                          : date(item.created)}
                      </small>
                    </span>
                    <span className={"batchBadge " + item.status}>
                      {batchLabel(item, t)}
                    </span>
                    <ChevronRight />
                  </button>
                );
              })}
            </div>
          )}
          <Pager page={page} move={move} more={rows.total > (page + 1) * 20} />
        </>
      )}
    </section>
  );
}

function CreateBatch({
  org,
  scope,
  folder,
  editors,
  initial,
  policy,
  lock,
  done,
}: Target & {
  initial?: LocalSet;
  policy: SelectionPolicy;
  lock: (busy: boolean) => void;
  done: (id: string, files?: LocalSet) => void;
}) {
  const { t } = useText();
  const [audience, choose] = useState(
    folder
      ? scopeKey(folder)
      : scope.startsWith("t") && editors.some((e) => e.key === scope)
        ? scope
        : "-",
  );
  const [restricted, restrict] = useState(false);
  const [parent, select] = useState(folder?.root ? "" : (folder?.id ?? ""));
  const input = useSelection(policy, initial);
  const chosen = input.review.accepted;
  const work = useWork();
  const folders = useFolders(org);
  const list = folders.value?.filter(
    (f) => f.editable && scopeKey(f) === audience,
  );
  function reset() {
    input.reset();
    work.clear();
  }
  const usable =
    editors.some((e) => e.key === audience) &&
    (!parent || list?.some((f) => f.id === parent));
  async function prepare() {
    if (!chosen.files.length || !usable) return;
    lock(true);
    try {
      const body = {
        request_id: input.id,
        preview_only: restricted,
        ...scopeOf(audience),
        folder_id: parent || undefined,
      };
      const selected = {
        ...params(org.id),
        header: { "Idempotency-Key": input.id },
      };
      const files = await manifest(chosen.files, policy.limits);
      const first = files[0];
      const batch =
        chosen.archive && first
          ? await read(
              api.POST("/api/v1/organizations/{org_id}/imports/archives", {
                params: selected,
                body: { ...body, archive: first },
              }),
            )
          : await read(
              api.POST(endpoint, {
                params: selected,
                body: {
                  ...body,
                  files,
                },
              }),
            );
      done(batch.id, chosen);
    } finally {
      lock(false);
    }
  }
  return (
    <div className="box padded createBatch">
      <Form submit={() => void work.run(prepare)}>
        <div className="two">
          <div className="stack">
            <strong>{t.audience}</strong>
            <ScopeSelect
              items={editors}
              value={audience}
              disabled={work.busy}
              change={(key) => {
                choose(key);
                select("");
                reset();
              }}
              publishing
            />
          </div>
          <label>
            {t.folderLabel}
            <select
              value={parent}
              disabled={work.busy || !list}
              onChange={(e) => {
                select(e.target.value);
                reset();
              }}
            >
              <option value="">{t.rootFolder}</option>
              {parent && !list?.some((f) => f.id === parent) && (
                <option value={parent} disabled>
                  {t.not_found}
                </option>
              )}
              {list?.map((f) => (
                <option key={f.id} value={f.id}>
                  {folderTrail(list, f.id)
                    .map((n) => n.name)
                    .join(" / ")}
                </option>
              ))}
            </select>
          </label>
        </div>
        {folders.error && <Loading state={folders} />}
        <Selection input={input} work={work} />
        {!!chosen.files.length && (
          <OriginalPolicy
            batch
            restricted={restricted}
            disabled={work.busy}
            change={(next) => {
              restrict(next);
              reset();
            }}
          />
        )}
        <p>{t.batchNotice}</p>
        <div className="row split batchActions">
          <Feedback work={work} />
          <div className="end">
            <Submit disabled={!chosen.files.length || !usable} busy={work.busy}>
              {t.prepareBatch}
            </Submit>
          </div>
        </div>
      </Form>
    </div>
  );
}
const filters = [
  "allStages",
  "batchReceiving",
  "batchAttention",
  "batchPublished",
  "batchSkipped",
] as const;
function waiting(item: Item) {
  return item.state === "waiting" || item.state === "staged";
}
function problem(item: Item) {
  return ["rejected", "failed", "review"].includes(item.state);
}
function decision(item: Item, action: string): Choice {
  if (action === "replace" && item.replaceable)
    return {
      action,
      expected_document: item.existing_document,
      expected_latest: item.existing_version,
    };
  if (action === "copy" || action === "skip") return { action };
  return defaultChoice(item);
}

function defaultChoice(item: Item): Choice {
  return { action: item.collision ? "skip" : "publish" };
}

// A confirmed write is newer than the last fetched summary. Keep status,
// counters and filtered rows consistent until the next authoritative read.
function received(
  batch: Model["BatchDetails"],
  receipt: Item,
): Model["BatchDetails"] {
  const items = batch.items.map((item) =>
    item.position === receipt.position ? receipt : item,
  );
  const remaining = items.filter(waiting).length;
  const processing = items.filter(
    (i) => i.state === "pending" || i.state === "indexing",
  ).length;
  const failed = items.filter(
    (i) => i.state === "failed" || i.state === "rejected",
  ).length;
  const review = items.filter((i) => i.state === "review").length;
  const ready = items.filter((i) => i.state === "ready").length;
  const skipped = items.filter(
    (i) => i.state === "skipped" || i.state === "superseded",
  ).length;
  const status = remaining
    ? "receiving"
    : processing
      ? "processing"
      : failed + review
        ? "attention"
        : "completed";
  return {
    ...batch,
    items,
    remaining,
    processing,
    failed,
    review,
    ready,
    skipped,
    status,
  };
}

function BatchPage({
  policy,
  org,
  id,
  editors,
  folders,
  selection,
  lock,
  close,
}: {
  org: Org;
  id: string;
  editors: Option[];
  folders: Directory[];
  selection?: LocalSet;
  policy?: SelectionPolicy;
  lock: (value: boolean) => void;
  close: Close;
}) {
  const { t, number, fileSize, transferred } = useText();
  const [files, attach] = useState(
    () => new Map(selection?.files.map((i) => [i.path, i.file])),
  );
  const [actions, set] = useState(new Map<number, Choice>());
  const [filter, choose] = useState<(typeof filters)[number]>("allStages");
  const recover = useRequestKey();
  const [confirm, ask] = useState<"cancel" | "stop" | "forget">();
  const [simulation, showPlan] = useState<Simulation>();
  const previewButton = useRef<HTMLButtonElement>(null);
  useReturnFocus(!!simulation, () => previewButton.current);
  const [discard, remove] = useState<Item>();
  const [added, addMore] = useState(false);
  const [withdraw, askRemove] = useState<Item>();
  const [current, processing] = useState<number>();
  const [review, edit] = useState<Model["Document"]>();
  const [showReport, toggleReport] = useState(false);
  const [errors, report] = useState(new Map<number, string>());
  const [page, move] = useState(0);
  const pause = useRef(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      pause.current = true;
    };
  }, []);
  const work = useWork();
  const path = { org_id: org.id, batch_id: id };
  const batch = useLoad(
    () => read(api.GET(detail, { params: { path } })),
    org.id + id,
  );
  const data = batch.value;
  useEffect(() => {
    if (
      simulation &&
      (batch.error ||
        simulation.decisions.some((d) => {
          const item = data?.items.find((i) => i.position === d.position);
          return (
            !item ||
            !waiting(item) ||
            (d.action === "replace" &&
              (item.existing_document !== d.expected_document ||
                item.existing_version !== d.expected_latest))
          );
        }))
    )
      showPlan(undefined);
  }, [batch.error, data, simulation]);
  useRefresh(
    () => {
      if (!work.busy && !confirm && !discard && !review) batch.reload();
    },
    data?.processing ? 1550 : 7500,
  );
  const items = data?.items ?? [];
  const container = Boolean(data?.archive_format && !data.expanded);
  const missing = items.filter(
    (i) => i.state === "waiting" && !files.has(i.path),
  ).length;
  const choice = (item: Item): Choice => {
    const action = actions.get(item.position);
    if (!action) return defaultChoice(item);
    if (
      action.action === "replace" &&
      (!item.replaceable ||
        item.existing_document !== action.expected_document ||
        item.existing_version !== action.expected_latest)
    )
      return defaultChoice(item);
    if (!item.collision && action.action === "copy")
      return { action: "publish" };
    return action;
  };
  const targets = items.filter(
    (i) =>
      waiting(i) &&
      (i.state === "staged" ||
        files.has(i.path) ||
        actions.get(i.position)?.action === "skip"),
  );
  const deposits = targets.filter(
    (i) => i.state === "waiting" && choice(i).action !== "skip",
  );
  const conflicts = items.filter((i) => waiting(i) && i.collision);
  const assigned = new Map(
    conflicts.flatMap((item) => {
      const action = choice(item);
      return action.action === "replace" && action.expected_document
        ? [[action.expected_document, item] as const]
        : [];
    }),
  );
  function reservedBy(item: Item) {
    const row = item.existing_document && assigned.get(item.existing_document);
    return row && row.position !== item.position ? row : undefined;
  }
  // Prefer changed content at the original path to an additional copy of
  // the old bytes. One confirmation can only append once per target.
  const available = new Map<string, Item>();
  for (const row of conflicts) {
    if (!row.replaceable || !row.existing_document || reservedBy(row)) continue;
    if (!available.has(row.existing_document) || row.collision === "title")
      available.set(row.existing_document, row);
  }
  const versions = [...available.values()];
  function apply(action: "replace" | "copy" | "skip") {
    const rows = action === "replace" ? versions : conflicts;
    set((prior) => {
      const next = new Map(prior);
      for (const row of rows) next.set(row.position, decision(row, action));
      return next;
    });
    work.clear();
  }
  const matched = items.filter(
    (i) =>
      filter === "allStages" ||
      (filter === "batchReceiving" && waiting(i)) ||
      (filter === "batchAttention" && (problem(i) || errors.has(i.position))) ||
      (filter === "batchSkipped" &&
        ["skipped", "superseded"].includes(i.state)) ||
      (filter === "batchPublished" && i.state === "ready"),
  );
  const activePage = Math.min(
    page,
    Math.max(0, Math.ceil(matched.length / 20) - 1),
  );
  const area = useRef<HTMLDivElement>(null);
  async function deposit() {
    pause.current = false;
    lock(true);
    const issues = new Map<number, string>();
    report(issues);
    let completed = 0;
    try {
      for (const item of deposits) {
        if (pause.current || !mounted.current) break;
        const position = item.position;
        processing(position);
        try {
          const file = files.get(item.path);
          if (!file) throw new Failure("resume_mismatch");
          await uploadFile(
            path,
            item,
            file,
            recover,
            () => pause.current || !mounted.current,
            (receipt) => {
              if (mounted.current)
                batch.setValue((prior) => prior && received(prior, receipt));
            },
          );
          completed++;
        } catch (e) {
          const code = reason(e);
          if (code === "checksum_mismatch")
            attach((prior) => {
              const next = new Map(prior);
              next.delete(item.path);
              return next;
            });
          issues.set(position, code);
          report(new Map(issues));
          if (
            ![
              "checksum_mismatch",
              "import_changed",
              "invalid_file",
              "file_limit",
            ].includes(code)
          )
            throw e;
        }
      }
      if (pause.current) work.setNotice("batchPaused");
      else if (issues.size) throw new Failure("batchPartial");
      else if (container && mounted.current) {
        processing(undefined);
        const result = await recover("expand", path, (header) =>
          read(
            api.PUT(
              "/api/v1/organizations/{org_id}/imports/{batch_id}/expand",
              {
                params: { path, header },
              },
            ),
          ),
        );
        if (!mounted.current) return;
        attach(new Map());
        set(new Map());
        batch.setValue(result);
        if (!result.expanded)
          throw new Failure(result.items[0]?.error ?? "invalid_file");
        work.setNotice("archiveReady");
      } else if (completed) work.setNotice("depositReady");
    } finally {
      processing(undefined);
      lock(false);
      if (mounted.current) batch.reload();
    }
  }
  async function simulate() {
    const decisions = targets.map((item) => ({
      position: item.position,
      ...choice(item),
    }));
    try {
      const plan = await read(
        api.POST("/api/v1/organizations/{org_id}/imports/{batch_id}/preview", {
          params: { path },
          body: { decisions },
        }),
      );
      showPlan({ plan, decisions, request: crypto.randomUUID() });
    } catch (e) {
      batch.reload();
      throw e;
    }
  }
  async function reviewFile(item: Item) {
    if (!item.document_id) return;
    const doc = await read(
      api.GET("/api/v1/organizations/{org_id}/documents/{document_id}", {
        params: { path: { org_id: org.id, document_id: item.document_id } },
      }),
    );
    batch.reload();
    if (
      versionDetails(doc.latest).state !== "review" ||
      doc.latest.number !== item.version
    )
      throw new Failure("review_conflict");
    edit(doc);
  }
  if (!data) return <Loading state={batch} />;
  const finished = data.total - data.remaining;
  const transferItems =
    data.source === "files"
      ? items.filter(
          (i) => !["rejected", "skipped", "superseded"].includes(i.state),
        )
      : [];
  const receivedBytes = transferItems.reduce(
    (sum, i) => sum + i.received_bytes,
    0,
  );
  const bytes = transferItems.reduce((sum, i) => sum + i.size, 0);
  const onDisk = transferItems.filter((i) => i.state !== "waiting").length;
  const transferring = bytes > 0 && data.remaining > 0;
  return (
    <>
      <div className="box padded batchSummary">
        <div className="row split">
          <div>
            <h2>
              {number(data.total)}{" "}
              {data.total === 1 ? t.batchFile : t.batchFiles}
            </h2>
            <Destination info={data} folders={folders} editors={editors} />
            {data.preview_only && <small>{t.batchPreviewOnly}</small>}
          </div>
          <div className="row batchResult">
            <span className={"batchBadge " + data.status}>
              {batchLabel(data, t)}
            </span>
            {data.appendable && policy && (
              <button disabled={work.busy} onClick={() => addMore(true)}>
                <Plus />
                {t.addSelection}
              </button>
            )}
            {items.some((item) => item.cancellable) && (
              <button disabled={work.busy} onClick={() => ask("stop")}>
                <Pause />
                {t.stopProcessing}
              </button>
            )}
            <button disabled={work.busy} onClick={() => toggleReport(true)}>
              <FileDown />
              {t.reportOpen}
            </button>
          </div>
        </div>
        <progress
          aria-label={transferring ? t.depositBytes : t.batchProgress}
          max={transferring ? bytes : data.total}
          value={transferring ? receivedBytes : finished}
        />
        {transferring && (
          <div className="transferNote">
            <div className="row split">
              <strong>
                {t.depositBytes} · {transferred(receivedBytes, bytes)}
              </strong>
              <span>
                {t.depositVerified} · {number(onDisk)} /{" "}
                {number(transferItems.length)}
              </span>
            </div>
            <p>{t.depositNotice}</p>
          </div>
        )}
        <div className="batchStats">
          <span>
            {t.batchRemaining} <b>{number(data.remaining)}</b>
          </span>
          <span>
            {t.indexing} <b>{number(data.processing)}</b>
          </span>
          <span>
            {t.ready} <b>{number(data.ready)}</b>
          </span>
          <span>
            {t.review} <b>{number(data.review)}</b>
          </span>
          <span>
            {t.failed} <b>{number(data.failed)}</b>
          </span>
          <span>
            {t.batchSkipped} <b>{number(data.skipped)}</b>
          </span>
        </div>
        {missing > 0 && (
          <div className="resumeArea">
            <p>
              {t.resumeHint} ({number(missing)})
            </p>
            <PickFiles
              disabled={work.busy}
              resume
              onPick={({ files: local }) =>
                void work.run(async () => {
                  if (local.length > 500) throw new Failure("import_limit");
                  const additions = await reconnect(items, local);
                  attach((prior) => new Map([...prior, ...additions]));
                  work.setNotice("resumeReady");
                })
              }
            />
          </div>
        )}
      </div>
      <div className="batchToolbar" ref={area}>
        <select
          aria-label={t.batchFilter}
          value={filter}
          disabled={work.busy}
          onChange={(event) => {
            choose(
              filters.find((f) => f === event.target.value) ?? "allStages",
            );
            move(0);
          }}
        >
          {filters.map((f) => (
            <option key={f} value={f}>
              {t[f]}
            </option>
          ))}
        </select>
        <div className="batchActions row">
          {current !== undefined ? (
            <button
              onClick={() => {
                pause.current = true;
              }}
            >
              <Pause />
              {t.pauseBatch}
            </button>
          ) : (
            <>
              <button
                className="icon"
                aria-label={t.batchRefresh}
                title={t.batchRefresh}
                disabled={work.busy}
                onClick={batch.reload}
              >
                <RefreshCw />
              </button>
              {data.remaining > 0 ? (
                <>
                  <button
                    aria-label={t.cancelBatch}
                    title={t.cancelBatch}
                    className="icon textDanger"
                    disabled={work.busy}
                    onClick={() => ask("cancel")}
                  >
                    <X />
                  </button>
                  {!!targets.length && (
                    <button
                      disabled={work.busy}
                      className="primary"
                      ref={previewButton}
                      onClick={() =>
                        void work.run(
                          deposits.length || container ? deposit : simulate,
                        )
                      }
                    >
                      {container ? (
                        <>
                          <FileArchive />
                          {work.busy
                            ? t.openingArchive
                            : deposits.length
                              ? t.transferArchive
                              : t.openArchive}
                        </>
                      ) : (
                        <>
                          {deposits.length ? <Upload /> : <Files />}
                          {deposits.length ? t.depositBatch : t.previewBatch} (
                          {number(deposits.length || targets.length)})
                        </>
                      )}
                    </button>
                  )}
                </>
              ) : (
                <button
                  className="icon textDanger"
                  aria-label={t.forgetBatch}
                  title={t.forgetBatch}
                  disabled={work.busy}
                  onClick={() => ask("forget")}
                >
                  <Trash2 />
                </button>
              )}
            </>
          )}
        </div>
      </div>
      {conflicts.length > 0 && (
        <div className="batchAdvice">
          <div className="row">
            <strong>
              {t.batchConflicts} · {number(conflicts.length)}
            </strong>
            <button disabled={work.busy} onClick={() => apply("skip")}>
              {t.bulkSkip}
            </button>
            <button disabled={work.busy} onClick={() => apply("copy")}>
              {t.bulkCopy}
            </button>
            {versions.length > 0 && (
              <button disabled={work.busy} onClick={() => apply("replace")}>
                {t.bulkVersions} ({number(versions.length)})
              </button>
            )}
          </div>
          <small>{t.batchConflictHint}</small>
        </div>
      )}
      <Feedback work={work} />
      <div className="box batchRows">
        {!matched.length && <p className="empty">{t.batchNoResults}</p>}
        {matched.slice(activePage * 20, activePage * 20 + 20).map((item) => {
          const { position, state } = item;
          const error = errors.get(position);
          const detailText = item.error ?? error;
          const value = choice(item);
          const reserved = reservedBy(item);
          return (
            <div key={position} className="importEntry">
              <div className="batchName">
                <strong id={"entry-" + position}>{item.path}</strong>
                {item.collision ? (
                  <small className="collision">
                    {item.identical
                      ? t.sameContent
                      : t[collisionNames[item.collision]]}
                    {item.collision === "title" &&
                      item.replaceable &&
                      " · " + t.suggestVersion}
                    {item.existing_title
                      ? " · " +
                        item.existing_title +
                        " · v" +
                        number(item.existing_version ?? 0)
                      : item.related_path
                        ? " · " + item.related_path
                        : ""}
                  </small>
                ) : (
                  <small>
                    {state === "waiting" && item.received_bytes > 0
                      ? transferred(item.received_bytes, item.size)
                      : fileSize(item.size)}
                    {item.version ? " · v" + number(item.version) : ""}
                  </small>
                )}
                {item.progress && <Progress data={item.progress} />}
                {item.excluded && <small>{t.excludedEntry}</small>}
                {reserved && (
                  <small>
                    {t.versionReserved} · {reserved.path}
                  </small>
                )}
                {detailText && (
                  <small className="batchIssue">{message(t, detailText)}</small>
                )}
              </div>
              <span className={"entryStatus " + state}>
                {state === "ready" ? (
                  <CheckCircle2 size={15} />
                ) : problem(item) ? (
                  <AlertCircle size={15} />
                ) : null}
                {current === position
                  ? deposits.length
                    ? t.depositActive
                    : t.queued
                  : state === "waiting" && files.has(item.path)
                    ? t.batchAttached
                    : item.error === "import_cancelled"
                      ? t.batchStopped
                      : t[stageNames[state]]}
              </span>
              {waiting(item) ||
              (state === "rejected" &&
                data.source === "files" &&
                !data.archive_format &&
                data.total > 1 &&
                data.remaining > 0) ? (
                <div className="entryActions">
                  {waiting(item) && !container && (
                    <select
                      aria-label={t.batchAction + " · " + item.path}
                      value={value.action}
                      disabled={work.busy}
                      onChange={(event) => {
                        const next = decision(item, event.target.value);
                        set((prior) => new Map(prior).set(position, next));
                        work.clear();
                      }}
                    >
                      {item.collision ? (
                        <option value="copy">{t.batchCopy}</option>
                      ) : (
                        <option value="publish">{t.import}</option>
                      )}
                      {item.replaceable && (
                        <option value="replace" disabled={!!reserved}>
                          {t.batchReplace}
                        </option>
                      )}
                      <option value="skip">{t.skipBatch}</option>
                    </select>
                  )}
                  {data.source === "files" &&
                    !data.archive_format &&
                    data.total > 1 && (
                      <button
                        className="icon"
                        disabled={work.busy}
                        onClick={() => askRemove(item)}
                        aria-label={t.removeEntry + " · " + item.path}
                        title={t.removeEntry}
                      >
                        <X size={15} />
                      </button>
                    )}
                  {item.upload_id && !data.expanded && (
                    <button
                      className="icon"
                      title={t.depositDiscard}
                      aria-label={t.depositDiscard + " · " + item.path}
                      disabled={work.busy}
                      onClick={() => remove(item)}
                    >
                      <Trash2 />
                    </button>
                  )}
                </div>
              ) : item.retryable ? (
                <button
                  aria-describedby={"entry-" + position}
                  disabled={work.busy}
                  onClick={() =>
                    void work.run(async () => {
                      const target = { ...path, position };
                      const receipt = await recover(
                        "retry-" + position,
                        target,
                        (header) =>
                          read(
                            api.PUT(submit, {
                              params: { path: target, header },
                              body: { action: "retry" },
                            }),
                          ),
                      );
                      batch.setValue(
                        (prior) => prior && received(prior, receipt),
                      );
                      batch.reload();
                      work.setNotice("batchRetried");
                    })
                  }
                >
                  <RefreshCw />
                  {t.retry}
                </button>
              ) : state === "review" ? (
                <button
                  aria-describedby={"entry-" + position}
                  disabled={work.busy}
                  onClick={() => void work.run(() => reviewFile(item))}
                >
                  {t.reviewOpen}
                </button>
              ) : null}
            </div>
          );
        })}
      </div>
      <Pager
        page={activePage}
        move={(n) => {
          move(n);
          area.current?.scrollIntoView({ block: "start" });
        }}
        more={matched.length > (activePage + 1) * 20}
      />
      {simulation && (
        <ImportPreview
          path={path}
          simulation={simulation}
          close={() => {
            showPlan(undefined);
            batch.reload();
          }}
          complete={(receipt) => {
            batch.setValue(receipt);
            showPlan(undefined);
            work.setNotice("batchSent");
            batch.reload();
          }}
        />
      )}
      {confirm && (
        <Confirm
          title={
            confirm === "stop"
              ? t.stopProcessing
              : confirm === "cancel"
                ? t.cancelBatch
                : t.forgetBatch
          }
          label={
            confirm === "stop"
              ? t.stopProcessingAction
              : confirm === "cancel"
                ? t.confirmBatchCancel
                : t.forgetBatch
          }
          close={() => ask(undefined)}
          description={
            confirm === "stop"
              ? t.stopProcessingHint
              : confirm === "cancel"
                ? t.cancelBatchHint
                : t.forgetBatchHint
          }
          submit={async () => {
            if (confirm !== "forget") {
              const query = { include_processing: confirm === "stop" };
              batch.setValue(
                await recover("cancel", { path, query }, (header) =>
                  read(
                    api.POST(
                      "/api/v1/organizations/{org_id}/imports/{batch_id}/cancel",
                      { params: { path, query, header } },
                    ),
                  ),
                ),
              );
              work.clear();
              choose("allStages");
              move(0);
              ask(undefined);
            } else {
              await read(api.DELETE(detail, { params: { path } }));
              close();
            }
          }}
        />
      )}
      {added && policy && (
        <AddFiles
          path={path}
          batch={data}
          policy={policy}
          close={() => addMore(false)}
          complete={(updated, local) => {
            const entries = local.files.map((i) => [i.path, i.file] as const);
            attach((prior) => new Map([...prior, ...entries]));
            batch.setValue(updated);
            addMore(false);
            choose("allStages");
            move(Math.floor((updated.total - 1) / 20));
            work.clear();
            batch.reload();
          }}
        />
      )}
      {withdraw && (
        <Confirm
          title={t.removeEntry}
          label={t.removeEntry}
          description={withdraw.path + " · " + t.removeEntryHint}
          close={() => askRemove(undefined)}
          submit={async () => {
            const updated = await read(
              api.DELETE(
                "/api/v1/organizations/{org_id}/imports/{batch_id}/items/{position}",
                { params: { path: { ...path, position: withdraw.position } } },
              ),
            );
            batch.setValue(updated);
            attach((prior) => {
              const next = new Map(prior);
              next.delete(withdraw.path);
              return next;
            });
            askRemove(undefined);
            work.clear();
            batch.reload();
          }}
        />
      )}
      {discard && (
        <Confirm
          title={t.depositDiscard}
          label={t.depositDiscard}
          description={discard.path + " · " + t.depositReset}
          close={() => remove(undefined)}
          submit={async () => {
            if (!discard.upload_id) return;
            await discardTransfer(org.id, discard.upload_id);
            work.clear();
            remove(undefined);
            batch.reload();
          }}
        />
      )}
      {showReport && (
        <ImportReport
          path={path}
          initial={reportViews[filter]}
          close={() => {
            toggleReport(false);
            batch.reload();
          }}
        />
      )}
      {review && (
        <Review
          queued={() => {
            edit(undefined);
            batch.reload();
            work.setNotice("readWait");
          }}
          org={org}
          doc={review}
          close={() => edit(undefined)}
          finish={() => {
            edit(undefined);
            batch.reload();
          }}
        />
      )}
    </>
  );
}
