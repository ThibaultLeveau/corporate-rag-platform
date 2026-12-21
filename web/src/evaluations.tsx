import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ChartNoAxesCombined,
  CheckCircle2,
  Download,
  FileJson,
  Play,
  Plus,
  Square,
  Trash2,
  Upload,
} from "lucide-react";
import {
  api,
  Failure,
  params,
  read,
  useLoad,
  useWork,
  type Model,
  type Org,
} from "./client";
import { message, useText, type Messages } from "./i18n";
import {
  Actions,
  Confirm,
  Feedback,
  Form,
  Loading,
  Modal,
  type Close,
} from "./shared";
import { parseSet } from "./evaluation-file";
import "./evaluations.css";

type Suite = Model["EvaluationSet"];
type Job = Model["EvaluationJob"];
type Plan = Model["EvaluationPlan"];
type Mode = Model["EvaluationStart"]["mode"];
type Category = Exclude<keyof Model["EvaluationCounts"], "total">;
type Result = Model["EvaluationResult"];
const sets = "/api/v1/organizations/{org_id}/evaluations";
const item = "/api/v1/organizations/{org_id}/evaluations/{set_id}";
const jobPath =
  "/api/v1/organizations/{org_id}/evaluations/{set_id}/jobs/{job_id}";
const categories: Category[] = ["direct", "multi", "reasoning", "abstention"];
const modes: Mode[] = ["auto", "fast", "deep_think"];
function categoryName(t: Messages, key: Category) {
  return {
    direct: t.evDirect,
    multi: t.evMulti,
    reasoning: t.evReason,
    abstention: t.evAbsent,
  }[key];
}

function category(q: Model["EvaluationQuestion"]): Category {
  if (q.task === "abstention") return "abstention";
  if (q.document_scope === "multi") return "multi";
  return q.task === "retrieval_reasoning" ? "reasoning" : "direct";
}
function modeName(t: Messages, mode: Mode) {
  return { fast: "Fast", auto: t.evAuto, deep_think: "Deep Think" }[mode];
}
export function split(total: number): Model["EvaluationCounts"] {
  const base = Math.floor(total / 4);
  const extra = total % 4;
  return {
    total,
    direct: base + Number(extra >= 1),
    multi: base + Number(extra >= 2),
    reasoning: base + Number(extra >= 3),
    abstention: base,
  };
}
function Mix({ plan }: { plan: Plan }) {
  const { t, number } = useText();
  return (
    <div className="evMix">
      <div aria-hidden="true">
        {categories.map((key) => (
          <span key={key} hidden={!plan[key]} style={{ flex: plan[key] }} />
        ))}
      </div>
      <div>
        {categories.map((key) => (
          <span key={key}>
            {categoryName(t, key)} <strong>{number(plan[key])}</strong>
          </span>
        ))}
      </div>
    </div>
  );
}
function Create({
  org,
  close,
  select,
}: {
  org: Org;
  close: Close;
  select: (id: string) => void;
}) {
  const { t, lang, number } = useText(),
    work = useWork();
  const [plan, change] = useState<Plan>({
    title: "",
    language: lang,
    ...split(10),
  });
  const sum = categories.reduce((n, k) => n + plan[k], 0);
  const valid =
    Number.isInteger(plan.total) &&
    plan.total > 0 &&
    plan.total <= 500 &&
    categories.every((k) => Number.isInteger(plan[k]) && plan[k] >= 0) &&
    sum === plan.total;
  function count(key: Category | "total", label: string) {
    return (
      <label key={key}>
        <span>
          {label}
          {key === "reasoning" && (
            <small id="reasoningHint">{t.evDeduce}</small>
          )}
        </span>
        <input
          aria-label={label}
          aria-describedby={key === "reasoning" ? "reasoningHint" : undefined}
          required
          type="number"
          min={key === "total" ? 1 : 0}
          max={
            key === "total" || !Number.isInteger(plan.total) ? 500 : plan.total
          }
          value={Number.isNaN(plan[key]) ? "" : plan[key]}
          onChange={(e) => {
            const n = e.currentTarget.valueAsNumber;
            change({
              ...plan,
              ...(key === "total" && Number.isInteger(n) && n > 0 && n <= 500
                ? split(n)
                : { [key]: n }),
            });
          }}
        />
      </label>
    );
  }
  return (
    <Modal title={t.evCreate} close={close} busy={work.busy}>
      <Form
        submit={() =>
          void work.run(async () => {
            if (!valid) throw new Failure("evMismatch");
            const created = await read(
              api.POST(sets, { params: params(org.id), body: plan }),
            );
            select(created.id);
            close();
          })
        }
      >
        <label>
          {t.title}
          <input
            required
            maxLength={96}
            value={plan.title}
            onChange={(e) => change({ ...plan, title: e.target.value })}
          />
        </label>
        <div className="evPair">
          {count("total", t.evTotal)}
          <label>
            {t.evLang}
            <select
              value={plan.language}
              onChange={(e) =>
                change({
                  ...plan,
                  language: e.target.value === "en" ? "en" : "fr",
                })
              }
            >
              <option value="fr">Français</option>
              <option value="en">English</option>
            </select>
          </label>
        </div>
        <div className="evAllocation">
          <div className="row">
            <strong className="grow">{t.evType}</strong>
            <output className={valid ? "ok" : "error"} aria-label={t.evType}>
              {Number.isFinite(sum) ? number(sum) : "—"} /{" "}
              {Number.isFinite(plan.total) ? number(plan.total) : "—"}
            </output>
          </div>
          {categories.map((k) => count(k, categoryName(t, k)))}
          {!valid && (
            <p className="error" role="alert">
              {t.evMismatch}
            </p>
          )}
        </div>
        <p>{t.evCost}</p>
        <Feedback work={work} />
        <Actions close={close} busy={work.busy} disabled={!valid}>
          {t.evGenerate}
        </Actions>
      </Form>
    </Modal>
  );
}

