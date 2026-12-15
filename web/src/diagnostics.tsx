import { versionDetails } from "./client";
import { CoverageNotice } from "./coverage";
import { useState, useRef, useEffect } from "react";
import {
  ArrowLeft,
  ChartNoAxesColumn,
  ChevronRight,
  FileText,
  FilePenLine,
  SearchCheck,
  RotateCcw,
  ScanText,
} from "lucide-react";
import {
  api,
  read,
  params,
  Failure,
  useLoad,
  useWork,
  type Org,
  type Model,
} from "./client";
import {
  Header,
  Confirm,
  Modal,
  Loading,
  Feedback,
  SearchBox,
  type Close,
} from "./shared";
import {
  FolderChoice,
  Recursive,
  useFolders,
  type Focus,
  selectionOf,
  type Option,
} from "./folders";
import { SearchChecks } from "./probes";
import { Pager, ScopeSelect, scopeKey, useRefresh, useTerm } from "./knowledge";
import { useText, message, type Messages } from "./i18n";
import { Review } from "./review";
import { SelectPages } from "./recognition";
import { CorrectionHistory } from "./corrections";
import { pageFormats, wordParts } from "./formats";
import { PageReport } from "./page-report";
import { SourceBlocks } from "./source-blocks";
import { AttemptMetrics, ProcessingMetrics } from "./processing-metrics";
import "./diagnostics.css";

function CellReport({
  report,
  files,
}: {
  report: Model["CellIssues"];
  files?: Model["Diagnostic"]["cell_issue_files"];
}) {
  const { t, number } = useText();
  const total = report.missing + report.errors;
  return (
    <details className="cellIssues">
      <summary>
        <ChevronRight size={16} aria-hidden="true" />
        <span>{t.diagCellIssues}</span>
        <strong>{number(total)}</strong>
      </summary>
      <dl>
        {report.samples.map((issue) => (
          <div
            key={JSON.stringify([
              issue.attachment_id,
              issue.slide,
              issue.block,
              issue.sheet,
              issue.table,
              issue.address,
            ])}
          >
            <dt>
              {issue.attachment_id && (
                <small>
                  {files?.[issue.attachment_id] ?? issue.attachment_id}
                </small>
              )}
              {[
                issue.slide ? t.slide + " " + number(issue.slide) : issue.sheet,
                issue.block
                  ? t.slideBlock + " " + number(issue.block)
                  : undefined,
                issue.table,
                issue.address,
              ]
                .filter(Boolean)
                .join(" · ")}
            </dt>
            <dd>
              {issue.reason === "missing" ? t.diagNoValue : t.diagCellError}
            </dd>
          </div>
        ))}
      </dl>
      {total > report.samples.length && (
        <p className="monitorHint">
          {t.diagSample} · {t.diagNoValue} {number(report.missing)} ·{" "}
          {t.diagCellError} {number(report.errors)}
        </p>
      )}
      <p>{t.diagCellFix}</p>
    </details>
  );
}

const endpoint = "/api/v1/organizations/{org_id}/ingestion";
const report =
  "/api/v1/organizations/{org_id}/documents/{document_id}/versions/{version}/diagnostic";
const phases = ["integrity", "extraction", "embedding", "publication"] as const;
export const phaseNames = {
  integrity: "diagIntegrity",
  extraction: "diagAnalysis",
  embedding: "diagEmbedding",
  publication: "diagPublish",
} as const satisfies Record<
  NonNullable<Model["Diagnostic"]["phase"]>,
  keyof Messages
>;
const views = [
  "all",
  "processing",
  "review",
  "failed",
  "ready",
  "delayed",
] as const;
type View = (typeof views)[number];
const filters = {
  all: "diagAll",
  processing: "batchProcessing",
  review: "review",
  failed: "failed",
  ready: "ready",
  delayed: "diagDelay",
} as const satisfies Record<View, keyof Messages>;

