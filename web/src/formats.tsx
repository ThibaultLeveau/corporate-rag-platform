import { useLayoutEffect, useRef, useState } from "react";
import { Contrast, ZoomIn, ZoomOut } from "lucide-react";
import type { Model } from "./client";
import { documentFormats } from "./contract";
import { Modal } from "./shared";
import { message, useText, type Messages } from "./i18n";
import "./formats.css";

type Format = Model["Upload"]["format"];
const names = {
  office: "officeFormat",
  image: "imageFormat",
  diagram: "diagramFormat",
  web: "webFormat",
  text: "textFormat",
  code: "codeFormat",
} as const satisfies Record<Model["FormatRule"]["group"], keyof Messages>;
const rules: readonly Model["FormatRule"][] = documentFormats;
const supported = rules.flatMap((rule) => rule.extensions);
export function wordParts(format: string | undefined) {
  return (
    format === "docx" ||
    format === "odt" ||
    format === "rtf" ||
    format === "doc" ||
    format === "pages"
  );
}

export const pageFormats: ReadonlySet<string> = new Set(
  rules
    .filter(
      (rule) =>
        rule.supports_ocr && rule.adapter !== "mail" && rule.adapter !== "msg",
    )
    .flatMap((rule) => rule.extensions),
);
export const acceptFiles = supported.map((ext) => "." + ext).join(",");
export function extension(name: string) {
  const match = /\.([a-z0-9]+)$/i.exec(name)?.[1]?.toLowerCase();
  return supported.find((ext) => ext === match);
}

type Policy = Model["IngestionCapabilities"];

export function selectionError(file: File, policy: Policy) {
  const match = extension(file.name);
  if (!match)
    return policy.refused.includes(
      file.name.split(".").at(-1)?.toLowerCase() ?? "",
    )
      ? "macros_refused"
      : "unsupported_format";
  const entry = policy.formats.find((item) =>
    item.rule.extensions.includes(match),
  );
  if (!entry) return "unsupported_format";
  if (!entry.available)
    return entry.reason === "ocr_disabled"
      ? "formatNoCapture"
      : (entry.reason ?? "dependency_missing");
  if (!file.size) return "invalid_file";
  if (file.size > entry.direct_mib * 1024 ** 2) return "file_limit";
}

export function OriginalPolicy({
  restricted,
  change,
  batch = false,
  disabled,
}: {
  restricted: boolean;
  change: (value: boolean) => void;
  batch?: boolean;
  disabled: boolean;
}) {
  const { t } = useText();
  return (
    <div className="originalPolicy">
      <label className="check">
        <input
          type="checkbox"
          checked={restricted}
          disabled={disabled}
          onChange={(event) => change(event.target.checked)}
        />
        {batch ? t.batchPreviewOnly : t.previewOnly}
      </label>
      <small aria-live="polite">
        {restricted
          ? t.previewHint + " " + t.previewKeep
          : batch
            ? t.previewException
            : t.attachmentWarning}
      </small>
    </div>
  );
}

export function FormatList({ policy, file }: { policy: Policy; file?: File }) {
  const { t } = useText();
  const [inspect, open] = useState(false);
  return (
    <details className="formats">
      <summary>{t.supportedFormats}</summary>
      <dl>
        {Object.entries(names).map(([group, id]) => {
          const list = policy.formats
            .filter((item) => item.available && item.rule.group === group)
            .flatMap((item) => item.rule.extensions);
          return list.length ? (
            <div key={id}>
              <dt>{t[id]}</dt>
              <dd>{list.join(", ").toUpperCase()}</dd>
            </div>
          ) : null;
        })}
      </dl>
      {!file && <p>{t.formatAdvice}</p>}
      <button
        type="button"
        className="link checkFormat"
        onClick={() => open(true)}
      >
        {t.formatCheck}
      </button>
      {inspect && (
        <FormatSheet
          policy={policy}
          initial={extension(file?.name ?? "") ?? "pdf"}
          close={() => open(false)}
        />
      )}
    </details>
  );
}