function percent(correct: number, total: number, lang: string) {
  return new Intl.NumberFormat(lang, {
    style: "percent",
    maximumFractionDigits: 2,
  }).format(correct / total);
}
function Summary({ runs, total }: { runs: Job[]; total: number }) {
  const { t, lang } = useText();
  const [last, previous] = runs;
  if (!last) return <p>{t.evNoRuns}</p>;
  const change = previous
    ? new Intl.NumberFormat(lang, {
        signDisplay: "exceptZero",
        maximumFractionDigits: 2,
      }).format((100 * (last.correct - previous.correct)) / total)
    : "—";
  return (
    <div className="evGroup">
      <div className="evScores">
        <div>
          <small>{t.evLatest}</small>
          <strong>{percent(last.correct, total, lang)}</strong>
          <span>
            {last.correct} / {total}
          </span>
        </div>
        <div>
          <small>{t.evPrevious}</small>
          <strong>
            {previous ? percent(previous.correct, total, lang) : "—"}
          </strong>
          {previous && (
            <span>
              {previous.correct} / {total}
            </span>
          )}
        </div>
        <div>
          <small>{t.evDelta}</small>
          <strong>{change}</strong>
        </div>
      </div>
      {previous &&
        (previous.mode !== last.mode ||
          previous.config.provider !== last.config.provider ||
          previous.config.model !== last.config.model ||
          previous.config.embedding !== last.config.embedding) && (
          <p>{t.evDifferent}</p>
        )}
    </div>
  );
}
function save(file: Model["EvaluationExport"], id: string) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(file, null, 2)], { type: "application/json" }),
  );
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "rag-" + id + ".json";
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
function verdict(t: Messages, r: Result) {
  if (r.override != null) return t.evManual;
  return {
    judged: r.feedback,
    abstained: t.evAbstained,
    unexpected_answer: t.evUnexpected,
    missing_answer: t.evMissing,
    missing_source: t.evSource,
    error: t.evError,
  }[r.reason];
}

function statusLabel(t: Messages, r: Result) {
  if (r.reason !== "error")
    return (r.override ?? r.correct) ? t.evCorrect : t.evWrong;
  if (r.error_stage === "judge") return t.evJudgeError;
  if (r.error_stage === "answer") return t.evAnswerError;
  return t.evError;
}

type EvidenceQuestion = Pick<
  Model["EvaluationQuestion"],
  "id" | "expected_document_ids" | "answerable"
>;

