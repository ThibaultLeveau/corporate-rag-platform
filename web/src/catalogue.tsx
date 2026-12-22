import { useState } from "react";
import { SlidersHorizontal, X } from "lucide-react";
import {
  api,
  params,
  read,
  useLoad,
  useWork,
  type Model,
  type Org,
} from "./client";
import type { paths } from "./contract";
import { useText } from "./i18n";
import { scopeKey, scopeOf, useRefresh } from "./knowledge";
import { extension } from "./formats";
import { Feedback, Loading, Modal, type Close } from "./shared";
import type { Option } from "./folders";
import "./catalogue.css";

export type Query = NonNullable<
  paths["/api/v1/organizations/{org_id}/documents"]["get"]["parameters"]["query"]
>;
type Facet =
  paths["/api/v1/organizations/{org_id}/library/facets"]["get"]["parameters"]["query"]["facet"];
export type Criteria = Pick<
  Query,
  | "audience_root_id"
  | "author_id"
  | "steward_id"
  | "provenance"
  | "tag"
  | "language"
  | "file_type"
  | "date_from"
  | "date_to"
  | "due"
>;
export type View = "recent" | "attention" | "due" | "all";

function useOptions<T>(
  key: string,
  load: (offset: number) => Promise<{ total: number; items: T[] }>,
) {
  const [cap, more] = useState(100);
  const state = useLoad(
    async () => {
      const items: T[] = [];
      for (;;) {
        const next = await load(items.length);
        items.push(...next.items);
        if (!next.items.length || items.length >= Math.min(next.total, cap))
          return { items, total: next.total };
      }
    },
    JSON.stringify([key, cap]),
  );
  useRefresh(state.reload);
  return { ...state, more: () => more((n) => n + 100) };
}

type PickerProps = {
  label: string;
  value?: string | null;
  change: (value: string | undefined) => void;
};

function Picker({
  state,
  label,
  value,
  change,
}: PickerProps & {
  state: ReturnType<typeof useOptions<Model["FacetValue"]>>;
}) {
  const { t, number } = useText();
  const data = state.value;
  return (
    <div className="criterion">
      <label>
        {label}
        <select
          aria-label={label}
          value={value ?? ""}
          onChange={(e) => change(e.target.value || undefined)}
        >
          <option value="">{t.catalogueAny}</option>
          {value && !data?.items.some((o) => o.value === value) && (
            <option disabled value={value}>
              {data ? t.noMatch : t.loading}
            </option>
          )}
          {data?.items.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
              {o.count > 0 ? " · " + number(o.count) : ""}
            </option>
          ))}
        </select>
      </label>
      {data && data.total > data.items.length && (
        <button className="link" type="button" onClick={state.more}>
          {t.catalogueMore} · {label}
        </button>
      )}
      {state.error && <Loading state={state} />}
    </div>
  );
}

function FacetPicker({
  org,
  facet,
  query,
  ...picker
}: PickerProps & { org: Org; facet: Facet; query: Query }) {
  const { t } = useText();
  const state = useOptions(
    JSON.stringify([org.id, query, facet, t.article]),
    async (offset) => {
      const result = await read(
        api.GET("/api/v1/organizations/{org_id}/library/facets", {
          params: {
            ...params(org.id),
            query: { ...query, facet, offset, limit: 100 },
          },
        }),
      );
      return {
        ...result,
        items: result.items.map((o) =>
          facet === "file_type"
            ? {
                ...o,
                label:
                  o.value === "article" ? t.article : o.value.toUpperCase(),
              }
            : o,
        ),
      };
    },
  );
  return <Picker {...picker} state={state} />;
}

function AudiencePicker({
  org,
  scope,
  options,
  ...picker
}: PickerProps & { org: Org; scope: string; options: Option[] }) {
  const { t } = useText();
  const state = useOptions(
    JSON.stringify([org.id, scope, options, t.commonOnly]),
    async (offset) => {
      const results = await read(
        api.GET("/api/v1/organizations/{org_id}/folders", {
          params: {
            ...params(org.id),
            query: { ...scopeOf(scope), roots: true, offset, limit: 100 },
          },
        }),
      );
      return {
        ...results,
        items: results.items.map((node) => ({
          value: node.id,
          label: scopeKey(node)
            ? (options.find((o) => o.key === scopeKey(node))?.label ??
              t.not_found)
            : t.commonOnly,
          count: 0,
        })),
      };
    },
  );
  return <Picker {...picker} state={state} />;
}

