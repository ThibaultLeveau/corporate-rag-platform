import { CoverageNotice } from "./coverage";
import { useEffect, useState, useRef } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Download,
  FileText,
  Network,
  Users,
  Globe2,
  Layers,
} from "lucide-react";
import {
  api,
  Failure,
  params,
  read,
  useLoad,
  useWork,
  type Model,
  type Org,
} from "./client";
import { DitaLinks } from "./dita-links";
import { SectionContext } from "./section-context";
import { RowContext } from "./sheet-row";
import { AttachmentLink } from "./article-attachments";
import { ArticleLink } from "./articles";
import {
  CellEvidence,
  FieldEvidence,
  RegionImage,
  sourceRegion,
  MessageSource,
  sourceLabel,
  sourceLines,
  readingLabels,
} from "./formats";
import { useText } from "./i18n";
import { Feedback, Loading, Modal, type Close } from "./shared";

export type Scope = Pick<Model["Ask"], "branch_id" | "team_id">;
export function scopeKey(value: Scope) {
  return value.branch_id
    ? "b" + value.branch_id
    : value.team_id
      ? "t" + value.team_id
      : "";
}
export function scopeOf(key: string): Scope {
  return key.startsWith("b")
    ? { branch_id: key.slice(1) }
    : key.startsWith("t")
      ? { team_id: key.slice(1) }
      : {};
}
export function useRefresh(callback: Close, delay = 8000) {
  const latest = useRef(callback);
  useEffect(() => {
    latest.current = callback;
  }, [callback]);
  useEffect(() => {
    const refresh = () => {
      if (!document.hidden) latest.current();
    };
    const timer = setInterval(refresh, delay);
    window.addEventListener("focus", refresh);
    document.addEventListener("visibilitychange", refresh);
    return () => {
      clearInterval(timer);
      window.removeEventListener("focus", refresh);
      document.removeEventListener("visibilitychange", refresh);
    };
  }, [delay]);
}
export function useScopes(org: Org) {
  const access = useLoad(
    () =>
      read(
        api.GET("/api/v1/organizations/{org_id}/access", {
          params: params(org.id),
        }),
      ),
    org.id,
  );
  useRefresh(access.reload);
  const { t } = useText();
  const grants = access.value?.grants;
  const path = (id: string | null) => {
    const parts: string[] = [];
    while (id && parts.length < 100) {
      const branch = access.value?.branches.find((b) => b.id === id);
      if (!branch) break;
      parts.unshift(branch.name);
      id = branch.parent_id;
    }
    return parts.join(" / ");
  };
  const options = [
    {
      key: "",
      title: t.global,
      label: t.global,
      path: org.name,
      editable: grants?.common,
    },
    ...(access.value?.branches ?? []).map((b) => ({
      key: "b" + b.id,
      title: b.name,
      parentPath: path(b.parent_id),
      path: [org.name, path(b.id)].join(" / "),
      label: t.branch + " · " + path(b.id),
      editable: grants?.branches?.includes(b.id),
    })),
    ...(access.value?.teams ?? []).map((team) => ({
      key: "t" + team.id,
      title: team.name,
      parentPath: path(team.parent_id),
      path: [org.name, path(team.parent_id), team.name]
        .filter(Boolean)
        .join(" / "),
      label:
        t.team +
        " · " +
        team.name +
        (access.value?.teams.some(
          (other) => other.id !== team.id && team.name === other.name,
        )
          ? " — " + path(team.parent_id)
          : ""),
      editable: grants?.teams?.includes(team.id),
    })),
  ];
  return {
    access,
    options,
    editors: options
      .filter((o) => o.editable)
      .map((o) => (o.key ? o : { ...o, label: t.common })),
  };
}

export function ScopeSelect({
  items,
  value,
  change,
  publishing = false,
  disabled = false,
}: {
  items: { label: string; key: string; path?: string }[];
  value: string;
  change: (k: string) => void;
  publishing?: boolean;
  disabled?: boolean;
}) {
  const { t } = useText();
  const Icon = value.startsWith("t") ? Users : value ? Network : Globe2;
  return (
    <>
      <label className="scopeSelect">
        <Icon size={16} />
        <select
          aria-label={publishing ? t.audience : t.scope}
          value={value}
          onChange={(event) => change(event.target.value)}
          disabled={disabled}
        >
          {!items.some((o) => o.key === value) && (
            <option value={value} disabled>
              {publishing && value === "-"
                ? t.chooseImportAudience
                : t.not_found}
            </option>
          )}
          {items.map((o) => (
            <option key={o.key} value={o.key}>
              {o.label}
            </option>
          ))}
        </select>
      </label>
      {publishing && value !== "-" && (
        <small className="audiencePath">
          {items.find((o) => o.key === value)?.path}
        </small>
      )}
    </>
  );
}