export function EvaluationVerdict({
  question,
  result,
}: {
  question: EvidenceQuestion;
  result: Result;
}) {
  const { t, number } = useText();
  if (result.reason === "error") return null;
  const search = question.answerable ? result.retrieval : null;
  const expected = question.expected_document_ids;
  const cited = result.cited_document_ids;
  const alternative =
    result.reason === "missing_source" &&
    result.override == null &&
    expected.some((id) => !cited.includes(id)) &&
    cited.some((id) => !expected.includes(id));
  return (
    <div>
      <p>
        {verdict(t, result)}{" "}
        {result.format_ok != null &&
          (result.format_ok ? t.evMatches : t.evDiffers)}
      </p>
      {alternative && <p>{t.evEquivalentSource}</p>}
      {search && search.documents_expected > 0 && (
        <small>
          {t.evTopFive} · {t.evExpectedDocs} {number(search.documents_found)} /{" "}
          {number(search.documents_expected)}
          {search.passages_expected != null &&
            search.passages_expected > 0 &&
            search.passages_found != null && (
              <>
                {" "}
                · {t.evLocated} {number(search.passages_found)} /{" "}
                {number(search.passages_expected)}
              </>
            )}
        </small>
      )}
    </div>
  );
}

function evidenceScores(
  questions: EvidenceQuestion[],
  results: ReadonlyMap<string, Result>,
) {
  const answers = { found: 0, total: 0 };
  const documents = { found: 0, total: 0 };
  const complete = { found: 0, total: 0 };
  const passages = { found: 0, total: 0 };
  const citations = { found: 0, total: 0 };
  for (const q of questions) {
    const r = results.get(q.id);
    if (!r || r.reason === "error") continue;
    answers.total++;
    if (r.override ?? r.correct) answers.found++;
    if (!q.answerable) continue;

    const cited = new Set(r.cited_document_ids);
    for (const id of new Set(q.expected_document_ids)) {
      citations.total++;
      if (cited.has(id)) citations.found++;
    }

    // Older reports have citations but no retrieval record. Count only
    // measured ranks, and keep positional recall separate from document recall.
    const search = r.retrieval;
    if (!search || !search.documents_expected) continue;
    documents.found += search.documents_found;
    documents.total += search.documents_expected;
    complete.total++;
    if (search.documents_found === search.documents_expected) complete.found++;
    if (search.passages_expected && search.passages_found != null) {
      passages.found += search.passages_found;
      passages.total += search.passages_expected;
    }
  }
  return { answers, documents, complete, passages, citations };
}