function FormatSheet({
  policy,
  initial,
  close,
}: {
  policy: Policy;
  initial: Format;
  close: () => void;
}) {
  const { lang, t, number } = useText();
  const [selected, choose] = useState<string>(initial);
  const match = policy.formats.find((item) =>
    item.rule.extensions.some((ext) => ext === selected),
  );
  const options = [
    ...policy.formats.flatMap((item) => item.rule.extensions),
    ...policy.archive_rules.flatMap((rule) => rule.extensions),
  ].sort();
  const archive = policy.archive_rules.find((rule) =>
    rule.extensions.includes(selected),
  );
  const rule = match?.rule;
  return (
    <Modal title={t.formatCheck} close={close}>
      <div className="formatSheet">
        <label>
          {t.formatSelect}
          <select value={selected} onChange={(e) => choose(e.target.value)}>
            {options.map((ext) => (
              <option key={ext} value={ext}>
                {ext.toUpperCase()}
              </option>
            ))}
          </select>
        </label>
        {archive && (
          <>
            {!policy.archives.includes(selected) && (
              <p role="status" className="formatWarning">
                {t.dependency_missing}
              </p>
            )}
            <dl>
              <div>
                <dt>{t.formatRead}</dt>
                <dd>{archive.included[lang]}</dd>
              </div>
              <div>
                <dt>{t.formatExcluded}</dt>
                <dd>{archive.excluded[lang]}</dd>
              </div>
              <div>
                <dt>{t.formatPointer}</dt>
                <dd>{archive.citation[lang]}</dd>
              </div>
              <div>
                <dt>{t.importCenter}</dt>
                <dd>
                  {number(policy.archive_mib)} {t.mib} ·{" "}
                  {number(policy.limits.batch_mib)} {t.mib} {t.expandedLimit}
                </dd>
              </div>
              <div>
                <dt>{t.formatMulti}</dt>
                <dd>
                  {number(policy.limits.batch_files)}{" "}
                  {policy.limits.batch_files === 1 ? t.batchFile : t.batchFiles}
                </dd>
              </div>
            </dl>
            <p>{t.separateArchive}</p>
          </>
        )}
        {match && rule && (
          <>
            {match.reason && (
              <p role="status" className="formatWarning">
                {match.reason === "ocr_disabled"
                  ? t.formatNoCapture
                  : t[match.reason]}
              </p>
            )}
            <dl>
              <div>
                <dt>{t.formatRead}</dt>
                <dd>{rule.included[lang]}</dd>
              </div>
              <div>
                <dt>{t.formatExcluded}</dt>
                <dd>{rule.excluded[lang]}</dd>
              </div>
              <div>
                <dt>{t.formatPointer}</dt>
                <dd>{rule.citation[lang]}</dd>
              </div>
              {rule.supports_ocr && match.ocr && (
                <div>
                  <dt>{t.formatOCR}</dt>
                  <dd>
                    {policy.ocr_languages.join(" + ").toUpperCase()} ·{" "}
                    {number(policy.ocr_page_limit)}{" "}
                    {wordParts(selected) ? t.formatPictures : t.formatPages}
                  </dd>
                </div>
              )}
              {rule.supports_ocr && rule.adapter !== "image" && !match.ocr && (
                <div>
                  <dt>{t.formatOCR}</dt>
                  <dd>{t.formatNative}</dd>
                </div>
              )}
              <div>
                <dt>{t.formatSingle}</dt>
                <dd>
                  {number(match.direct_mib)} {t.mib}
                </dd>
              </div>
              <div>
                <dt>{t.formatMulti}</dt>
                <dd>
                  {number(match.file_mib)} {t.mib}
                </dd>
              </div>
            </dl>
            <p>{t.formatSafe}</p>
            <p>{t.macros_refused}</p>
          </>
        )}
      </div>
    </Modal>
  );
}

export const readingLabels = {
  native: "nativeText",
  article: "article",
  ocr: "ocrText",
  corrected: "reviewCorrected",
} as const satisfies Record<Model["SourceBlock"]["method"], keyof Messages>;

export const sectionLabels = {
  heading: "sourceHeading",
  paragraph: "sourceParagraph",
  list: "sourceItem",
  footnote: "sourceFootnote",
  endnote: "sourceEndnote",
  quote: "sourceQuote",
  code: "sourceCode",
  event: "logEvent",
} as const satisfies Record<Model["Section"]["role"], keyof Messages>;

