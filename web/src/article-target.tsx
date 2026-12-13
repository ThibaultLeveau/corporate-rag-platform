import { useEffect, useRef, useState } from "react";
import type { Editor } from "@tiptap/core";
import type { Model } from "./client";
import { useText } from "./i18n";
import type { Layout } from "./article-contents";

type Block = Model["ArticleBlock"];
type Passage = Model["Passage"];
const names: Record<Block["kind"], string[]> = {
  code: ["codeBlock"],
  list: ["bulletList", "orderedList"],
  quote: ["blockquote"],
  heading: ["heading"],
  table: ["table"],
  image: ["image", "paragraph"],
  paragraph: ["paragraph"],
  rule: ["horizontalRule"],
};

export function coordinates(address: string) {
  const match = /^([A-Z]{1,3})([1-9][0-9]{0,6})$/.exec(address);
  if (!match?.[1] || !match[2]) return;
  let column = 0;
  for (const digit of match[1]) column = column * 26 + digit.charCodeAt(0) - 64;
  return { row: Number(match[2]) - 1, column: column - 1 };
}

function resolve(
  editor: Editor,
  blocks: Block[],
  target: Block,
  source: Passage,
) {
  // Match by kind and occurrence in this edition, never by title or a global DOM selector.
  const peers = blocks.filter((block) => block.kind === target.kind);
  const positions: number[] = [];
  editor.state.doc.forEach((node, offset) => {
    if (!names[target.kind].includes(node.type.name)) return;
    if (node.type.name === "paragraph") {
      const image =
        node.childCount === 1 && node.firstChild?.type.name === "image";
      if ((target.kind === "image") !== image) return;
    }
    positions.push(offset);
  });
  const position = positions[peers.indexOf(target)];
  if (position === undefined || peers.length !== positions.length) return;
  const node = editor.state.doc.nodeAt(position);
  if (target.kind === "heading" && node?.attrs.level !== target.level) return;
  const element = editor.view.nodeDOM(position);
  if (!(element instanceof HTMLElement)) return;
  if (source.location?.kind === "cell") {
    if (target.kind !== "table") return;
    const table =
      element instanceof HTMLTableElement
        ? element
        : element.querySelector("table");
    const cell = coordinates(source.location.address);
    const selected = cell && table?.rows[cell.row]?.cells[cell.column];
    if (!selected?.textContent?.includes(source.location.value)) return;
    return selected;
  }
  return element;
}

export function ArticleTarget({
  editor,
  source,
  layout,
  markdown,
}: {
  editor: Editor;
  source: Passage;
  layout?: Layout;
  markdown: string;
}) {
  const { t } = useText();
  const id = source.origin?.article_block_id;
  const target = layout?.blocks.find((block) => block.id === id);
  const [unmapped, setUnmapped] = useState(false);
  const fallback = useRef<HTMLDivElement>(null);
  const last = useRef<{ editor: Editor; id: string } | undefined>(undefined);
  useEffect(() => {
    // Permission refreshes must not scroll the reader back after a manual jump.
    if (!id || (last.current?.editor === editor && last.current.id === id))
      return;
    last.current = { editor, id };
    const element =
      layout && target && resolve(editor, layout.blocks, target, source);
    if (!element) {
      setUnmapped(true);
      return;
    }
    element.tabIndex = -1;
    element.dataset.citation = id;
    element.focus({ preventScroll: true });
    element.scrollIntoView({
      block: "center",
      inline: "nearest",
      behavior: "instant",
    });
  }, [editor, id, layout, target, source]);
  useEffect(() => {
    if (unmapped) fallback.current?.focus();
  }, [unmapped]);
  if (!unmapped) return null;
  return (
    <div ref={fallback} className="articleFallback" tabIndex={-1}>
      <p role="status">{t.articleAnchorMissing}</p>
      {target && (
        <pre>
          {Array.from(markdown).slice(target.start, target.end).join("")}
        </pre>
      )}
    </div>
  );
}