function Status({ item }: { item: Model["QueueEntry"] }) {
  const { t } = useText();
  return (
    <span
      className={
        "pill " +
        (item.delayed
          ? "due"
          : item.state === "ready"
            ? "green"
            : item.state === "failed"
              ? "red"
              : "")
      }
    >
      {item.delayed ? t.diagDelay : t[item.state]}
    </span>
  );
}

function phaseLabel(t: Messages, item: Model["QueueEntry"]) {
  if (item.state === "pending") return t.diagWaiting;
  if (item.state === "review") return t.review;
  return item.phase ? t[phaseNames[item.phase]] : "—";
}

export function Processing({
  org,
  options,
  initial,
  close,
}: {
  org: Org;
  options: Option[];
  initial: Focus;
  close: Close;
}) {
  const { t, number, date } = useText();
  const [scope, choose] = useState(initial.scope);
  const [folder, select] = useState(initial.folder);
  const [recursive, include] = useState(initial.recursive);
  const [documents, restrict] = useState(initial.selected);
  const [metrics, showMetrics] = useState(false);
  const [view, setView] = useState<View>("all");
  const [selected, open] = useState<{ doc: string; version: number }>();
  const { filter, type, title, page, move } = useTerm();
  const back = useRef<HTMLButtonElement>(null);
  useEffect(() => back.current?.focus(), []);
  const folders = useFolders(org, scope, true);
  const query = {
    ...selectionOf({ scope, folder, recursive, selected: documents }),
    title,
    view,
    offset: page * 20,
    limit: 20,
  };
  const state = useLoad(
    () => read(api.GET(endpoint, { params: { ...params(org.id), query } })),
    JSON.stringify([org.id, query]),
  );
  useRefresh(state.reload, 5000);
  const data = state.value;
  const total = data
    ? data.ready + data.failed + data.review + data.processing
    : 0;
  const exit = () => {
    open(undefined);
    state.reload();
  };
  return (
    <section className="importCenter processing">
      <button className="batchBack" ref={back} onClick={close}>
        <ArrowLeft />
        {t.importCenter}
      </button>
      <Header title={t.monitor}>
        <button disabled={!data?.total} onClick={() => showMetrics(true)}>
          <ChartNoAxesColumn size={17} />
          {t.metricFormats}
        </button>
      </Header>
      {metrics && data && (
        <ProcessingMetrics data={data} close={() => showMetrics(false)} />
      )}
      <p className="monitorHint">{t.diagVisible}</p>
      {documents.length > 0 && (
        <div className="row monitorActions">
          <strong>
            {t.selection} · {number(documents.length)}
          </strong>
          <button
            className="link"
            onClick={() => {
              restrict([]);
              move(0);
            }}
          >
            {t.clearSelection}
          </button>
        </div>
      )}
      <div className="monitorFilter">
        <SearchBox
          label={t.searchDocs}
          value={filter}
          maxLength={96}
          change={type}
        />
        <ScopeSelect
          items={options}
          value={scope}
          change={(key) => {
            choose(key);
            select("");
            include(false);
            move(0);
          }}
        />
        <FolderChoice
          hideLabel
          folder={folder}
          items={folders.value?.filter((f) => f.editable) ?? []}
          options={options}
          root={t.allFolders}
          change={(id) => {
            select(id);
            include(!!id);
            move(0);
          }}
        />
      </div>
      {folders.error && <Loading state={folders} />}
      {folder && (
        <Recursive
          checked={recursive}
          change={(checked) => {
            include(checked);
            move(0);
          }}
        />
      )}
      <div className="monitorViews" role="group" aria-label={t.diagFilter}>
        {views.map((v) => (
          <button
            key={v}
            aria-pressed={v === view}
            onClick={() => {
              setView(v);
              move(0);
            }}
          >
            {t[filters[v]]}
            <span>{data ? number(v === "all" ? total : data[v]) : "—"}</span>
          </button>
        ))}
      </div>
      {!data ? (
        <Loading state={state} />
      ) : (
        <>
          {!data.items.length ? (
            <div className="box empty">
              <p>{t.policyEmpty}</p>
            </div>
          ) : (
            <div className="box">
              <div
                className="reviewLine reviewLabels monitorLine"
                aria-hidden="true"
              >
                <span>
                  {t.policyTitle} · {number(data.total)}
                </span>
                <span>{t.diagDate}</span>
                <span>{t.diagPhase}</span>
                <span>{t.status}</span>
              </div>
              {data.items.map((item) => {
                const Icon = item.article ? FilePenLine : FileText;
                return (
                  <button
                    key={item.document_id}
                    className="reviewLine monitorLine"
                    onClick={() =>
                      open({ doc: item.document_id, version: item.number })
                    }
                  >
                    <span className="reviewName">
                      <Icon />
                      <span>
                        <strong>{item.title}</strong>
                        <small>
                          {options.find((o) => o.key === scopeKey(item))?.label}{" "}
                          · v{number(item.number)}
                        </small>
                      </span>
                    </span>
                    <span>
                      <small>{t.diagDate}</small>
                      {date(item.created)}
                    </span>
                    <span>
                      <small>{t.diagPhase}</small>
                      {phaseLabel(t, item)}
                    </span>
                    <Status item={item} />
                    <ChevronRight />
                  </button>
                );
              })}
            </div>
          )}
          <Pager page={page} move={move} more={data.total > (page + 1) * 20} />
        </>
      )}
      {selected && (
        <Diagnostic
          org={org}
          focus={{
            scope,
            folder,
            recursive: !!folder && recursive,
            selected: documents,
          }}
          {...selected}
          close={exit}
          finish={exit}
        />
      )}
    </section>
  );
}

