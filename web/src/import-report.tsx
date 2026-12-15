import { useState } from "react";
import { Download } from "lucide-react";
import { api, read, useLoad, useWork, type Model } from "./client";
import type { paths } from "./contract";
import { phaseNames } from "./diagnostics";
import { message, useText, type Messages } from "./i18n";
import { Pager, useRefresh } from "./knowledge";
import { Feedback, Loading, Modal, type Close } from "./shared";

const endpoint = "/api/v1/organizations/{org_id}/imports/{batch_id}/items";
type Query = NonNullable<paths[typeof endpoint]["get"]["parameters"]["query"]>;
type View = NonNullable<Query["view"]>;
type Item = Model["ReportItem"];
export const stageNames = {
  waiting: "batchWaiting",
  staged: "batchStaged",
  skipped: "skippedItem",
  rejected: "batchRejected",
  superseded: "superseded",
  pending: "pending",
  indexing: "indexing",
  failed: "failed",
  review: "review",
  ready: "ready",
} as const satisfies Record<Item["state"], keyof Messages>;
const views = {
  all: "allStages",
  receiving: "batchReceiving",
  processing: "batchProcessing",
  attention: "batchAttention",
  ready: "batchPublished",
  review: "review",
  failed: "failed",
  skipped: "batchSkipped",
} as const satisfies Record<View, keyof Messages>;
const warnings = {
  low_confidence: "reportConfidence",
  replacement_characters: "diagReplacement",
  repetition: "diagRepeat",
  cell_issues: "diagCellIssues",
} as const satisfies Record<Item["warnings"][number], keyof Messages>;
export const reportViews = {
  allStages: "all",
  batchReceiving: "receiving",
  batchAttention: "attention",
  batchPublished: "ready",
  batchSkipped: "skipped",
} as const satisfies Record<string, View>;
const outcomes = {
  published: "reportPublished",
  empty: "batchNoResults",
  partial: "reportSkipped",
  with_errors: "reportErrors",
  processing: "batchProcessing",
  receiving: "batchReceiving",
  review: "review",
} as const satisfies Record<Model["ImportReport"]["outcome"], keyof Messages>;

export function batchLabel(data: Model["BatchInfo"], t: Messages) {
  if (data.remaining) return t.batchReceiving;
  if (data.processing) return t.batchProcessing;
  if (data.review) return t.review;
  if (data.failed) return t.reportErrors;
  return data.skipped ? t.reportSkipped : t.reportPublished;
}

export function Progress({ data }: { data: Model["Progress"] }) {
  const { t, number } = useText();
  const values = [
    data.phase ? t[phaseNames[data.phase]] : null,
    data.elapsed_ms !== null ? number(data.elapsed_ms) + " ms" : null,
    data.pages_with_text !== null
      ? t.diagPages + " " + number(data.pages_with_text)
      : null,
  ].filter(Boolean);
  return (
    <>
      {values.length > 0 && <small>{values.join(" · ")}</small>}
      {data.warnings.length > 0 && (
        <small className="collision">
          {data.warnings.map((w) => t[warnings[w]]).join(" · ")}
        </small>
      )}
    </>
  );
}

