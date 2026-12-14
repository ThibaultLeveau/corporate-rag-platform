import { CoverageNotice } from "./coverage";
import { useEffect, useRef, useState } from "react";
import { api, read, useLoad, type Model } from "./client";
import { useText, type Messages } from "./i18n";
import { Pager, useRefresh } from "./knowledge";
import { Loading, Modal, type Close } from "./shared";

export const statuses = {
  native: "nativeText",
  mixed: "pageMixed",
  ocr: "ocrText",
  blank: "pageBlank",
  disabled: "pageSkipped",
  unreadable: "pageUnreadable",
  failed: "pageFailed",
} as const satisfies Record<Model["PageResult"]["status"], keyof Messages>;

const limit = 10;

function Result({
  item,
  parts,
}: {
  parts: boolean;
  item: Model["PageResult"];
}) {
  const { t, number } = useText();
  const warning =
    item.layer_warning ||
    item.low_confidence ||
    ["disabled", "unreadable", "failed"].includes(item.status);
  const values = [
    t.diagPassages + " " + number(item.passages),
    t.diagChars + " " + number(item.characters),
    number(item.elapsed_ms) + " ms",
  ];
  return (
    <li>
      <strong>
        {parts ? t.logicalPart : t.page} {number(item.number)}
      </strong>
      <span className={warning ? "pageWarning" : undefined}>
        {parts && item.status === "blank"
          ? t.partBlank
          : t[statuses[item.status]]}
      </span>
      <small>{values.join(" · ")}</small>
      {item.layer_warning && (
        <small className="pageWarning">
          {item.layer_warning === "hidden" ? t.layerHidden : t.layerIncoherent}
        </small>
      )}
      {item.languages && (
        <small>
          {[
            item.automatic_language
              ? t.automaticLanguage
              : item.languages.toUpperCase(),
            item.automatic_language && item.recognized_languages.length > 0
              ? item.recognized_languages.join(", ").toUpperCase()
              : null,
            item.confidence_min !== null
              ? t.diagMin +
                " " +
                number(item.confidence_min) +
                "\u00a0/\u00a0100"
              : null,
            item.low_confidence ? t.captureLow : null,
          ]
            .filter(Boolean)
            .join(" · ")}
        </small>
      )}
      {item.reading_rotation != null && item.reading_rotation !== 0 && (
        <small>
          {t.pageRotation} · {number(item.reading_rotation)}°
        </small>
      )}
      {item.reused && <small>{t.pageResumed}</small>}
    </li>
  );
}

export function PageReport({
  org,
  doc,
  version,
  parts,
  title,
  active,
  close,
}: {
  org: string;
  doc: string;
  version: number;
  parts: boolean;
  title: string;
  active: boolean;
  close: Close;
}) {
  const { t, number } = useText();
  const [page, go] = useState(0);
  const moved = useRef(false);
  const heading = useRef<HTMLDivElement>(null);
  const state = useLoad(
    () =>
      read(
        api.GET(
          "/api/v1/organizations/{org_id}/documents/{document_id}/versions/{version}/pages",
          {
            params: {
              path: { org_id: org, document_id: doc, version },
              query: { offset: page * limit, limit },
            },
          },
        ),
      ),
    JSON.stringify([org, doc, version, page]),
  );
  useRefresh(state.reload, active ? 2000 : 8000);
  const data = state.value;
  useEffect(() => {
    if (!data || !moved.current) return;
    heading.current?.focus();
    moved.current = false;
  }, [data]);
  return (
    <Modal title={parts ? t.partReport : t.pageReport} close={close} panel>
      <div className="pageCoverage">
        <strong>
          {title} · v{number(version)}
        </strong>
        {parts && <p className="monitorHint">{t.partMeaning}</p>}
        <CoverageNotice parts={parts} pages={data?.excluded_pages} />
        {!data ? (
          <Loading state={state} />
        ) : data.total === null ? (
          <p className="monitorHint">
            {active ? t.diagWaiting : parts ? t.partNoData : t.pageNoData}
          </p>
        ) : (
          <>
            <div
              ref={heading}
              tabIndex={-1}
              className="pageCounts"
              aria-live="polite"
            >
              <span>{parts ? t.partProgress : t.pageProgress}</span>
              <strong>
                {number(data.processed)} / {number(data.total)}
              </strong>
            </div>
            {data.attention > 0 && (
              <p className="monitorHint">
                {t.pageNeedsReview} · {number(data.attention)}
              </p>
            )}
            <ol>
              {data.items.map((item) => (
                <Result parts={parts} key={item.number} item={item} />
              ))}
            </ol>
            <Pager
              page={page}
              move={(p) => {
                moved.current = true;
                go(p);
              }}
              more={(page + 1) * limit < data.processed}
            />
          </>
        )}
      </div>
    </Modal>
  );
}