export function Pager({
  page,
  move,
  more,
}: {
  page: number;
  move: (n: number) => void;
  more: boolean;
}) {
  const { t, number } = useText();
  return page || more ? (
    <div className="row split pager">
      <button
        disabled={!page}
        onClick={() => move(page - 1)}
        aria-label={t.previous}
      >
        <ChevronLeft />
      </button>
      <p>
        {t.page} {number(page + 1)}
      </p>
      <button
        disabled={!more}
        onClick={() => move(page + 1)}
        aria-label={t.next}
      >
        <ChevronRight />
      </button>
    </div>
  ) : null;
}

export function FileLink({
  restricted,
  org,
  id,
  version,
}: {
  restricted: boolean | undefined;
  org: Pick<Org, "id">;
  id: string;
  version: number;
}) {
  const { t } = useText();
  const work = useWork();
  const link = useRef<HTMLAnchorElement>(null);
  if (restricted) return <small>{t.previewOnly}</small>;
  async function download() {
    const result = await api.GET(
      "/api/v1/organizations/{org_id}/documents/{document_id}/versions/{version}/file",
      {
        params: {
          path: { org_id: org.id, document_id: id, version },
          query: { original: true },
        },
        parseAs: "blob",
      },
    );
    const blob = await read(Promise.resolve(result));
    const header = result.response.headers.get("content-disposition");
    const filename = header?.split("filename*=UTF-8''")[1];
    if (!link.current) return;
    if (!filename) throw new Failure("unavailable");
    const save = document.createElement("a");
    save.download = decodeURIComponent(filename);
    save.href = URL.createObjectURL(blob);
    save.click();
    window.setTimeout(() => URL.revokeObjectURL(save.href), 1000);
  }
  return (
    <>
      <a
        ref={link}
        className="fileLink"
        aria-busy={work.busy}
        onClick={(event) => {
          event.preventDefault();
          void work.run(download);
        }}
        download
        href={
          "/api/v1/organizations/" +
          org.id +
          "/documents/" +
          id +
          "/versions/" +
          version +
          "/file?original=true"
        }
      >
        <Download size={16} />
        {t.download}
      </a>
      <Feedback work={work} />
    </>
  );
}

