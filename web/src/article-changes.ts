import type { Model } from "./client";

type Span = Model["DraftSpan"];

// API offsets count Unicode code points. Preserve full lines without copying
// unchanged blocks or rendering links, images or markup from either version.
export function changedLines(text: string, ranges: Span[]) {
  const points = Array.from(text);
  const starts = [0];
  points.forEach((value, i) => {
    if (value === "\n") starts.push(i + 1);
  });
  let line = 0;
  function locate(position: number) {
    while (
      line + 1 < starts.length &&
      (starts[line + 1] ?? Infinity) <= position
    )
      line++;
    return line;
  }
  const groups: { first: number; last: number; changes: Span[] }[] = [];
  for (const { start, end } of ranges) {
    const first = locate(start);
    const last = locate(end - 1);
    const previous = groups.at(-1);
    const target: (typeof groups)[number] =
      previous && previous.last === first
        ? previous
        : { first, last, changes: [] };
    if (target !== previous) groups.push(target);
    target.last = last;
    const base = starts[target.first] ?? 0;
    target.changes.push({ start: start - base, end: end - base });
  }
  return groups.map(({ first, last, changes }) => ({
    number: first + 1,
    last: last + 1,
    text: points.slice(starts[first], starts[last + 1]).join(""),
    changes,
  }));
}