type FilterProps = {
  org: Org;
  options: Option[];
  scope: string;
  query: Query;
  criteria: Criteria;
  change: (next: Criteria) => void;
  canReview: boolean;
};

function FilterPanel({
  org,
  options,
  scope,
  query,
  criteria,
  change,
  canReview,
  close,
}: FilterProps & { close: Close }) {
  const { t } = useText();
  const [draft, set] = useState(criteria);
  const invalid = !!(
    draft.date_from &&
    draft.date_to &&
    draft.date_from > draft.date_to
  );
  const base: Query = {
    branch_id: query.branch_id,
    team_id: query.team_id,
    query: query.query,
    state: query.state,
    folder_id: query.folder_id,
    include_subfolders: query.include_subfolders,
    recent: query.recent,
    archived: query.archived,
    attention: query.attention,
    ...draft,
    // Keep an invalid range local until it is complete.
    date_to: invalid ? draft.date_from : draft.date_to,
    due: canReview ? draft.due : query.due,
  };
  const item = (facet: Facet, key: keyof Criteria, label: string) => (
    <FacetPicker
      org={org}
      label={label}
      facet={facet}
      query={{ ...base, [key]: undefined }}
      value={draft[key]?.toString()}
      change={(value) => {
        if (key === "file_type")
          set({
            ...draft,
            file_type: value === "article" ? value : extension("file." + value),
          });
        else set({ ...draft, [key]: value });
      }}
    />
  );
  return (
    <Modal title={t.moreFilters} close={close} panel>
      <form
        className="catalogueFilters"
        onSubmit={(e) => {
          e.preventDefault();
          if (invalid) return;
          change(draft);
          close();
        }}
      >
        {!query.folder_id && (
          <AudiencePicker
            org={org}
            scope={scope}
            options={options}
            value={draft.audience_root_id}
            label={t.catalogueAudience}
            change={(value) => set({ ...draft, audience_root_id: value })}
          />
        )}
        <div className="filterPair">
          {item("file_type", "file_type", t.catalogueType)}
          {item("language", "language", t.catalogueLang)}
        </div>
        <label>
          {t.snProvenance}
          <select
            value={draft.provenance ?? ""}
            onChange={(event) => {
              const value = event.target.value;
              set({
                ...draft,
                provenance:
                  value === "internal" || value === "servicenow"
                    ? value
                    : undefined,
              });
            }}
          >
            <option value="">{t.catalogueAny}</option>
            <option value="internal">{t.snInternal}</option>
            <option value="servicenow">ServiceNow</option>
          </select>
        </label>
        {item("tag", "tag", t.tags)}
        <div className="filterPair">
          {item("author", "author_id", t.catalogueAuthor)}
          {item("steward", "steward_id", t.policySteward)}
        </div>
        <fieldset>
          <legend>{t.cataloguePeriod}</legend>
          <div className="filterPair">
            <label>
              {t.catalogueStart}
              <input
                type="date"
                value={draft.date_from ?? ""}
                onChange={(e) =>
                  set({ ...draft, date_from: e.target.value || undefined })
                }
              />
            </label>
            <label>
              {t.catalogueEnd}
              <input
                type="date"
                value={draft.date_to ?? ""}
                onChange={(e) =>
                  set({ ...draft, date_to: e.target.value || undefined })
                }
              />
            </label>
          </div>
        </fieldset>
        {invalid && (
          <p role="alert" className="error">
            {t.catalogueDates}
          </p>
        )}
        <p className="catalogueHint">{t.catalogueUsage}</p>
        {canReview && (
          <label className="check">
            <input
              type="checkbox"
              checked={!!draft.due}
              onChange={(e) => set({ ...draft, due: e.target.checked })}
            />
            {t.catalogueDue}
          </label>
        )}
        <div className="actions">
          <button type="button" onClick={() => set({})}>
            {t.catalogueReset}
          </button>
          <button className="primary" type="submit" disabled={invalid}>
            {t.applySelection}
          </button>
        </div>
      </form>
    </Modal>
  );
}

