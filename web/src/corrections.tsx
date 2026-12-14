import { CoverageNotice } from "./coverage";
import { useRef, useState } from "react";
import { ChevronLeft, ChevronRight, History } from "lucide-react";
import { api, read, useLoad, type Model } from "./client";
import { RegionImage } from "./formats";
import { useText, type Messages } from "./i18n";
import { useRefresh } from "./knowledge";
import { Modal, Loading, type Close } from "./shared";
import "./corrections.css";

export type Reason = NonNullable<Model["Correction"]["reason"]>;
export const reasons = {
  number: "reasonNumber",
  reference: "reasonReference",
  wording: "reasonWording",
  spacing: "reasonSpacing",
} as const satisfies Record<Reason, keyof Messages>;

type Source = { org_id: string; document_id: string; version: number };
const endpoint =
  "/api/v1/organizations/{org_id}/documents/{document_id}/versions/{version}/corrections";

export function CorrectionHistory({
  path,
  title,
  disabled,
}: {
  path: Source;
  title: string;
  disabled?: boolean;
}) {
  const { t } = useText();
  const [opened, open] = useState(false);
  return (
    <>
      <button
        className="correctionButton"
        type="button"
        disabled={disabled}
        onClick={() => open(true)}
      >
        <History size={16} aria-hidden="true" />
        {t.correctionHistory}
      </button>
      {opened && (
        <Comparison path={path} title={title} close={() => open(false)} />
      )}
    </>
  );
}

function Comparison({
  path,
  title,
  close,
}: {
  path: Source;
  title: string;
  close: Close;
}) {
  const { t, date, number } = useText();
  const [offset, setOffset] = useState(0);
  const marker = useRef<HTMLSpanElement>(null);
  const state = useLoad(
    () =>
      read(
        api.GET(endpoint, { params: { path, query: { offset, limit: 1 } } }),
      ),
    JSON.stringify([path, offset]),
  );
  useRefresh(state.reload);
  const page = state.value;
  const entry = page?.items[0];
  function move(to: number) {
    setOffset(to);
    marker.current?.focus();
  }
  return (
    <Modal title={t.correctionHistory} close={close}>
      <section className="correctionDetail">
        <div className="correctionNavigation">
          <h3>
            {title} · v{number(path.version)}
          </h3>
          <div className="row">
            <button
              type="button"
              className="icon"
              aria-label={t.correctionNewer}
              disabled={!offset}
              onClick={() => move(offset - 1)}
            >
              <ChevronLeft />
            </button>
            <span ref={marker} tabIndex={-1} aria-live="polite">
              {page && page.total > 0
                ? number(offset + 1) + " / " + number(page.total)
                : "—"}
            </span>
            <button
              type="button"
              className="icon"
              aria-label={t.correctionOlder}
              disabled={!page || offset + 1 >= page.total}
              onClick={() => move(offset + 1)}
            >
              <ChevronRight />
            </button>
          </div>
        </div>
        {!page ? (
          <Loading state={state} />
        ) : !entry ? (
          <p>{t.correctionEmpty}</p>
        ) : (
          <>
            <CoverageNotice
              parts={page.logical_parts}
              pages={page.excluded_pages}
            />
            <div className="correctionMetadata">
              <div>
                <strong>
                  {entry.reason ? t[reasons[entry.reason]] : t.reasonMissing}
                </strong>
                <p>
                  {entry.author_name} ·{" "}
                  <time dateTime={entry.created}>{date(entry.created)}</time>
                </p>
              </div>
              <span>
                {t.correctionRevision} {number(entry.revision)}
              </span>
            </div>
            <section>
              <h4>
                {t.reviewOriginal} ·{" "}
                {page.logical_parts ? t.logicalPart : t.page}{" "}
                {number(entry.page)} · {t.passage} {number(entry.position)}
              </h4>
              <RegionImage
                key={entry.revision}
                orgId={path.org_id}
                doc={path.document_id}
                version={path.version}
                position={entry.position}
                correction={entry.revision}
              />
            </section>
            <div className="correctionCompare" aria-live="polite">
              <section>
                <h4>{t.correctionBefore}</h4>
                <p>{entry.before}</p>
              </section>
              <section>
                <h4>{t.correctionAfter}</h4>
                <p>{entry.after}</p>
              </section>
            </div>
          </>
        )}
      </section>
    </Modal>
  );
}