export function Source({
  org,
  id,
  scope,
  close,
}: {
  org: Org;
  id: string;
  scope: Model["Selection"];
  close: Close;
}) {
  const { t, number, date } = useText();
  const state = useLoad(
    () =>
      read(
        api.GET("/api/v1/organizations/{org_id}/citations/{passage_id}", {
          params: { path: { org_id: org.id, passage_id: id } },
        }),
      ),
    id,
  );
  useRefresh(state.reload);
  const source = state.value;
  return (
    <Modal title={t.source} close={close} panel>
      {source ? (
        <>
          <div className="sourceDoc">
            <FileText />
            <div>
              <h3>{source.title}</h3>
              {source.servicenow && (
                <p>
                  ServiceNow · {source.servicenow.number} · v
                  {source.servicenow.revision} ·{" "}
                  {source.servicenow.language.toUpperCase()}
                  <br />
                  {t.snSynced} · {date(source.servicenow.synced)}
                  <br />
                  <a
                    href={source.servicenow.url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    {t.snOpen}
                  </a>
                  {source.servicenow.related_url && (
                    <>
                      <br />
                      <a
                        href={source.servicenow.related_url}
                        target="_blank"
                        rel="noreferrer"
                      >
                        {t.snRelated}
                      </a>
                    </>
                  )}
                </p>
              )}
              <small>
                {t.version} {number(source.version)}
                {source.origin &&
                  " · " + t[readingLabels[source.origin.method]]}
              </small>
            </div>
          </div>
          <CoverageNotice
            parts={source.logical_parts}
            pages={source.excluded_pages}
          />
          <Passage value={source} orgId={org.id} illustrated />
          {source.article && (
            <ArticleLink
              org={org}
              citation={source}
              id={source.document_id}
              version={source.version}
            />
          )}
          {!source.origin?.attachment && (
            <FileLink
              restricted={source.preview_only}
              org={org}
              id={source.document_id}
              version={source.version}
            />
          )}
          {source.location?.kind === "section" &&
            source.location.dita &&
            !source.origin?.attachment && (
              <DitaLinks
                key={JSON.stringify([id, scope])}
                org={org.id}
                source={id}
                scope={scope}
              />
            )}
          <button className="returnSource" onClick={close}>
            <ChevronLeft />
            {t.back}
          </button>
        </>
      ) : (
        <Loading state={state} />
      )}
    </Modal>
  );
}

export function Passage({
  value,
  orgId,
  illustrated = false,
}: {
  value: Model["Passage"];
  orgId?: string;
  illustrated?: boolean;
}) {
  const [shown, show] = useState(illustrated);
  const copy = useText();
  const { t } = copy;
  const label = sourceLabel(value, copy, { separateLines: true });
  const lines =
    value.location?.kind === "section" ? value.location.lines : null;
  const region = sourceRegion(value.location);
  return (
    <div className="passage">
      {value.origin?.attachment && orgId && (
        <AttachmentLink source={value} org={orgId} />
      )}
      {value.location?.mail && <MessageSource mail={value.location.mail} />}
      <strong>
        {label ??
          (value.section ? t.section + " · " + value.section : t.original)}
        {lines && (
          <>
            {" "}
            · <span className="sourceRange">{sourceLines(lines, copy)}</span>
          </>
        )}
      </strong>
      {region?.field ? (
        <FieldEvidence value={region.field} />
      ) : value.location?.kind === "cell" ? (
        orgId &&
        (!value.article ||
          value.origin?.article_block_id ||
          value.origin?.attachment) ? (
          <RowContext
            key={value.id}
            id={value.id}
            org={orgId}
            value={value.location}
          />
        ) : (
          <CellEvidence value={value.location} />
        )
      ) : value.location?.kind === "section" && orgId && value.origin ? (
        <SectionContext
          kind={
            value.location.program
              ? "program"
              : value.location.role === "event"
                ? "event"
                : "section"
          }
          key={value.id}
          id={value.id}
          org={orgId}
          text={value.body}
        />
      ) : (
        <blockquote>{value.body}</blockquote>
      )}
      {orgId &&
        value.position &&
        !value.preview_only &&
        value.origin?.attachment?.downloadable !== false &&
        region &&
        (shown ? (
          <RegionImage
            key={value.id}
            region={region}
            adjustment={region.adjustment}
            orgId={orgId}
            doc={value.document_id}
            version={value.version}
            position={value.position}
          />
        ) : (
          <button className="link" onClick={() => show(true)}>
            {t.captureZoom}
          </button>
        ))}
    </div>
  );
}

export function EmbeddingSettings() {
  const { t } = useText();
  const state = useLoad(() => read(api.GET("/api/v1/embeddings")), "platform");
  const work = useWork();
  const [selected, select] = useState("");
  const config = state.value;
  if (!config) return <Loading state={state} />;
  return (
    <section className="box padded">
      <h2>
        <Layers />
        {t.embeddings}
      </h2>
      <p>{t.embeddingHelp}</p>
      {config.models.length ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void work.run(async () => {
              state.setValue(
                await read(
                  api.PUT("/api/v1/embeddings", { body: { model: selected } }),
                ),
              );
              work.setNotice("saved");
            });
          }}
        >
          <select
            aria-label={t.embeddings}
            disabled={config.indexed}
            value={selected || config.model || ""}
            onChange={(e) => select(e.target.value)}
          >
            <option disabled value="">
              {t.selectModel}
            </option>
            {config.models.map((model) => (
              <option key={model}>{model}</option>
            ))}
          </select>
          {config.indexed ? (
            <p>{t.reindex_required}</p>
          ) : (
            <div className="actions">
              <Feedback work={work} />
              <button
                type="submit"
                disabled={!selected || selected === config.model || work.busy}
              >
                {t.save}
              </button>
            </div>
          )}
        </form>
      ) : (
        <p>{t.embedding_missing}</p>
      )}
    </section>
  );
}
export function useTerm() {
  const [filter, type] = useState("");
  const [title, apply] = useState("");
  const [page, move] = useState(0);
  useEffect(() => {
    if (filter.trim() === title) return;
    const timer = setTimeout(() => {
      apply(filter.trim());
      move(0);
    }, 225);
    return () => clearTimeout(timer);
  }, [filter, title]);
  return { filter, type, title, page, move };
}
