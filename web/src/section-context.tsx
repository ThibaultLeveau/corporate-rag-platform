import { useEffect, useRef, useState } from "react";
import { BookOpenText } from "lucide-react";
import { api, read, useLoad } from "./client";
import { sectionLabels, sourceLines } from "./formats";
import { useText } from "./i18n";
import { useRefresh } from "./knowledge";
import { Loading } from "./shared";

type Source = { org: string; id: string };

export function SectionContext({
  org,
  id,
  text,
  kind,
}: Source & { text: string; kind: "program" | "event" | "section" }) {
  const { t } = useText();
  const [open, expand] = useState(false);
  return (
    <>
      {open ? (
        <Context org={org} id={id} />
      ) : (
        <blockquote className={kind === "program" ? "codeSnippet" : undefined}>
          {text}
        </blockquote>
      )}
      <button
        type="button"
        className="link rowControl"
        aria-expanded={open}
        onClick={() => expand(!open)}
      >
        <BookOpenText size={16} aria-hidden="true" />
        {open
          ? t.closeSection
          : kind === "program"
            ? t.viewCode
            : kind === "event"
              ? t.viewEvent
              : t.viewSection}
      </button>
    </>
  );
}

function Context({ org, id }: Source) {
  const language = useText();
  const { t, number } = language;
  const state = useLoad(
    () =>
      read(
        api.GET(
          "/api/v1/organizations/{org_id}/citations/{passage_id}/section",
          {
            params: { path: { org_id: org, passage_id: id } },
          },
        ),
      ),
    org + "/" + id,
  );
  useRefresh(state.reload);
  const result = state.value;
  const target = useRef<HTMLElement>(null);
  const anchor = result?.anchor.block;
  useEffect(() => {
    target.current?.focus({ preventScroll: true });
    target.current?.scrollIntoView({ block: "nearest" });
  }, [anchor]);
  if (!result) return <Loading state={state} />;
  return (
    <div
      className="sectionEvidence"
      data-program={result.anchor.program || undefined}
      aria-label={
        result.anchor.program
          ? t.codeFormat
          : result.anchor.role === "event"
            ? t.logEvent
            : t.section
      }
      role="group"
    >
      {result.items.map((line) => {
        const active = line.block === anchor;
        const detail = [
          line.element?.at(-1),
          line.lines && sourceLines(line.lines, language),
          (line.role === "footnote" ||
            line.role === "endnote" ||
            line.role === "quote" ||
            line.role === "code") &&
            t[sectionLabels[line.role]],
        ]
          .filter(Boolean)
          .join(" · ");
        // Offsets on the wire count Unicode code points, not UTF-16 code units.
        const chars = active ? Array.from(line.text) : [];
        return (
          <div
            key={line.block}
            data-role={line.role}
            aria-current={active || undefined}
          >
            {!result.anchor.program && <span>{number(line.block)}</span>}
            <div>
              {detail && <small>{detail}</small>}
              {line.role === "list" && <span aria-hidden="true">• </span>}
              {active ? (
                <>
                  {chars.slice(0, result.start).join("")}
                  <mark tabIndex={-1} ref={target}>
                    {chars.slice(result.start, result.end).join("")}
                  </mark>
                  {chars.slice(result.end).join("")}
                </>
              ) : (
                line.text
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
