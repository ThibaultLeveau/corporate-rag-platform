import { useState } from "react";
import { Contrast, ZoomIn, ZoomOut } from "lucide-react";
import type { Model } from "./client";
import { useText, type Messages } from "./i18n";
import "./formats.css";

type Format = Model["Upload"]["format"];
const categories = [
  "officeFormat",
  "imageFormat",
  "webFormat",
  "textFormat",
  "codeFormat",
] as const satisfies readonly (keyof Messages)[];
const groups = {
  imageFormat: ["png", "jpg", "jpeg", "webp", "tif", "tiff", "bmp"],
  officeFormat: [
    "pdf",
    "docx",
    "rtf",
    "xlsx",
    "xls",
    "pptx",
    "odt",
    "ods",
    "odp",
    "csv",
    "tsv",
  ],
  webFormat: [
    "html",
    "htm",
    "xhtml",
    "eml",
    "msg",
    "epub",
    "xml",
    "dita",
    "ditamap",
  ],
  textFormat: [
    "txt",
    "md",
    "rst",
    "adoc",
    "log",
    "json",
    "jsonl",
    "yaml",
    "yml",
    "toml",
    "ini",
  ],
  codeFormat: [
    "py",
    "js",
    "ts",
    "tsx",
    "jsx",
    "sql",
    "java",
    "sh",
    "css",
    "go",
    "rs",
    "c",
    "cpp",
    "h",
    "cs",
    "php",
    "rb",
  ],
} as const satisfies Record<(typeof categories)[number], readonly Format[]>;

export const pageFormats: ReadonlySet<string> = new Set([
  "pdf",
  ...groups.imageFormat,
]);
const supported = Object.values(groups).flat();
export const acceptFiles = supported.map((ext) => "." + ext).join(",");
export function extension(name: string) {
  const match = /\.([a-z0-9]+)$/i.exec(name)?.[1]?.toLowerCase();
  return supported.find((ext) => ext === match);
}

export function FormatList() {
  const { t } = useText();
  return (
    <details className="formats">
      <summary>{t.supportedFormats}</summary>
      <dl>
        {categories.map((id) => (
          <div key={id}>
            <dt>{t[id]}</dt>
            <dd>{groups[id].join(", ").toUpperCase()}</dd>
          </div>
        ))}
      </dl>
      <p>{t.formatAdvice}</p>
    </details>
  );
}

export const readingLabels = {
  native: "nativeText",
  article: "article",
  ocr: "ocrText",
  corrected: "reviewCorrected",
} as const satisfies Record<Model["SourceBlock"]["method"], keyof Messages>;

export function sourceLabel(
  value: Pick<Model["Passage"], "location" | "page" | "section">,
  { t, number }: ReturnType<typeof useText>,
) {
  const loc = value.location;
  if (loc?.kind === "cell")
    return [loc.sheet, t.cell + " " + loc.address].filter(Boolean).join(" · ");
  if (loc?.kind === "slide") return t.slide + " " + number(loc.number);
  if (loc?.kind === "lines")
    return loc.start === loc.end
      ? t.line + " " + number(loc.start)
      : t.lines + " " + number(loc.start) + "–" + number(loc.end);
  if (!value.page) return null;
  const page = t.page + " " + number(value.page);
  return loc?.kind === "region" && loc.corrected
    ? page + " · " + t.reviewCorrected
    : page;
}

export function CellEvidence({ value }: { value: Model["Cell"] }) {
  const { t } = useText();
  return (
    <table className="cellEvidence" aria-label={t.cell + " " + value.address}>
      <thead>
        <tr>
          {value.label && <th scope="col">{t.rowLabel}</th>}
          <th scope="col">{value.heading || t.cellValue}</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          {value.label && <th scope="row">{value.label}</th>}
          <td>{value.value}</td>
        </tr>
      </tbody>
    </table>
  );
}

export function RegionImage({
  orgId,
  doc,
  version,
  position,
  correction,
  recognition,
  adjustment,
}: {
  adjustment?: Model["ScanAdjustment"] | null | undefined;
  recognition?: string;
  orgId: string;
  correction?: number;
  doc: string;
  version: number;
  position: number;
}) {
  const { t } = useText();
  const [zoom, expand] = useState(false);
  const [adjusted, toggle] = useState(false);
  const enhanced = adjusted && !!adjustment;
  const contrast =
    adjustment && (adjustment.black !== 0 || adjustment.white !== 255);
  const [failed, error] = useState(false);
  const src =
    "/api/v1/organizations/" +
    encodeURIComponent(orgId) +
    "/documents/" +
    encodeURIComponent(doc) +
    "/versions/" +
    version +
    (recognition
      ? "/recognitions/" +
        encodeURIComponent(recognition) +
        "/pages/" +
        position +
        "/original"
      : correction === undefined
        ? "/regions/" + position
        : "/corrections/" + correction + "/region") +
    (enhanced ? "?enhanced=true" : "");
  if (failed)
    return (
      <div className="regionError">
        <p role="alert">{t.preview_failed}</p>
        <button onClick={() => error(false)}>{t.retry}</button>
        {enhanced && (
          <button
            type="button"
            className="link"
            onClick={() => {
              toggle(false);
              error(false);
            }}
          >
            {t.scanBack}
          </button>
        )}
      </div>
    );
  return (
    <div className="regionImage">
      {adjustment && (
        <div className="scanOperations" role="status" aria-label={t.scanHelp}>
          <strong>{enhanced ? t.scanAdjusted : t.reviewOriginal}</strong>
          <span>
            {adjustment.denoise
              ? contrast
                ? t.scanBoth
                : t.scanClean
              : t.scanContrast}
          </span>
        </div>
      )}
      <div
        className={"regionViewport" + (zoom ? " enlarged" : "")}
        tabIndex={zoom ? 0 : undefined}
        role="group"
        aria-label={enhanced ? t.scanAdjusted : t.reviewOriginal}
      >
        <img
          key={src}
          src={src}
          alt={enhanced ? t.scanAdjusted : t.reviewVisual}
          onError={() => error(true)}
        />
      </div>
      {adjustment && (
        <button
          type="button"
          className="link scanToggle"
          onClick={() => toggle(!adjusted)}
        >
          <Contrast />
          {enhanced ? t.scanBack : t.scanShow}
        </button>
      )}
      <button
        className="link"
        onClick={() => expand(!zoom)}
        aria-pressed={zoom}
      >
        {zoom ? <ZoomOut /> : <ZoomIn />}
        {zoom ? t.reviewReduce : t.reviewExpand}
      </button>
    </div>
  );
}