export function sourceRegion(
  location: Model["Passage"]["location"] | undefined,
) {
  if (location?.kind === "region") return location;
  return location?.kind === "cell" ? location.region : undefined;
}

export function sourceLines(
  lines: Model["Lines"],
  { t, number }: ReturnType<typeof useText>,
) {
  return lines.start === lines.end
    ? t.line + " " + number(lines.start)
    : t.lines + " " + number(lines.start) + "–" + number(lines.end);
}

function partLabel(
  mail: Model["MailOrigin"],
  { t, number }: ReturnType<typeof useText>,
) {
  const file = mail.attachment;
  return [
    t.mailMessage + " " + number(mail.message),
    file
      ? t.mailFile + " " + number(file.number)
      : mail.part === "body"
        ? t.mailBody
        : t.mailHeader,
    file?.name,
  ]
    .filter(Boolean)
    .join(" · ");
}

export function MessageSource({ mail }: { mail: Model["MailOrigin"] }) {
  const copy = useText();
  const { t, number, utc, date } = copy;
  const sent = mail.sent;
  return (
    <section className="messageSource" aria-label={t.mailSource}>
      <b>{partLabel(mail, copy)}</b>
      {mail.subject && <span>{mail.subject}</span>}
      {mail.author && (
        <span>
          {t.mailAuthor} · <bdi>{mail.author}</bdi>
        </span>
      )}
      {sent && (
        <time dateTime={sent}>
          {/[+-]\d\d:\d\d$|Z$/.test(sent)
            ? utc(sent)
            : date(sent) + " · " + t.mailZoneMissing}
        </time>
      )}
      {mail.skipped?.length ? (
        <details>
          <summary>
            {t.mailSkipped} ({number(mail.skipped.length)})
          </summary>
          <ul>
            {mail.skipped.map((item) => (
              <li key={item.number}>
                {t.mailFile} {number(item.number)} · {message(t, item.reason)}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </section>
  );
}

export function sourceLabel(
  value: Pick<Model["Passage"], "location" | "page" | "section">,
  language: ReturnType<typeof useText>,
  { separateLines = false } = {},
) {
  const label = innerLabel(value, language, { separateLines });
  const mail = value.location?.mail;
  if (!mail || separateLines) return label;
  return [
    partLabel(mail, language),
    label,
    mail.skipped?.length ? language.t.mailSkipped : undefined,
  ]
    .filter(Boolean)
    .join(" · ");
}

function innerLabel(
  value: Pick<Model["Passage"], "location" | "page" | "section">,
  language: ReturnType<typeof useText>,
  { separateLines = false } = {},
) {
  const { t, number } = language;
  const loc = value.location;
  if (loc?.kind === "cell" && loc.region && value.page)
    return [
      t.page + " " + number(value.page),
      loc.region.page_label
        ? t.pageLabel + " " + loc.region.page_label
        : undefined,
      loc.table ? t.pdfTable + " " + loc.table : undefined,
      t.cell + " " + loc.address,
      loc.region.corrected ? t.reviewCorrected : undefined,
    ]
      .filter(Boolean)
      .join(" · ");
  if (loc?.kind === "region" && loc.illustration)
    return [
      value.section,
      t.illustration + " " + number(loc.illustration),
      value.page ? t.logicalPart + " " + number(value.page) : undefined,
      loc.corrected ? t.reviewCorrected : undefined,
    ]
      .filter(Boolean)
      .join(" · ");
  if (loc?.kind === "section") {
    if (loc.dita)
      return [
        loc.path.join(" › "),
        loc.dita.map
          ? t.ditaMap
          : [t.ditaTopic, loc.dita.topic].filter(Boolean).join(" "),
        loc.dita.id ? "#" + loc.dita.id : undefined,
        loc.dita.step && t.ditaStep + " " + number(loc.dita.step),
        !separateLines && loc.lines && sourceLines(loc.lines, language),
      ]
        .filter(Boolean)
        .join(" · ");
    if (loc.element)
      return [
        loc.path.join(" › "),
        "/" + loc.element.join("/"),
        !separateLines && loc.lines && sourceLines(loc.lines, language),
      ]
        .filter(Boolean)
        .join(" · ");
    if (loc.program)
      return [
        loc.program.toUpperCase(),
        loc.path[0] || t.codeFormat,
        !separateLines && loc.lines && sourceLines(loc.lines, language),
      ]
        .filter(Boolean)
        .join(" · ");
    if (loc.role === "event")
      return [
        t.logEvent + "\u00a0" + number(loc.block),
        !separateLines && loc.lines && sourceLines(loc.lines, language),
      ]
        .filter(Boolean)
        .join(" · ");
    if (loc.data)
      return [
        loc.data.record && t.dataRecord + "\u00a0" + number(loc.data.record),
        t.dataPath + " " + (loc.data.pointer || t.dataRoot),
        !separateLines && loc.lines && sourceLines(loc.lines, language),
      ]
        .filter(Boolean)
        .join(" · ");
    return [
      loc.chapter && t.bookChapter + " " + number(loc.chapter),
      loc.path.join(" › "),
      t[sectionLabels[loc.role]] +
        " · " +
        t.slideBlock +
        "\u00a0" +
        number(loc.block),
      !separateLines && loc.lines && sourceLines(loc.lines, language),
    ]
      .filter(Boolean)
      .join(" · ");
  }
  if (
    loc?.kind === "cell" ||
    loc?.kind === "slide" ||
    (loc?.kind === "region" && loc.slide)
  ) {
    const slide = loc.kind === "slide" ? loc.number : loc.slide;
    return [
      slide ? t.slide + " " + number(slide) : undefined,
      loc.block ? t.slideBlock + " " + number(loc.block) : undefined,
      loc.kind === "region" && loc.corrected ? t.reviewCorrected : undefined,
      ...(loc.kind === "cell"
        ? [
            loc.chapter && t.bookChapter + " " + number(loc.chapter),
            loc.sheet ?? (!slide && loc.table ? value.section : null),
            loc.table,
            t.cell + " " + loc.address,
            loc.lines && sourceLines(loc.lines, language),
          ]
        : []),
    ]
      .filter(Boolean)
      .join(" · ");
  }
  if (loc?.kind === "lines") return sourceLines(loc, language);
  if (!value.page) return null;
  const page = t.page + " " + number(value.page);
  if (loc?.kind !== "region") return page;
  return [
    page,
    loc.page_label ? t.pageLabel + " " + loc.page_label : undefined,
    loc.shape ? t.diagramShape + " " + loc.shape : undefined,
    loc.field ? t.pdfField : undefined,
    loc.grid ? t.pdfTable + " " + number(loc.grid.table) : undefined,
    loc.grid ? t.cell + " " + loc.grid.address : undefined,
    loc.column ? t.sourceColumn + " " + number(loc.column) : undefined,
    loc.corrected ? t.reviewCorrected : undefined,
  ]
    .filter(Boolean)
    .join(" · ");
}

export function FieldEvidence({ value }: { value: Model["FormField"] }) {
  const { t } = useText();
  return (
    <table className="cellEvidence" aria-label={t.pdfField}>
      <thead>
        <tr>
          <th scope="col">{t.fieldCaption}</th>
          <th scope="col">{t.cellValue}</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <th scope="row">{value.label}</th>
          <td>
            {value.checked == null
              ? value.value
              : value.checked
                ? t.fieldChecked
                : t.fieldUnchecked}
          </td>
        </tr>
      </tbody>
    </table>
  );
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
  region,
}: {
  region?: Model["Region"];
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
  const viewport = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const box = viewport.current;
    const image = box?.querySelector("img");
    if (!region?.diagram || !box || !image || failed) return;
    // A wide diagram can put the cited decision offscreen at native size.
    const center = () => {
      const frame = box.getBoundingClientRect();
      const picture = image.getBoundingClientRect();
      if (!picture.width || !picture.height) return;
      box.scrollBy({
        left:
          picture.left -
          frame.left +
          (picture.width * (region.left + region.right)) / 2 -
          frame.width / 2,
        top:
          picture.top -
          frame.top +
          (picture.height * (region.top + region.bottom)) / 2 -
          frame.height / 2,
        behavior: "instant",
      });
    };
    const observer = new ResizeObserver(center);
    observer.observe(image);
    observer.observe(box);
    center();
    return () => observer.disconnect();
  }, [region, zoom, failed, src]);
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
        ref={viewport}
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
