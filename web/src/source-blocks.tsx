import { CoverageNotice } from "./coverage";
import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { api, read, useLoad, type Model } from "./client";
import { readingLabels, sourceLabel } from "./formats";
import { useText, type Messages } from "./i18n";
import { useRefresh } from "./knowledge";
import { Modal, Loading, type Close } from "./shared";
import "./source-blocks.css";

type Block = Model["SourceBlock"];
const kinds = {
  paragraph: "blockParagraph",
  section: "section",
  lines: "blockLines",
  cell: "cell",
  slide: "slide",
  region: "blockRegion",
} as const satisfies Record<Block["kind"], keyof Messages>;
const changes = {
  unicode_nfc: "blockUnicode",
  line_endings: "blockLinesChanged",
  soft_hyphen: "blockSoftHyphen",
  bom: "blockBom",
  trim: "blockTrim",
} as const satisfies Record<Block["transformations"][number], keyof Messages>;

function BlockText({ block }: { block: Block }) {
  const copy = useText();
  const { t, number } = copy;
  const [index, select] = useState(0);
  const mark = useRef<HTMLElement>(null);
  const part = block.parts[index];
  useEffect(() => {
    const node = mark.current;
    const container = node?.parentElement;
    if (node && container)
      container.scrollTop = Math.max(0, node.offsetTop - 12);
  }, [index]);
  if (!part) return null;
  // Offsets are Unicode code points, not UTF-16 indices.
  const text = Array.from(block.normalized);
  const proof = text.slice(part.start, part.end).join("");
  const prefix = part.body.endsWith(proof)
    ? part.body.slice(0, -proof.length).trim()
    : "";
  const label = sourceLabel(block, copy);
  return (
    <section className="blockText">
      <div className="blockSummary">
        <strong>{label ?? t[kinds[block.kind]]}</strong>
        <span>{t[readingLabels[block.method]]}</span>
      </div>
      {part.attachment && (
        <p className="blockSection">
          {part.attachment.filename} · {t.passage}{" "}
          {number(part.attachment.position)}
        </p>
      )}
      {block.section && !label?.includes(block.section) && (
        <p className="blockSection">{block.section}</p>
      )}
      <div className="blockProbe">
        <div className="row split">
          <h3>{t.blockNormalized}</h3>
          <span>
            {t.blockSpan} {number(part.start + 1)}–{number(part.end)}
          </span>
        </div>
        <div
          role="region"
          aria-label={t.blockNormalized}
          className="normalizedText"
          tabIndex={0}
        >
          {text.slice(0, part.start).join("")}
          <mark ref={mark}>{proof}</mark>
          {text.slice(part.end).join("")}
        </div>
      </div>
      {prefix && (
        <div className="blockContext">
          <span>{t.blockPrefix}</span> <strong>{prefix}</strong>
        </div>
      )}
      <div className="blockPart">
        <span aria-live="polite">
          {t.passage} {number(part.position)} · {number(part.windows)}{" "}
          {part.windows === 1 ? t.blockWindow : t.blockWindows}
        </span>
        {block.parts.length > 1 && (
          <div className="row">
            <button
              type="button"
              className="icon"
              aria-label={t.partPrevious}
              disabled={index === 0}
              onClick={() => select(index - 1)}
            >
              <ChevronLeft />
            </button>
            <button
              type="button"
              className="icon"
              aria-label={t.partNext}
              disabled={index + 1 >= block.parts.length}
              onClick={() => select(index + 1)}
            >
              <ChevronRight />
            </button>
          </div>
        )}
      </div>
      {!!block.transformations.length && (
        <>
          <div className="blockChanges">
            <h3>{t.blockTransforms}</h3>
            <ul>
              {block.transformations.map((change) => (
                <li key={change}>{t[changes[change]]}</li>
              ))}
            </ul>
          </div>
          <details>
            <summary>{t.blockOriginal}</summary>
            <pre tabIndex={0} dir="auto">
              {block.text}
            </pre>
          </details>
        </>
      )}
    </section>
  );
}

export function SourceBlocks({
  org,
  doc,
  version,
  title,
  close,
}: {
  org: string;
  doc: string;
  version: number;
  title: string;
  close: Close;
}) {
  const { t, number } = useText();
  const [index, select] = useState(0);
  const offset = Math.floor(index / 10) * 10;
  const previous = useRef<HTMLButtonElement>(null);
  const next = useRef<HTMLButtonElement>(null);
  const moving = useRef<"previous" | "next" | null>(null);
  function step(direction: "previous" | "next") {
    moving.current = direction;
    select(index + (direction === "previous" ? -1 : 1));
  }
  const path = { org_id: org, document_id: doc, version };
  const state = useLoad(
    () =>
      read(
        api.GET(
          "/api/v1/organizations/{org_id}/documents/{document_id}/versions/{version}/blocks",
          {
            params: { path, query: { offset, limit: 10 } },
          },
        ),
      ),
    JSON.stringify([org, doc, version, offset]),
  );
  useRefresh(state.reload);
  const data = state.value;
  const block = data?.items[index - offset];
  useEffect(() => {
    // Moving to a different API page temporarily replaces the navigator.
    if (!block || !moving.current) return;
    const target =
      moving.current === "previous" ? previous.current : next.current;
    const fallback =
      moving.current === "previous" ? next.current : previous.current;
    (target?.disabled ? fallback : target)?.focus();
    moving.current = null;
  }, [block]);
  return (
    <Modal title={t.sourceBlocks} close={close} panel>
      <div className="sourceBlocks">
        {!data ? (
          <Loading state={state} />
        ) : !block ? (
          <p>{t.blockLegacy}</p>
        ) : (
          <>
            <div className="blockTitle">
              <strong>{title}</strong>
              <small>v{number(version)}</small>
            </div>
            <CoverageNotice
              parts={data.logical_parts}
              pages={data.excluded_pages}
            />
            <div className="blockPager">
              <span aria-live="polite">
                {t.sourceBlock} {number(block.position)} / {number(data.total)}
              </span>
              <div className="row">
                <button
                  type="button"
                  ref={previous}
                  aria-label={t.blockPrevious}
                  disabled={index === 0}
                  onClick={() => step("previous")}
                >
                  <ChevronLeft />
                </button>
                <button
                  type="button"
                  ref={next}
                  aria-label={t.blockNext}
                  disabled={index + 1 >= data.total}
                  onClick={() => step("next")}
                >
                  <ChevronRight />
                </button>
              </div>
            </div>
            <BlockText key={block.id} block={block} />
          </>
        )}
      </div>
    </Modal>
  );
}
