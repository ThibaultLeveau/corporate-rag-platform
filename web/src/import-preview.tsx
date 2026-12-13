import { useState } from "react";
import { FolderOpen } from "lucide-react";
import { api, read, useWork, type Model } from "./client";
import { useText, type Messages } from "./i18n";
import { Feedback, Modal, type Close } from "./shared";

export type Simulation = {
  plan: Model["ImportPreview"];
  decisions: Model["ImportDecision"][];
  request: string;
};

const labels = {
  copy: "batchCopy",
  publish: "import",
  replace: "batchReplace",
  skip: "skipBatch",
} as const satisfies Record<Model["ImportDecision"]["action"], keyof Messages>;

export function ImportPreview({
  path,
  simulation,
  close,
  complete,
}: {
  path: { org_id: string; batch_id: string };
  simulation: Simulation;
  close: Close;
  complete: (batch: Model["BatchDetails"]) => void;
}) {
  const { t, number, fileSize } = useText();
  const work = useWork();
  const [submitted, setSubmitted] = useState(false);
  const { plan, decisions, request } = simulation;
  const counts = [
    [t.planNew, plan.created],
    [t.planVersions, plan.versions],
    [t.planDuplicates, plan.duplicates],
    [t.batchSkipped, plan.skipped],
    [t.planRejected, plan.rejected],
    [t.planWaiting, plan.waiting],
  ] as const;
  const stale = [
    "import_changed",
    "import_limit",
    "file_limit",
    "conflict",
    "not_found",
    "forbidden",
    "upload_incomplete",
  ].includes(work.error);
  async function commit() {
    setSubmitted(true);
    complete(
      await read(
        api.POST("/api/v1/organizations/{org_id}/imports/{batch_id}/commit", {
          params: { path, header: { "Idempotency-Key": request } },
          body: { decisions, confirmation: plan.confirmation },
        }),
      ),
    );
  }
  return (
    <Modal title={t.planTitle} close={close} busy={work.busy}>
      <div className="importPlan">
        <div className="planDestination">
          <FolderOpen size={17} aria-hidden="true" />
          <strong>{plan.destination.join(" / ")}</strong>
        </div>
        <dl className="planCounts">
          {counts.map(([label, count]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{number(count)}</dd>
            </div>
          ))}
        </dl>
        <p className="planLimits">
          <strong>{fileSize(plan.size)}</strong> ·{" "}
          {number(plan.limits.batch_files)} {t.batchFiles} /{" "}
          {number(plan.limits.batch_mib)} {t.mib} {t.perBatch} ·{" "}
          {number(plan.limits.file_mib)} {t.mib} {t.perFile}
          {plan.inline_mib < plan.limits.file_mib && (
            <>
              {" "}
              · {t.otherFileLimit} {number(plan.inline_mib)} {t.mib}
            </>
          )}
        </p>
        <ul className="planItems" tabIndex={0} aria-label={t.planDecisions}>
          {plan.items.map((item) => (
            <li key={item.position}>
              <div>
                <strong>{item.path}</strong>
                <small>
                  {fileSize(item.size)}
                  {item.identical && " · " + t.sameContent}
                  {item.ocr === "likely" && " · " + t.planOcr}
                  {item.ocr === "inspect" && " · " + t.planPdf}
                </small>
              </div>
              <div>
                <span>{t[labels[item.action]]}</span>
                {item.version !== null && (
                  <small>
                    {item.title} · v{number(item.version)}
                  </small>
                )}
              </div>
            </li>
          ))}
        </ul>
        <div className="planNote">
          {t.planPrivate} {t.planUntil}
        </div>
        <Feedback work={work} />
        <div className="actions">
          <button disabled={work.busy} onClick={close}>
            {t.planBack}
          </button>
          {!stale && (
            <button
              className="primary"
              disabled={work.busy}
              onClick={() => void work.run(commit)}
            >
              {submitted && work.error
                ? t.retry
                : plan.created + plan.versions
                  ? t.sendBatch
                  : t.planSkip}
            </button>
          )}
        </div>
      </div>
    </Modal>
  );
}