function EmbeddingUsage({
  usage,
}: {
  usage: NonNullable<Model["Diagnostic"]["embedding"]>;
}) {
  const { t, number, fileSize } = useText();
  return (
    <details className="embeddingUsage">
      <summary>
        <ChevronRight size={16} aria-hidden="true" />
        <span>{t.embeddingUsage}</span>
        <strong>
          {number(usage.completed + usage.resumed)} / {number(usage.planned)}
        </strong>
      </summary>
      <dl className="diagnosticGrid">
        <dt>{t.embeddingDone}</dt>
        <dd>{number(usage.completed)}</dd>
        <dt>{t.embeddingResumed}</dt>
        <dd>{number(usage.resumed)}</dd>
        <dt>{t.embeddingSaved}</dt>
        <dd>{number(usage.saved)}</dd>
        <dt>{t.embeddingBytes}</dt>
        <dd>{fileSize(usage.input_bytes)}</dd>
        {usage.tokens !== null && (
          <>
            <dt>{t.embeddingTokens}</dt>
            <dd>{number(usage.tokens)}</dd>
          </>
        )}
      </dl>
    </details>
  );
}

function Extraction({
  quality,
  parts,
  heading = true,
}: {
  quality: Model["Quality"];
  parts: boolean;
  heading?: boolean;
}) {
  const { t, number } = useText();
  return (
    <>
      {heading && <h3>{t.diagInput}</h3>}
      <dl className="diagnosticGrid">
        <dt>{t.diagPassages}</dt>
        <dd>{number(quality.passages)}</dd>
        <dt>{t.diagChars}</dt>
        <dd>{number(quality.characters)}</dd>
        {quality.pages_with_text > 0 && (
          <>
            <dt>{parts ? t.diagParts : t.diagPages}</dt>
            <dd>{number(quality.pages_with_text)}</dd>
          </>
        )}
        {quality.slides_with_text > 0 && (
          <>
            <dt>{t.diagSlides}</dt>
            <dd>{number(quality.slides_with_text)}</dd>
          </>
        )}
        {quality.cell_passages > 0 && (
          <>
            <dt>{t.diagCells}</dt>
            <dd>{number(quality.cell_passages)}</dd>
          </>
        )}
        <dt>{t.diagRepeat}</dt>
        <dd>{number(quality.repeated_passages)}</dd>
        <dt>{t.diagReplacement}</dt>
        <dd>{number(quality.replacement_characters)}</dd>
        {quality.confidence_min !== null && (
          <>
            <dt>{t.reviewCount}</dt>
            <dd>{number(quality.ocr_passages)}</dd>
            <dt>{t.correctionCount}</dt>
            <dd>{number(quality.corrected)}</dd>
            <dt>{t.diagMin}</dt>
            <dd>{number(quality.confidence_min)} / 100</dd>
            <dt>
              {t.diagBelow} ({number(quality.threshold)})
            </dt>
            <dd>{number(quality.below_threshold)}</dd>
          </>
        )}
      </dl>
      {quality.ocr_passages > 0 && (
        <p className="monitorHint">{t.diagOriginal}</p>
      )}
      {quality.replacement_characters > 0 && (
        <p className="error">{t.diagQualityWarning}</p>
      )}
    </>
  );
}

