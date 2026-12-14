import { useText } from "./i18n";
import "./coverage.css";

export function pageRanges(pages: number[], format: (n: number) => string) {
  const labels: string[] = [];
  for (let i = 0; i < pages.length; i++) {
    const start = pages[i];
    if (start === undefined) continue;
    let last = start;
    while (pages[i + 1] === last + 1) {
      last++;
      i++;
    }
    labels.push(
      last === start ? format(start) : format(start) + "–" + format(last),
    );
  }
  return labels.join(", ");
}

export function CoverageNotice({
  pages,
  parts,
  title,
  compact = false,
}: {
  parts?: boolean;
  pages?: number[];
  title?: string;
  compact?: boolean;
}) {
  const { t, number } = useText();
  if (!pages?.length) return null;
  return (
    <span className={compact ? "coverageShort" : "coverageNotice"}>
      {title && <b>{title}</b>}
      <span>
        {parts
          ? pages.length === 1
            ? t.excludedPart
            : t.excludedParts
          : pages.length === 1
            ? t.excludedPage
            : t.excludedPages}{" "}
        {pageRanges(pages, number)}
      </span>
      {!compact && <span>{parts ? t.partialPartLimits : t.partialLimits}</span>}
    </span>
  );
}