export function Filters(props: FilterProps) {
  const { t, number } = useText();
  const [opened, open] = useState(false);
  const count = Object.values(props.criteria).filter(Boolean).length;
  return (
    <div className="filterButton">
      <button
        aria-label={t.moreFilters}
        aria-expanded={opened}
        onClick={() => open(true)}
      >
        <SlidersHorizontal />
        {t.moreFilters}
        {count > 0 ? " · " + number(count) : ""}
      </button>
      {count > 0 && (
        <button
          className="icon"
          aria-label={t.catalogueClear}
          onClick={() => props.change({})}
        >
          <X />
        </button>
      )}
      {opened && <FilterPanel {...props} close={() => open(false)} />}
    </div>
  );
}

export function AccessPanel({
  org,
  doc,
  options,
  reload,
}: {
  org: Org;
  doc: Model["Document"];
  options: Option[];
  reload: Close;
}) {
  const { t } = useText();
  const path = { org_id: org.id, document_id: doc.id };
  const state = useLoad(
    () =>
      read(
        api.GET(
          "/api/v1/organizations/{org_id}/documents/{document_id}/access",
          { params: { path } },
        ),
      ),
    JSON.stringify([path, doc.editable, doc.folder_id, doc.latest.number]),
  );
  useRefresh(state.reload);
  const work = useWork();
  const [draft, change] = useState<{ language: string; revision: number }>();
  const data = state.value;
  if (!data) return <Loading state={state} />;
  const teams = options.filter((o) =>
    data.read_via.some((id) => o.key === "t" + id),
  );
  const declaration = draft ?? {
    language: data.language ?? "",
    revision: data.revision,
  };
  return (
    <section className="accessPanel">
      <h3>{t.audience}</h3>
      <p>{data.audience_path.join(" / ")}</p>
      {!!data.folder_path.length && (
        <p className="catalogueHint">
          {t.folders} · {data.folder_path.join(" / ")}
        </p>
      )}
      <h3>{t.catalogueRead}</h3>
      <p>
        {doc.team_id
          ? t.catalogueTeamRead
          : doc.branch_id
            ? t.catalogueBranchRead
            : t.catalogueCommonRead}
      </p>
      {doc.branch_id && (
        <ul>
          {teams.map((team) => (
            <li key={team.key}>{team.label}</li>
          ))}
        </ul>
      )}
      <h3>{t.catalogueWrite}</h3>
      <p>
        {data.write_via === "role"
          ? t.catalogueRole
          : data.write_via === "grant"
            ? t.catalogueGrant
            : t.catalogueNoGrant}
      </p>
      <dl>
        <dt>{t.catalogueAuthor}</dt>
        <dd>{data.author?.name ?? t.catalogueUnknown}</dd>
        <dt>{t.policySteward}</dt>
        <dd>{data.steward?.name ?? t.catalogueUnknown}</dd>
        {!data.write_via && (
          <>
            <dt>{t.catalogueLang}</dt>
            <dd>{data.language ?? t.catalogueUnknown}</dd>
          </>
        )}
      </dl>
      {doc.editable && data.write_via && data.revision != null && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            const revision = declaration.revision;
            if (revision == null) return;
            void work.run(async () => {
              const updated = await read(
                api.PUT(
                  "/api/v1/organizations/{org_id}/documents/{document_id}/language",
                  {
                    params: { path },
                    body: { revision, language: declaration.language || null },
                  },
                ),
              );
              state.setValue(updated);
              change(undefined);
              reload();
              work.setNotice("catalogueSaved");
            });
          }}
        >
          <label>
            {t.catalogueLang}
            <input
              pattern="[a-z]{2,3}(-[A-Z]{2})?"
              placeholder="fr"
              aria-describedby="languageRule"
              disabled={work.busy}
              maxLength={6}
              value={declaration.language}
              onChange={(e) => {
                work.clear();
                if (declaration.revision != null)
                  change({
                    language: e.target.value,
                    revision: declaration.revision,
                  });
              }}
            />
          </label>
          <p className="catalogueHint" id="languageRule">
            {t.catalogueLanguageHint}
          </p>
          <Feedback work={work} />
          <div className="actions">
            <button
              disabled={work.busy || !draft}
              type="button"
              onClick={() => {
                change(undefined);
                work.clear();
                state.reload();
              }}
            >
              {t.catalogueReset}
            </button>
            <button className="primary" disabled={work.busy || !draft}>
              {t.save}
            </button>
          </div>
        </form>
      )}
    </section>
  );
}
