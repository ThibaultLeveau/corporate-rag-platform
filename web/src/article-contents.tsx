import { useState } from "react";
import type { Editor } from "@tiptap/core";
import { ChevronDown, ListTree } from "lucide-react";
import type { Model } from "./client";
import { useText } from "./i18n";

export type Layout = Model["ArticleStructure"] | null;

type Heading = { title: string; position: number; level: number };

function headings(editor: Editor) {
  const result: Heading[] = [];
  editor.state.doc.forEach((node, position) => {
    if (node.type.name === "heading" && typeof node.attrs.level === "number") {
      result.push({
        title: node.textContent.trim(),
        position,
        level: node.attrs.level,
      });
    }
  });
  return result;
}

export function ArticleContents({
  editor,
  layout,
}: {
  editor: Editor;
  layout?: Layout;
}) {
  const { t, number } = useText();
  const [expanded, toggle] = useState(false);
  const [active, select] = useState<number>();
  const entries = headings(editor);
  const refs = layout?.blocks.filter((block) => block.kind === "heading");
  const mapped =
    refs?.length === entries.length &&
    entries.every((item, i) => refs[i]?.level === item.level);
  if (!entries.some((item) => item.title)) return null;
  const depth = entries.reduce((first, item) => Math.min(first, item.level), 6);
  function jump(heading: Heading) {
    const target = editor.view.nodeDOM(heading.position);
    if (!(target instanceof HTMLElement)) return;
    select(heading.position);
    toggle(false);
    target.tabIndex = -1;
    target.focus({ preventScroll: true });
    target.scrollIntoView({ block: "start", behavior: "instant" });
  }
  return (
    <nav className="articleContents" aria-label={t.articleContents}>
      <strong>{t.articleContents}</strong>
      <button
        className="contentsToggle"
        aria-expanded={expanded}
        onClick={() => toggle(!expanded)}
      >
        <ListTree />
        {t.articleContents}
        <ChevronDown />
      </button>
      <ol className={expanded ? "expanded" : ""}>
        {entries.map((heading, i) => {
          if (!heading.title) return null;
          const id = mapped ? refs?.[i]?.id : undefined;
          return (
            <li key={id ?? heading.position}>
              <button
                data-block={id}
                className={heading.level > depth ? "subheading" : ""}
                aria-current={
                  active === heading.position ? "location" : undefined
                }
                onClick={() => jump(heading)}
              >
                <span>{number(i + 1)}</span>
                {heading.title}
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