export function Diagnostic({
  embedded = false,
  focus,
  org,
  doc,
  version,
  close,
  finish,
}: {
  org: Org;
  doc: string;
  version: number;
  embedded?: boolean;
  focus: Focus;
  close: Close;
  finish: Close;
}) {
  const { t, number, date } = useText();
  const [review, edit] = useState<Model["Document"]>();
  const [checking, test] = useState<Model["Document"]>();
  const [metrics, showMetrics] = useState(false);
  const [coverage, showCoverage] = useState(false);
  const [recover, resume] = useState<Model["ReadingRecovery"]>();
  const [copyKey, prepare] = useState<string>();
  const [retryKey] = useState(() => crypto.randomUUID());
  const [inspect, showBlocks] = useState(false);
  const work = useWork();
  const path = { org_id: org.id, document_id: doc };
  const state = useLoad(
    () => read(api.GET(report, { params: { path: { ...path, version } } })),
    JSON.stringify([org.id, doc, version]),
  );
  const data = state.value;
  useRefresh(
    state.reload,
    data?.state === "pending" || data?.state === "indexing" ? 2000 : 8000,
  );
  const parts = wordParts(data?.format);
  const current = data?.latest === version;
  const excluded = focus.selected.length > 0 && !focus.selected.includes(doc);
  async function checkPublication() {
    if (!data?.published || excluded) return;
    const query = {
      ...selectionOf(focus),
      document_ids: focus.selected.length ? focus.selected : [doc],
      published_only: true,
      limit: 50,
    };
    const candidates = await read(
      api.GET("/api/v1/organizations/{org_id}/documents", {
        params: { ...params(org.id), query },
      }),
    );
    const publication = candidates.items.find((item) => item.id === doc);
    if (!publication?.editable) throw new Failure("not_found");
    if (publication.published !== data.published) {
      state.reload();
      throw new Failure("probeStale");
    }
    test(publication);
  }
  const retry = async () => {
    await read(
      api.POST("/api/v1/organizations/{org_id}/documents/{document_id}/retry", {
        params: {
          path,
          header: { "Idempotency-Key": retryKey },
          query: { expected_latest: version },
        },
      }),
    );
    finish();
  };
  const open = async () => {
    const item = await read(
      api.GET("/api/v1/organizations/{org_id}/documents/{document_id}", {
        params: { path },
      }),
    );
    if (
      item.latest.number !== version ||
      versionDetails(item.latest).state !== "review"
    )
      throw new Failure("review_conflict");
    edit(item);
  };
  const content = (
    <>
      {!data ? (
        <Loading state={state} />
      ) : (
        <div className="versionReport">
          <div className="row split">
            <strong>
              {data.title} · v{number(version)}
            </strong>
            <Status item={data} />
          </div>
          <p className="monitorHint">
            {data.format.toUpperCase()} · {t.diagDate}{" "}
            <time dateTime={data.created}>{date(data.created)}</time>
            {data.published
              ? " · " + t.diagPrevious + " v" + number(data.published)
              : ""}
          </p>
          {data.activation && (
            <p className="monitorHint publicationRecord">
              {t.diagActivation}{" "}
              <time dateTime={data.activation.at}>
                {date(data.activation.at)}
              </time>
              {data.activation.publisher && (
                <>
                  {" "}
                  · <bdi>{data.activation.publisher}</bdi>
                </>
              )}
            </p>
          )}
          {data.published ? (
            excluded ? (
              <p className="monitorHint">{t.probeInvalid}</p>
            ) : (
              <div className="diagnosticCheck">
                <button
                  type="button"
                  className="inspectBlocks"
                  aria-disabled={work.busy}
                  aria-busy={work.busy}
                  onClick={() => void work.run(checkPublication)}
                >
                  <SearchCheck size={16} /> {t.testSearch}
                </button>
                {data.published !== version && (
                  <span>
                    {t.probePublication} v{number(data.published)}
                  </span>
                )}
              </div>
            )
          ) : (
            <p className="monitorHint">
              {data.state === "review"
                ? t.probeAwaitReview
                : data.state === "failed"
                  ? t.probeNoIndex
                  : t.probeWait}
            </p>
          )}
          {checking && data.published && (
            <SearchChecks
              org={org}
              doc={checking}
              initial={focus}
              initialPage={0}
              close={() => {
                test(undefined);
                state.reload();
              }}
            />
          )}
          <CoverageNotice parts={parts} pages={data.excluded_pages} />
          {data.quality?.cell_issues && (
            <CellReport
              report={data.quality.cell_issues}
              files={data.cell_issue_files}
            />
          )}
          {data.delayed && <p className="error">{t.diagDelayed}</p>}
          {data.error && <p className="error">{message(t, data.error)}</p>}
          {data.extraction_saved ? (
            <div className="savedExtraction" role="status">
              <strong>{t.extractionSaved}</strong>
              <span>{t.extractionSavedHint}</span>
            </div>
          ) : (
            data.extraction_reused && (
              <p className="monitorHint">{t.extractionReused}</p>
            )
          )}
          {pageFormats.has(data.format) && (
            <>
              <button
                type="button"
                className="inspectBlocks"
                onClick={() => showCoverage(true)}
              >
                <FileText size={16} /> {parts ? t.partReport : t.pageReport}
              </button>
              {coverage && (
                <PageReport
                  parts={parts}
                  org={org.id}
                  doc={doc}
                  version={version}
                  title={data.title}
                  active={data.state === "pending" || data.state === "indexing"}
                  close={() => showCoverage(false)}
                />
              )}
            </>
          )}
          {data.runs == null ? (
            <p className="monitorHint">
              {data.state === "pending" || data.state === "indexing"
                ? t.diagWaiting
                : t.diagUnavailable}
            </p>
          ) : (
            <>
              <div className="row split metricHeading">
                <h3>{t.diagDurations}</h3>
                {data.processing_id && (
                  <button className="link" onClick={() => showMetrics(true)}>
                    {t.metricRun}
                  </button>
                )}
              </div>
              {metrics && data.processing_id && (
                <AttemptMetrics data={data} close={() => showMetrics(false)} />
              )}
              <dl className="diagnosticGrid">
                <dt>{t.diagRuns}</dt>
                <dd>{number(data.runs)}</dd>
                {phases.map((phase) => {
                  const duration = data.timings_ms[phase];
                  const active =
                    phase === data.phase && data.state === "indexing";
                  const failed =
                    phase === data.phase &&
                    data.state === "failed" &&
                    data.error !== "review_rejected" &&
                    data.error !== "superseded";
                  return (
                    <div key={phase} className={failed ? "phaseFailure" : ""}>
                      <dt>{t[phaseNames[phase]]}</dt>
                      <dd>
                        {active
                          ? t.diagNow
                          : duration != null
                            ? number(duration) + " ms"
                            : "—"}
                        {failed ? " · " + t.failed : ""}
                      </dd>
                    </div>
                  );
                })}
                {data.window_count != null && (
                  <>
                    <dt>{t.diagVectors}</dt>
                    <dd>{number(data.window_count)}</dd>
                  </>
                )}
                {data.reused_count != null && (
                  <>
                    <dt>{t.diagReused}</dt>
                    <dd>{number(data.reused_count)}</dd>
                  </>
                )}
              </dl>
            </>
          )}
          {data.embedding && data.embedding.planned > 0 && (
            <EmbeddingUsage usage={data.embedding} />
          )}
          {data.quality &&
            (data.extraction_saved && data.embedding ? (
              <details className="sourceCounts">
                <summary>
                  <ChevronRight size={16} aria-hidden="true" />
                  <span>{t.diagInput}</span>
                </summary>
                <Extraction
                  parts={parts}
                  quality={data.quality}
                  heading={false}
                />
              </details>
            ) : (
              <Extraction parts={parts} quality={data.quality} />
            ))}
          {data.state === "ready" &&
            (data.has_blocks ? (
              <button
                type="button"
                className="inspectBlocks"
                onClick={() => showBlocks(true)}
              >
                <FileText size={16} /> {t.inspectBlocks}
              </button>
            ) : (
              <p className="monitorHint">{t.blockLegacy}</p>
            ))}
          {data.has_corrections && (
            <CorrectionHistory path={{ ...path, version }} title={data.title} />
          )}
          {inspect && data.has_blocks && (
            <SourceBlocks
              org={org.id}
              doc={doc}
              version={version}
              title={data.title}
              close={() => showBlocks(false)}
            />
          )}
          <Feedback work={work} />
          {data.can_open_review && (
            <button
              type="button"
              className="inspectBlocks"
              onClick={() => prepare(crypto.randomUUID())}
            >
              <FilePenLine size={16} /> {t.editPublished}
            </button>
          )}
          {copyKey && (
            <Confirm
              title={t.editPublished}
              label={t.startCopy}
              danger={false}
              close={() => prepare(undefined)}
              description={
                <>
                  <strong>
                    {data.title} · v{number(version)}
                  </strong>
                  <br />
                  {t.copyHint}
                </>
              }
              submit={async () => {
                await read(
                  api.POST(
                    "/api/v1/organizations/{org_id}/documents/{document_id}/versions/{version}/review-copy",
                    {
                      params: {
                        path: { ...path, version },
                        header: { "Idempotency-Key": copyKey },
                      },
                      body: { expected_latest: version },
                    },
                  ),
                );
                finish();
              }}
            />
          )}
          {current && data.state === "review" && (
            <button
              className="primary"
              disabled={work.busy}
              onClick={() => void work.run(open)}
            >
              <ScanText />
              {t.reviewOpen}
            </button>
          )}
          {recover && (
            <SelectPages
              parts={parts}
              path={{ ...path, version }}
              title={data.title}
              review={{
                revision: recover.revision,
                recovery: recover,
                priorities: [],
              }}
              queued={() => {
                resume(undefined);
                state.reload();
                work.setNotice("readWait");
              }}
              close={() => resume(undefined)}
            />
          )}
          {current && data.recovery && (
            <p className="monitorHint">
              {parts ? t.emptyPicture : t.emptyScan}
            </p>
          )}
          {current &&
            data.state === "failed" &&
            (data.retryable || data.recovery) && (
              <div className="actions">
                {data.retryable && (
                  <button
                    className={data.recovery ? "" : "primary"}
                    disabled={work.busy}
                    onClick={() => void work.run(retry)}
                  >
                    <RotateCcw />
                    {t.retry}
                  </button>
                )}
                {data.recovery && (
                  <button
                    className="primary"
                    disabled={work.busy}
                    onClick={() => resume(data.recovery ?? undefined)}
                  >
                    <ScanText />
                    {parts ? t.readPictures : t.readAgain}
                  </button>
                )}
              </div>
            )}
          {review && (
            <Review
              queued={() => {
                edit(undefined);
                state.reload();
                work.setNotice("readWait");
              }}
              org={org}
              doc={review}
              close={() => {
                edit(undefined);
                state.reload();
              }}
              finish={finish}
            />
          )}
        </div>
      )}
    </>
  );
  return embedded ? (
    content
  ) : (
    <Modal title={t.diagnostic} close={close} busy={work.busy}>
      {content}
    </Modal>
  );
}
