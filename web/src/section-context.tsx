import { useEffect, useRef, useState } from "react";
import { BookOpenText } from "lucide-react";
import { api, read, useLoad } from "./client";
import { sectionLabels } from "./formats";
import { useText } from "./i18n";
import { useRefresh } from "./knowledge";
import { Loading } from "./shared";

type Source = { org: string; id: string };

export function SectionContext({ org, id, text }: Source & { text: string }) {
  const { t } = useText();
  const [open, expand] = useState(false);
  return (
    <>
      {open ? <Context org={org} id={id} /> : <blockquote>{text}</blockquote>}
      <button
        type="button"
        className="link rowControl"
        aria-expanded={open}
        onClick={() => expand(!open)}
      >
        <BookOpenText size={16} aria-hidden="true" />
        {open ? t.closeSection : t.viewSection}
      </button>
    </>
  );
}

function Context({ org, id }: Source) {
  const { t, number } = useText();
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
    <div className="sectionEvidence" aria-label={t.section} role="group">
      {result.items.map((line) => {
        const active = line.block === anchor;
        // Offsets on the wire count Unicode code points, not UTF-16 code units.
        const chars = active ? Array.from(line.text) : [];
        return (
          <div
            key={line.block}
            data-role={line.role}
            aria-current={active || undefined}
          >
            <span>{number(line.block)}</span>
            <div>
              {(line.role === "footnote" || line.role === "endnote") && (
                <small>{t[sectionLabels[line.role]]}</small>
              )}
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
