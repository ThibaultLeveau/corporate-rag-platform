import { ChevronRight } from "lucide-react";
import type { Model } from "./client";
import { useText } from "./i18n";
import { Modal, type Close } from "./shared";

function useMeasures() {
  const { t, number, fileSize } = useText();
  const count = (value: number | null) =>
    value === null ? "—" : number(value);
  const bytes = (value: number | null) =>
    value === null ? "—" : fileSize(value);
  const duration = (value: number | null) =>
    value === null ? "—" : number(value) + " ms";
  return { t, count, bytes, duration };
}

export function AttemptMetrics({
  data,
  close,
}: {
  data: Model["Diagnostic"];
  close: Close;
}) {
  const { t, duration, bytes } = useMeasures();
  return (
    <Modal title={t.metricRun} close={close}>
      <div className="attemptMetrics">
        <strong>{data.title}</strong>
        <dl className="diagnosticGrid">
          <dt>{t.metricWait}</dt>
          <dd>{duration(data.wait_ms)}</dd>
          <dt>{t.metricMemory}</dt>
          <dd>{bytes(data.peak_rss_bytes)}</dd>
        </dl>
        <p className="monitorHint">{t.metricMemoryHelp}</p>
        <h3>{t.metricIdentifier}</h3>
        <code tabIndex={0}>{data.processing_id}</code>
        <p className="monitorHint">{t.metricSupport}</p>
      </div>
    </Modal>
  );
}

function FormatRow({ data }: { data: Model["FormatMetrics"] }) {
  const { t, count, duration, bytes } = useMeasures();
  const label =
    data.format === "article" ? t.article : data.format.toUpperCase();
  return (
    <details>
      <summary className="formatSummary">
        <span>
          <ChevronRight size={16} aria-hidden="true" />
          {label}
        </span>
        <span>{count(data.versions)}</span>
        <span className={data.failed ? "metricFailure" : ""}>
          {count(data.failed)}
        </span>
        <span>{bytes(data.source_bytes)}</span>
        <span>{duration(data.processing_ms)}</span>
      </summary>
      <dl className="formatBreakdown">
        <div className="metricNarrow">
          <dt>{t.metricSize}</dt>
          <dd>{bytes(data.source_bytes)}</dd>
        </div>
        <div className="metricNarrow">
          <dt>{t.metricElapsed}</dt>
          <dd>{duration(data.processing_ms)}</dd>
        </div>
        <div>
          <dt>{t.diagRuns}</dt>
          <dd>{count(data.runs)}</dd>
        </div>
        <div>
          <dt>{t.metricWait}</dt>
          <dd>{duration(data.wait_ms)}</dd>
        </div>
        <div>
          <dt>{t.metricObserved}</dt>
          <dd>
            {count(data.measured_waits)} / {count(data.versions)}
          </dd>
        </div>
        <div>
          <dt>{t.metricMemory}</dt>
          <dd>{bytes(data.peak_rss_bytes)}</dd>
        </div>
        <div>
          <dt>{t.diagPassages}</dt>
          <dd>{count(data.passages)}</dd>
        </div>
        <div>
          <dt>{t.embeddingBytes}</dt>
          <dd>{bytes(data.input_bytes)}</dd>
        </div>
        <div>
          <dt>{t.embeddingTokens}</dt>
          <dd>{count(data.tokens)}</dd>
        </div>
        {data.token_gaps > 0 && (
          <div>
            <dt>{t.metricUnknown}</dt>
            <dd>{count(data.token_gaps)}</dd>
          </div>
        )}
      </dl>
    </details>
  );
}

export function ProcessingMetrics({
  data,
  close,
}: {
  data: Model["Queue"];
  close: Close;
}) {
  const { t, number } = useText();
  return (
    <Modal title={t.metricFormats} close={close}>
      <div className="formatMetrics">
        <strong>
          {t.metricMatched} · {number(data.total)}
        </strong>
        <p className="monitorHint">{t.metricScope}</p>
        <div className="formatSummary formatHead">
          <span>{t.metricType}</span>
          <span>{t.versions}</span>
          <span>{t.metricErrors}</span>
          <span>{t.metricSize}</span>
          <span>{t.metricElapsed}</span>
        </div>
        {data.by_format.map((row) => (
          <FormatRow key={row.format} data={row} />
        ))}
        <p className="monitorHint">{t.metricHelp}</p>
      </div>
    </Modal>
  );
}