function Bounds({ item }: { item: Item }) {
  const { t, number } = useText();
  const phases = [
    { label: t.boundAdmission, limits: item.admission },
    { label: t.boundSubmission, limits: item.submission },
  ].filter((phase) => phase.limits);
  if (!phases.length) return null;
  const rows = [
    ["file_mib", t.boundFile],
    ["reader_mib", t.boundReader],
    ["batch_mib", t.boundVolume],
    ["batch_files", t.boundCount],
  ] as const;
  return (
    <details className="importBounds">
      <summary aria-label={t.appliedLimits + " · " + item.path}>
        {t.appliedLimits}
      </summary>
      <table aria-label={t.appliedLimits + " · " + item.path}>
        <thead>
          <tr>
            <th scope="col">{t.boundName}</th>
            {phases.map(({ label }) => (
              <th scope="col" key={label}>
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows
            .filter(([field]) =>
              phases.some(({ limits }) => limits?.[field] != null),
            )
            .map(([field, title]) => (
              <tr key={field}>
                <th scope="row">{title}</th>
                {phases.map(({ label, limits }) => {
                  const value = limits?.[field];
                  return (
                    <td key={label}>
                      {value == null
                        ? "—"
                        : number(value) +
                          (field === "batch_files" ? "" : " " + t.mib)}
                    </td>
                  );
                })}
              </tr>
            ))}
        </tbody>
      </table>
    </details>
  );
}

function Row({ item }: { item: Item }) {
  const { t, number, fileSize, transferred } = useText();
  return (
    <li className="batchName">
      <div className="row split">
        <strong>{item.path}</strong>
        <span className={"entryStatus " + item.state}>
          {item.error === "import_cancelled"
            ? t.batchStopped
            : t[stageNames[item.state]]}
        </span>
      </div>
      <small>
        {[
          item.state === "waiting" && item.received_bytes > 0
            ? transferred(item.received_bytes, item.size)
            : fileSize(item.size),
          item.version ? "v" + number(item.version) : null,
        ]
          .filter(Boolean)
          .join(" · ")}
      </small>
      <Progress data={item} />
      {item.error && (
        <small className="batchIssue">{message(t, item.error)}</small>
      )}
      <Bounds item={item} />
    </li>
  );
}

export function ImportReport({
  path,
  initial,
  close,
}: {
  path: { org_id: string; batch_id: string };
  initial: View;
  close: Close;
}) {
  const { t, number, fileSize } = useText();
  const [view, setView] = useState(initial);
  const [page, move] = useState(0);
  const limit = 25;
  const report = useLoad(
    () =>
      read(
        api.GET(endpoint, {
          params: { path, query: { view, limit, offset: page * limit } },
        }),
      ),
    [path.org_id, path.batch_id, view, page].join("/"),
  );
  const data = report.value;
  const work = useWork();
  useRefresh(
    () => {
      if (!work.busy) report.reload();
    },
    data?.outcome === "processing" ? 2500 : 8000,
  );
  async function save(format: "json" | "csv") {
    const params = { path, query: { view } };
    const blob =
      format === "csv"
        ? await read(
            api.GET(
              "/api/v1/organizations/{org_id}/imports/{batch_id}/report.csv",
              { params, parseAs: "blob" },
            ),
          )
        : await read(
            api.GET(
              "/api/v1/organizations/{org_id}/imports/{batch_id}/report.json",
              { params, parseAs: "blob" },
            ),
          );
    const link = document.createElement("a");
    link.download = "import." + format;
    link.href = URL.createObjectURL(blob);
    link.click();
    window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }
  return (
    <Modal title={t.reportTitle} panel close={close} busy={work.busy}>
      <div className="reportControls">
        <label>
          {t.batchFilter}
          <select
            value={view}
            disabled={work.busy}
            onChange={(event) => {
              const selected = Object.keys(views).find(
                (key): key is View => key === event.target.value,
              );
              if (selected) {
                setView(selected);
                move(0);
                work.clear();
              }
            }}
          >
            {Object.entries(views).map(([v, key]) => (
              <option key={v} value={v}>
                {t[key]}
              </option>
            ))}
          </select>
        </label>
        <div className="row">
          <button
            disabled={!data?.total || work.busy}
            onClick={() => work.run(() => save("csv"))}
          >
            <Download />
            CSV
          </button>
          <button
            disabled={!data?.total || work.busy}
            onClick={() => work.run(() => save("json"))}
          >
            <Download />
            JSON
          </button>
        </div>
      </div>
      <Feedback work={work} />
      {!data ? (
        <Loading state={report} />
      ) : (
        <div className="reportSummary">
          <div className="row split" role="status">
            <strong>{t[outcomes[data.outcome]]}</strong>
            <span>
              {number(data.total)}{" "}
              {data.total === 1 ? t.batchFile : t.batchFiles} ·{" "}
              {fileSize(data.size)}
            </span>
          </div>
          <p>{t.reportHint}</p>
          <ul className="reportRows">
            {data.items.map((item) => (
              <Row key={item.path} item={item} />
            ))}
          </ul>
          <Pager
            page={page}
            move={move}
            more={(page + 1) * limit < data.total}
          />
        </div>
      )}
    </Modal>
  );
}