export function EvaluationMetrics({
  questions,
  results,
}: {
  questions: EvidenceQuestion[];
  results: ReadonlyMap<string, Result>;
}) {
  const { t, lang, number } = useText();
  const scores = evidenceScores(questions, results);
  const rows: [string, { found: number; total: number }][] = [
    [t.evAnswerScore, scores.answers],
    [t.evDocumentRecall, scores.documents],
    [t.evCompleteRecall, scores.complete],
    [t.evPassageRecall, scores.passages],
    [t.evCitationRecall, scores.citations],
  ];
  return (
    <section className="box padded evMetrics" aria-label={t.evMetrics}>
      <h2>{t.evMetrics}</h2>
      <p>{t.evRecallInfo}</p>
      <dl aria-live="polite">
        {rows.map(([label, { found, total }]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>
              {total ? (
                <>
                  <span>
                    {number(found)} / {number(total)}
                  </span>
                  <strong>{percent(found, total, lang)}</strong>
                </>
              ) : (
                t.evNotMeasured
              )}
            </dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function Reader({
  org,
  suite,
  job,
  close,
  reload,
}: {
  org: Org;
  suite: Suite;
  job?: Job;
  close: Close;
  reload: Close;
}) {
  const { t, lang } = useText(),
    work = useWork();
  const [failed, filter] = useState(false),
    [task, choose] = useState(""),
    [page, move] = useState(0);
  const path = { org_id: org.id, set_id: suite.id, job_id: job?.id ?? "" };
  const data = useLoad(
    async () => ({
      file: await read(api.GET(item, { params: { path } })),
      report: job
        ? await read(api.GET(jobPath, { params: { path } }))
        : undefined,
    }),
    suite.id + path.job_id,
  );
  if (!data.value) return <Loading state={data} />;
  const { file, report } = data.value;
  const results = new Map(report?.results.map((r) => [r.question_id, r]));
  const questions = file.questions.filter((q) => !report || results.has(q.id));
  const selected = questions.filter((q) => !task || task === category(q));
  const matches = selected.filter((q) => {
    const r = results.get(q.id);
    return !failed || !r || !(r.override ?? r.correct);
  });
  const pages = Math.max(1, Math.ceil(matches.length / 10)),
    current = Math.min(page, pages - 1);
  function review(id: string, correct: boolean | null) {
    void work.run(async () => {
      const updated = await read(
        api.PUT(
          "/api/v1/organizations/{org_id}/evaluations/{set_id}/jobs/{job_id}/review",
          { params: { path }, body: { question_id: id, correct } },
        ),
      );
      data.setValue({ file, report: updated });
      reload();
    });
  }
  return (
    <>
      <div className="pageTitle">
        <button onClick={close}>
          <ArrowLeft />
          {t.evSet}
        </button>
        <h2>{job?.config.label ?? file.title}</h2>
      </div>
      {report && (
        <section className="box padded">
          <h2>{t.evBreakdown}</h2>
          <div className="evScores evBreakdown">
            {categories.map((k) => {
              const group = questions.filter((q) => category(q) === k);
              const correct = group.filter((q) => {
                const r = results.get(q.id);
                return r?.override ?? r?.correct;
              }).length;
              return (
                <div key={k}>
                  <small>{categoryName(t, k)}</small>
                  <strong>
                    {group.length ? percent(correct, group.length, lang) : "—"}
                  </strong>
                  <span>
                    {correct} / {group.length}
                  </span>
                </div>
              );
            })}
          </div>
          <p>{t.evInfo}</p>
        </section>
      )}
      <div className="row">
        <label>
          {t.evType}
          <select
            value={task}
            onChange={(e) => {
              choose(e.target.value);
              move(0);
            }}
          >
            <option value="">{t.evAll}</option>
            {categories.map((k) => (
              <option key={k} value={k}>
                {categoryName(t, k)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {report && (
        <>
          <EvaluationMetrics questions={selected} results={results} />
          <label className="check">
            <input
              type="checkbox"
              checked={failed}
              onChange={(e) => {
                filter(e.target.checked);
                move(0);
              }}
            />
            {t.evFailureFilter}
          </label>
        </>
      )}
      <Feedback work={work} />
      {!matches.length && (
        <p>{selected.length ? t.evNoFailures : t.evNoMatches}</p>
      )}
      {matches.slice(current * 10, current * 10 + 10).map((q) => {
        const r = results.get(q.id),
          correct = r?.override ?? r?.correct;
        return (
          <article className="box padded evCase" key={q.id}>
            <div>
              <small>
                {q.id} · {categoryName(t, category(q))}
              </small>
              <h3>{q.question}</h3>
            </div>
            {r && (
              <>
                <div className={correct ? "ok" : "error"}>
                  {correct && <CheckCircle2 />}
                  <strong>{statusLabel(t, r)}</strong> · {modeName(t, r.mode)}
                </div>
                {r.answer && (
                  <div>
                    <strong>{t.evGiven}</strong>
                    <p>{r.answer}</p>
                    <small>
                      {t.evCited} ·{" "}
                      {r.cited_document_ids
                        .map((id) => file.documents[id]?.title)
                        .join(" · ") || "—"}
                    </small>
                  </div>
                )}
                <EvaluationVerdict question={q} result={r} />
              </>
            )}
            <div>
              <strong>{t.evCriteria}</strong>
              <p>{q.expected_answer.content}</p>
            </div>
            <div>
              <strong>{t.evFormat}</strong>
              <p>{q.expected_answer.format}</p>
            </div>
            <details>
              <summary>{t.evProof}</summary>
              {q.references.map((ref, i) => (
                <div key={i}>
                  <strong>{file.documents[ref.document_id]?.title}</strong>
                  <p>
                    {ref.position
                      ? t.evPassage + " " + ref.position
                      : t.evLines + " " + ref.lines?.join(", ")}
                  </p>
                  {ref.quote && <p>{ref.quote}</p>}
                </div>
              ))}
            </details>
            {r && r.reason !== "error" && job?.status === "completed" && (
              <div className="row">
                <button
                  disabled={work.busy}
                  onClick={() => review(q.id, !correct)}
                >
                  {t.evReview} · {correct ? t.evWrong : t.evCorrect}
                </button>
                {r.override != null && (
                  <button
                    disabled={work.busy}
                    onClick={() => review(q.id, null)}
                  >
                    {t.evReset}
                  </button>
                )}
              </div>
            )}
          </article>
        );
      })}
      {pages > 1 && (
        <div className="row">
          <button disabled={!current} onClick={() => move(current - 1)}>
            {t.previous}
          </button>
          {current + 1} / {pages}
          <button
            disabled={current + 1 >= pages}
            onClick={() => move(current + 1)}
          >
            {t.next}
          </button>
        </div>
      )}
    </>
  );
}

function Dashboard({
  org,
  suite,
  reload,
  remove,
}: {
  org: Org;
  suite: Suite;
  reload: Close;
  remove: Close;
}) {
  const { t, lang, date } = useText(),
    work = useWork();
  const [reading, show] = useState<Job | "questions">(),
    [deleting, confirm] = useState(false);
  const [mode, pick] = useState<Mode>("auto"),
    [label, name] = useState("");
  const { id: set_id, plan, jobs } = suite,
    path = { org_id: org.id, set_id };
  const plays = jobs.filter((j) => j.mode),
    complete = plays.filter((j) => j.status === "completed");
  const active = jobs.find((j) => j.status === "running");
  const prepared = suite.size === plan.total;
  function control(j: Job, stop: boolean) {
    const values = { path: { ...path, job_id: j.id } };
    return work.run(async () => {
      if (stop)
        await read(
          api.POST(
            "/api/v1/organizations/{org_id}/evaluations/{set_id}/jobs/{job_id}/stop",
            { params: values },
          ),
        );
      else
        await read(
          api.POST(
            "/api/v1/organizations/{org_id}/evaluations/{set_id}/jobs/{job_id}/resume",
            { params: values },
          ),
        );
      reload();
    });
  }
  if (reading)
    return (
      <Reader
        org={org}
        suite={suite}
        job={reading === "questions" ? undefined : reading}
        close={() => show(undefined)}
        reload={reload}
      />
    );
  return (
    <>
      <section className="box padded evDashboard">
        <div className="row">
          <div className="grow">
            <small>
              {t.evScope} · {date(suite.created)}
            </small>
            <h2>{plan.title}</h2>
          </div>
          {prepared && (
            <>
              <button onClick={() => show("questions")}>
                <FileJson />
                {t.evReading}
              </button>
              <button
                disabled={work.busy}
                onClick={() =>
                  work.run(async () =>
                    save(
                      await read(api.GET(item, { params: { path } })),
                      set_id,
                    ),
                  )
                }
              >
                <Download />
                {t.evDownload}
              </button>
            </>
          )}
          <button
            aria-label={t.delete}
            title={t.delete}
            className="icon"
            disabled={work.busy || !!active}
            onClick={() => confirm(true)}
          >
            <Trash2 />
          </button>
        </div>
        <strong>
          {t.evTotal} · {plan.total}
        </strong>
        <Mix plan={plan} />
        {!suite.compatible && <p className="error">{t.evaluation_changed}</p>}
        {active && (
          <div className="evProgress" role="status">
            <div className="row">
              <strong className="grow">
                {active.mode ? t.evRunning : t.evProgress} · {active.processed}{" "}
                / {plan.total}
              </strong>
              <button
                disabled={work.busy}
                onClick={() => control(active, true)}
              >
                <Square />
                {t.evStop}
              </button>
            </div>
            <progress max={plan.total} value={active.processed} />
          </div>
        )}
        {prepared && !active && suite.compatible && (
          <>
            <div className="evStart">
              <label>
                {t.evLabel}
                <input
                  maxLength={96}
                  value={label}
                  placeholder={t.evResults + " " + (plays.length + 1)}
                  onChange={(e) => name(e.target.value)}
                />
              </label>
              <label>
                {t.evMode}
                <select
                  value={mode}
                  onChange={(e) => {
                    const value = modes.find((m) => m === e.target.value);
                    if (value) pick(value);
                  }}
                >
                  {modes.map((m) => (
                    <option value={m} key={m}>
                      {modeName(t, m)}
                    </option>
                  ))}
                </select>
              </label>
              <button
                className="primary"
                disabled={work.busy}
                onClick={() =>
                  work.run(async () => {
                    await read(
                      api.POST(
                        "/api/v1/organizations/{org_id}/evaluations/{set_id}/jobs",
                        {
                          params: { path },
                          body: {
                            mode,
                            label:
                              label.trim() ||
                              t.evResults + " " + (plays.length + 1),
                          },
                        },
                      ),
                    );
                    name("");
                    reload();
                  })
                }
              >
                <Play />
                {t.evReplay}
              </button>
            </div>
            <small>
              {!plays.length && t.evNotes} {t.evCost}
            </small>
          </>
        )}
        <Feedback work={work} />
      </section>
      {prepared && (
        <section className="box padded">
          <h2>
            <ChartNoAxesCombined />
            {t.evCompare}
          </h2>
          <Summary runs={complete} total={plan.total} />
        </section>
      )}
      {(plays.length > 0 || (!prepared && !active)) && (
        <section className="box padded evHistory">
          <h2>{t.evHistory}</h2>
          {jobs
            .filter((j) => j.mode || !prepared)
            .map((j) => (
              <div key={j.id} className="evRun">
                <div>
                  <strong>{j.mode ? j.config.label : t.evProgress}</strong>
                  <p>
                    {date(j.created)} · {j.mode && modeName(t, j.mode)} ·{" "}
                    {j.config.model}
                  </p>
                  <small>
                    {t.evBuild} · {j.config.build} · {j.config.provider} ·{" "}
                    {j.config.embedding}
                  </small>
                  {j.error && <p className="error">{message(t, j.error)}</p>}
                </div>
                <div>
                  {j.status === "completed" ? (
                    <>
                      <strong>{percent(j.correct, plan.total, lang)}</strong>
                      <progress value={j.correct} max={plan.total} />
                      <small>
                        {j.correct} / {plan.total} · {t.evErrors} {j.errors}
                      </small>
                    </>
                  ) : (
                    <span>
                      {j.status === "stopped"
                        ? t.evStopped
                        : j.status === "failed"
                          ? t.failed
                          : j.mode
                            ? t.evRunning
                            : t.evProgress}{" "}
                      · {j.processed} / {plan.total}
                    </span>
                  )}
                </div>
                <div className="row">
                  {j.mode && j.processed > 0 && j.status !== "running" && (
                    <button onClick={() => show(j)}>{t.evDetails}</button>
                  )}
                  {suite.compatible &&
                    !active &&
                    ["stopped", "failed"].includes(j.status) && (
                      <button
                        disabled={work.busy}
                        onClick={() => control(j, false)}
                      >
                        {t.evResume}
                      </button>
                    )}
                </div>
              </div>
            ))}
        </section>
      )}
      {deleting && (
        <Confirm
          title={t.evRemove}
          description={plan.title}
          label={t.delete}
          close={() => confirm(false)}
          submit={async () => {
            await read(api.DELETE(item, { params: { path } }));
            confirm(false);
            remove();
          }}
        />
      )}
    </>
  );
}
export function Evaluations({ org }: { org: Org }) {
  const { t, date, lang } = useText(),
    work = useWork(),
    input = useRef<HTMLInputElement>(null);
  const [selected, pick] = useState(""),
    [creating, open] = useState(false);
  const list = useLoad(
    () => read(api.GET(sets, { params: params(org.id) })),
    org.id,
  );
  const suite = list.value?.find((s) => s.id === selected) ?? list.value?.[0];
  const active = list.value?.some((s) =>
    s.jobs.some((j) => j.status === "running"),
  );
  useEffect(() => {
    const timer = window.setTimeout(list.reload, active ? 1800 : 30000);
    return () => clearTimeout(timer);
  }, [list.value, active]);
  function select(id: string) {
    pick(id);
    list.reload();
  }
  return (
    <>
      <div className="pageTitle">
        <div className="grow row evHeading">
          <h1>{t.evaluations}</h1>
          <a href={"/docs/api?lang=" + lang + "#guide-evaluations"}>{t.api}</a>
        </div>
        <input
          hidden
          ref={input}
          type="file"
          accept=".json,application/json"
          aria-label={t.evImport}
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            if (!file) return;
            void work.run(async () => {
              if (file.size > 8388608) throw new Failure("evBadFile");
              const imported = await read(
                api.POST("/api/v1/organizations/{org_id}/evaluations/import", {
                  params: params(org.id),
                  body: parseSet(await file.text()),
                }),
              );
              select(imported.id);
            });
          }}
        />
        <button disabled={work.busy} onClick={() => input.current?.click()}>
          <Upload />
          {t.evImport}
        </button>
        <button className={suite ? "" : "primary"} onClick={() => open(true)}>
          <Plus />
          {t.evCreate}
        </button>
      </div>
      <Feedback work={work} />
      {!list.value ? (
        <Loading state={list} />
      ) : !suite ? (
        <div className="box empty">
          <FileJson />
          <p>{t.evEmpty}</p>
        </div>
      ) : (
        <>
          <label>
            {t.evSet}
            <select value={suite.id} onChange={(e) => pick(e.target.value)}>
              {list.value.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.plan.title} · {date(s.created)} · {s.id.slice(0, 6)}
                </option>
              ))}
            </select>
          </label>
          <Dashboard
            key={suite.id}
            org={org}
            suite={suite}
            reload={list.reload}
            remove={() => select("")}
          />
        </>
      )}
      {creating && (
        <Create org={org} select={select} close={() => open(false)} />
      )}
    </>
  );
}
