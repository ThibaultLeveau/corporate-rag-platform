import { useEffect, useRef, useState } from "react";
import {
  ArrowDownToLine,
  ArrowLeft,
  ArrowUpRight,
  Check,
  ChevronRight,
  Copy,
  Link2,
  Plug,
  Plus,
  ShieldCheck,
} from "lucide-react";
import {
  api,
  params,
  read,
  useLoad,
  useWork,
  type Org,
  type Model,
  Failure,
} from "./client";
import {
  Confirm,
  Feedback,
  Form,
  Header,
  Loading,
  Submit,
  field,
  type Close,
} from "./shared";
import { useText, message } from "./i18n";
import { folderTrail, useFolders } from "./folders";
import { useRefresh } from "./knowledge";
import { categoryOptions } from "./servicenow-categories";
import "./servicenow.css";

type Item = Model["ServiceNowConnection"];
type Draft = Model["ServiceNowSettings"];
type Policy = Draft["policy"];
type Action = Model["Command"]["action"];
const connections = "/api/v1/organizations/{org_id}/integrations/servicenow";
const path =
  "/api/v1/organizations/{org_id}/integrations/servicenow/{connection_id}";
const identity =
  "/api/v1/organizations/{org_id}/integrations/servicenow/{connection_id}/identity";
const pending = "servicenow-connection";
const blank: Policy = {
  mode: "both",
  interval: 15,
  files: false,
  publication: "knowledge",
  descendants: false,
  incremental: false,
  events: false,
  profile: "support-it",
  internal: false,
  imported: false,
  generation: false,
  advanced_answers: false,
  transport: "private",
  languages: ["fr", "en"],
};

export function PersonalLinks({ org }: { org: Org }) {
  const { t } = useText(),
    work = useWork();
  const accounts = useLoad(
    () =>
      read(
        api.GET(
          "/api/v1/organizations/{org_id}/integrations/servicenow/accounts",
          { params: params(org.id) },
        ),
      ),
    org.id,
  );
  if (!accounts.value) return <Loading state={accounts} />;
  if (!accounts.value.items.length) return null;
  return (
    <section className="box padded">
      <h2>
        <Link2 />
        ServiceNow
      </h2>
      {accounts.value.items.map((item) => (
        <div className="row split" key={item.id}>
          <strong>{item.name}</strong>
          <button
            disabled={work.busy}
            onClick={() =>
              work.run(async () => {
                const result = await read(
                  api.POST(identity, {
                    params: {
                      path: { org_id: org.id, connection_id: item.id },
                    },
                    body: { action: item.linked ? "unlink" : "start" },
                  }),
                );
                if (result.url) {
                  sessionStorage.setItem(pending, item.id);
                  window.location.assign(result.url);
                } else accounts.reload();
              })
            }
          >
            {item.linked ? t.snUnlink : t.snLink}
          </button>
        </div>
      ))}
      <Feedback work={work} />
    </section>
  );
}

export function consumeCallback() {
  if (location.pathname !== "/servicenow/callback") return null;
  const query = new URLSearchParams(location.search);
  history.replaceState(null, "", "/");
  const id = sessionStorage.getItem(pending);
  sessionStorage.removeItem(pending);
  return { id, code: query.get("code"), state: query.get("state") };
}

export function LinkCallback({
  org,
  callback,
  close,
}: {
  org: Org;
  callback: NonNullable<ReturnType<typeof consumeCallback>>;
  close: Close;
}) {
  const { t } = useText();
  const [notice, setNotice] = useState("");
  useEffect(() => {
    const { id, code, state } = callback;
    if (!id || !code || !state) {
      setNotice("sn_identity");
      return;
    }
    void read(
      api.POST(identity, {
        params: { path: { org_id: org.id, connection_id: id } },
        body: { action: "complete", code, state },
      }),
    )
      .then(() => setNotice("snLinked"))
      .catch(() => setNotice("sn_identity"));
  }, [callback, org.id]);
  return (
    <div className="center">
      <section className="box padded">
        <h1>ServiceNow</h1>
        <p role="status">{notice ? message(t, notice) : t.loading}</p>
        <button className="primary" onClick={close}>
          {t.back}
        </button>
      </section>
    </div>
  );
}

export function Integrations({ org, close }: { org: Org; close: Close }) {
  const { t, number } = useText();
  const [selected, select] = useState<Item | null>();
  const [mine, show] = useState(false);
  const state = useLoad(
    () =>
      read(
        api.GET("/api/v1/organizations/{org_id}/integrations", {
          params: params(org.id),
        }),
      ),
    org.id,
  );
  useRefresh(state.reload);
  const data = state.value;
  if (!data)
    return (
      <>
        <button onClick={close}>{t.back}</button>
        <Loading state={state} />
      </>
    );
  const items = data.connections;
  const finish = () => {
    select(undefined);
    state.reload();
    show(true);
  };
  if (selected !== undefined)
    return <Wizard org={org} initial={selected} store={data} close={finish} />;
  return (
    <div className="settings sn">
      <Header title={t.integrations}>
        <button onClick={close}>
          <ArrowLeft />
          {t.settings}
        </button>
      </Header>
      <div className="snTabs">
        <button aria-pressed={!mine} onClick={() => show(false)}>
          {t.snCatalog}
        </button>
        <button aria-pressed={mine} onClick={() => show(true)}>
          {t.snMine} · {number(items.length)}
        </button>
      </div>
      {!mine ? (
        <section className="box padded snCard">
          <div className="row">
            <span className="snIcon">
              <Plug />
            </span>
            <div className="grow">
              <h2>ServiceNow</h2>
              <p>v{data.version}</p>
            </div>
          </div>
          <div className="snUse">
            <ArrowDownToLine />
            <div>
              <h3>{t.snIndex}</h3>
              <p>{t.snIntro}</p>
            </div>
          </div>
          <div className="snUse">
            <ArrowUpRight />
            <div>
              <h3>{t.snSearch}</h3>
              <p>{t.snReturn}</p>
            </div>
          </div>
          <div className="snNote">
            <ShieldCheck />
            <div>
              <p>{t.snPrereq}</p>
              <p>{t.snPrivacy}</p>
            </div>
          </div>
          <div className="actions">
            {!!items.length && (
              <button onClick={() => select(null)}>
                <Plus />
                {t.snMore}
              </button>
            )}
            <button
              className="primary"
              onClick={() => (items.length ? show(true) : select(null))}
            >
              {items.length ? t.snManage : t.snInstall}
              <ChevronRight />
            </button>
          </div>
        </section>
      ) : (
        <>
          <div className="row split">
            <h2>ServiceNow</h2>
            <button className="primary" onClick={() => select(null)}>
              <Plus />
              {t.snMore}
            </button>
          </div>
          {!items.length && <p>{t.snNoConnections}</p>}
          {items.map((item) => (
            <section className="box padded" key={item.id}>
              <div className="row split">
                <div>
                  <h2>{item.name}</h2>
                  <p>
                    {item.origin} · {item.environment}
                  </p>
                </div>
                <button onClick={() => select(item)}>
                  {t.snManage}
                  <ChevronRight />
                </button>
              </div>
              <Health item={item} />
            </section>
          ))}
        </>
      )}
    </div>
  );
}

function Health({ item }: { item: Item }) {
  const { t, date, number } = useText();
  function line(
    title: string,
    active: boolean,
    error: string | null,
    last: string | null,
    paused = false,
  ) {
    return (
      <div className="snLine">
        <strong>{title}</strong>
        <span className={error ? "error" : active && !paused ? "ok" : ""}>
          {error
            ? message(t, error)
            : paused
              ? t.snPaused
              : active
                ? t.snActive
                : t.snPending}
        </span>
        {last && (
          <p>
            {t.snLast} · {date(last)}
          </p>
        )}
      </div>
    );
  }
  return (
    <div className="snHealth">
      {line(
        t.snIndex,
        item.importing,
        item.sync_error,
        item.last_sync,
        item.suspended,
      )}
      {item.importing && (
        <p>
          {t.snCount} · {number(item.published)} / {number(item.documents)} ·{" "}
          {t.snErrors} · {number(item.failed)}
          {item.next_sync && !item.suspended && (
            <>
              <br />
              {t.snNext} · {date(item.next_sync)}
            </>
          )}
        </p>
      )}
      {line(t.snSearch, item.searching, item.poll_error, item.last_poll)}
    </div>
  );
}

function Wizard({
  org,
  initial,
  store,
  close,
}: {
  org: Org;
  initial: Item | null;
  store: Model["Connector"];
  close: Close;
}) {
  const { t, date, number } = useText(),
    work = useWork();
  const [item, setItem] = useState(initial);
  const [step, go] = useState(initial ? 3 : 0);
  const [policy, setPolicy] = useState<Policy>(initial?.policy ?? blank);
  const [report, setReport] = useState<Model["Report"]>();
  const [filter, search] = useState("");
  const [confirm, ask] = useState<Action>();
  const heading = useRef<HTMLHeadingElement>(null);
  const folders = useFolders(org, "", true);
  const steps = [t.snUsage, t.snConnect, t.snSelect, t.snCheck];
  const reading = policy.mode !== "search",
    searching = policy.mode !== "index";
  const origins = store.origins;
  const [address, change] = useState(item?.origin ?? "");
  const origin = address.includes(".")
    ? address.trim().replace(/\/$/, "")
    : "https://" + address.trim() + ".service-now.com";
  const approved = origins.includes(origin);
  const [environment, env] = useState<Draft["environment"]>(
    item?.environment === "production"
      ? "production"
      : item?.environment === "test"
        ? "test"
        : "dev",
  );
  const [name, rename] = useState(item?.name ?? "");
  const sheets = [
    t.snBriefSteps,
    "Corporate RAG · " + store.version,
    origin,
    environment,
    item?.id ?? "",
    store.callback,
    "x_crag_bridge.reader · Authorization Code + PKCE",
    reading ? "x_crag_bridge.index · Knowledge API" : "",
    searching ? "x_crag_bridge.queue · x_crag_bridge.agent" : "",
    policy.profile,
  ];
  const brief = sheets.filter(Boolean).join("\n");
  const roles: Item["configured"] = ["reader"];
  if (reading) roles.push("index");
  if (searching) roles.push("queue");
  if (searching && policy.transport === "direct") roles.push("dispatch");
  const actions: Record<Action, string> = {
    simulate: t.snSimulate,
    test_index: t.snRead,
    test_search: t.snProbe,
    enable_index: t.snEnableIndex,
    enable_search: t.snEnableSearch,
    sync: t.snRun,
    pause: t.snPause,
    stop_search: t.snStopSearch,
    disable: t.snDisable,
    purge: t.snPurge,
    purge_missing: t.snWithdraw,
    revoke: t.snRevoke,
    cancel: t.cancel,
  };
  const operations: Record<string, string> = {
    ...actions,
    inventory: t.snInventory,
    delta: t.snDelta,
    poll: t.snTransport,
    feedback: t.snFeedback,
    retrieve: t.snLookup,
    answer: t.snAnswer,
    display: t.snDisplay,
  };
  const outcomes: Record<string, string> = {
    useful: t.snUseful,
    unhelpful: t.snUnhelpful,
    stale: t.snStale,
    missing: t.snAbsent,
  };
  function edit(part: Partial<Policy>) {
    setPolicy({ ...policy, ...part });
  }
  function move(next: number) {
    work.clear();
    go(next);
  }
  useEffect(() => {
    heading.current?.focus();
  }, [step]);
  function handle(action: Action) {
    return work.run(async () => {
      if (!item) return;
      const data = await read(
        api.POST(
          "/api/v1/organizations/{org_id}/integrations/servicenow/{connection_id}/actions",
          {
            params: { path: { org_id: org.id, connection_id: item.id } },
            body: {
              action,
              revision: item.revision,
              confirm:
                action === "purge"
                  ? item.id
                  : action === "purge_missing"
                    ? report?.confirmation
                    : null,
            },
          },
        ),
      );
      if (!data.connection) {
        close();
        return;
      }
      setItem(data.connection);
      setReport(data);
      if (data.error) throw new Failure(data.error);
      work.setNotice(action.startsWith("test_") ? "snGood" : "saved");
    });
  }
  function command(action: Action, primary = false) {
    const danger = ["purge", "purge_missing", "disable", "revoke"].includes(
      action,
    );
    return (
      <button
        type="button"
        className={danger ? "danger" : primary ? "primary" : ""}
        disabled={work.busy}
        onClick={() => (danger ? ask(action) : void handle(action))}
      >
        {actions[action]}
      </button>
    );
  }
  function save(data: FormData) {
    return work.run(async () => {
      const credentials: Draft["credentials"] = {};
      for (const key of roles) {
        const client_id = field(data, key + "-client"),
          secret = field(data, key + "-secret");
        if (client_id || secret) {
          if (!client_id || !secret) throw new Failure("sn_credentials");
          credentials[key] = { client_id, secret };
        }
      }
      const body: Draft = {
        name,
        environment,
        origin,
        policy,
        credentials,
        revision: item?.revision ?? 0,
      };
      const updated = item
        ? await read(
            api.PUT(path, {
              params: { path: { org_id: org.id, connection_id: item.id } },
              body,
            }),
          )
        : await read(api.POST(connections, { params: params(org.id), body }));
      setItem(updated);
      setReport(undefined);
      move(step + 1);
    });
  }
  const choices = folders.value ?? [];
  function label(id: string) {
    const trail = folderTrail(choices, id);
    const root = choices.find(
      (f) =>
        f.root &&
        f.team_id === trail[0]?.team_id &&
        f.branch_id === trail[0]?.branch_id,
    );
    return [
      ...(root && root.id !== id ? [root.name] : []),
      ...trail.map((f) => f.name),
    ].join(" / ");
  }
  const toggle = (values: string[] | undefined, value: string) =>
    values?.includes(value)
      ? values.filter((k) => k !== value)
      : [...(values ?? []), value];
  function option(
    key:
      | "files"
      | "descendants"
      | "incremental"
      | "events"
      | "internal"
      | "imported"
      | "generation"
      | "advanced_answers",
    label: string,
  ) {
    return (
      <label className="check">
        <input
          type="checkbox"
          checked={policy[key]}
          onChange={(e) =>
            edit(
              key === "generation" && !e.target.checked
                ? { generation: false, advanced_answers: false }
                : { [key]: e.target.checked },
            )
          }
        />
        {label}
      </label>
    );
  }
  const active = store.connections.find((c) => c.id === item?.id);
  const shown =
    item &&
    active &&
    active.revision === item.revision &&
    (active.activity[0]?.created ?? "") >= (item.activity[0]?.created ?? "")
      ? active
      : item;
  return (
    <div className="settings sn">
      <Header title="ServiceNow">
        <button disabled={work.busy} onClick={close}>
          <ArrowLeft />
          {t.snMine}
        </button>
      </Header>
      <ol className="snSteps">
        {steps.map((title, i) => (
          <li key={title} aria-current={i === step ? "step" : undefined}>
            <span>{i < step ? <Check /> : number(i + 1)}</span>
            {title}
          </li>
        ))}
      </ol>
      <section className="box padded">
        <h2 tabIndex={-1} ref={heading}>
          {steps[step]}
        </h2>
        <Form submit={save}>
          {step === 0 && (
            <>
              <div className="two">
                <label>
                  {t.snName}
                  <input
                    required
                    maxLength={96}
                    value={name}
                    onChange={(e) => rename(e.target.value)}
                  />
                </label>
                <label>
                  {t.snEnv}
                  <select
                    disabled={!!item}
                    value={environment}
                    onChange={(e) =>
                      env(
                        e.target.value === "production"
                          ? "production"
                          : e.target.value === "test"
                            ? "test"
                            : "dev",
                      )
                    }
                  >
                    <option value="dev">{t.snDev}</option>
                    <option value="test">{t.snTest}</option>
                    <option value="production">{t.snLive}</option>
                  </select>
                </label>
              </div>
              <label>
                {t.snOrigin}
                <input
                  required
                  disabled={!!item}
                  maxLength={250}
                  placeholder="https://sandbox.service-now.com"
                  value={address}
                  onChange={(e) => change(e.target.value.toLowerCase())}
                />
              </label>
              {!!address && !approved && (
                <p className="snNote">{t.snApproval}</p>
              )}
              <div className="snChoices">
                {(["index", "search", "both"] as const).map((mode) => (
                  <label key={mode} className="check">
                    <input
                      type="radio"
                      name="usage"
                      checked={mode === policy.mode}
                      onChange={() => edit({ mode })}
                    />
                    {mode === "both"
                      ? t.snBoth
                      : mode === "index"
                        ? t.snIndex
                        : t.snSearch}
                  </label>
                ))}
              </div>
            </>
          )}
          {step === 1 && item && (
            <>
              <details open>
                <summary>{t.snBrief}</summary>
                <pre>{brief}</pre>
                <button
                  type="button"
                  onClick={() =>
                    work.run(async () => {
                      await navigator.clipboard.writeText(brief);
                      work.setNotice("saved");
                    })
                  }
                >
                  <Copy />
                  {t.snCopy}
                </button>
              </details>
              {!approved ? (
                <p className="snNote">{t.snApproval}</p>
              ) : (
                <>
                  {searching && (
                    <label className="check">
                      <input
                        type="checkbox"
                        checked={policy.transport === "direct"}
                        onChange={(e) =>
                          edit({
                            transport: e.target.checked ? "direct" : "private",
                          })
                        }
                      />
                      {t.snDirect}
                    </label>
                  )}
                  <p>{t.snCred}</p>
                  {roles.map((key) => (
                    <fieldset key={key}>
                      <legend>
                        {key === "index"
                          ? t.snIndexer
                          : key === "queue"
                            ? t.snCourier
                            : key === "dispatch"
                              ? t.snDirect
                              : t.snReader}
                      </legend>
                      {item.configured.includes(key) && <p>{t.snConfigured}</p>}
                      <div className="two">
                        <label>
                          Client ID
                          <input
                            name={key + "-client"}
                            maxLength={128}
                            autoComplete="off"
                          />
                        </label>
                        <label>
                          {t.snSecret}
                          <input
                            type="password"
                            autoComplete="new-password"
                            name={key + "-secret"}
                            minLength={8}
                            maxLength={512}
                          />
                        </label>
                      </div>
                    </fieldset>
                  ))}
                </>
              )}
            </>
          )}
          {step === 2 && item && (
            <>
              {reading && (
                <fieldset>
                  <legend>{t.snIndex}</legend>
                  <p>{t.snPilot}</p>
                  {approved &&
                    item.configured.includes("index") &&
                    command("test_index")}
                  <label>
                    {t.snBase}
                    <select
                      value={policy.base ?? ""}
                      onChange={(e) =>
                        edit({
                          base: e.target.value || null,
                          categories: [],
                          files: false,
                          descendants: false,
                          publication:
                            report?.bases?.find((b) => b.id === e.target.value)
                              ?.publication ?? "knowledge",
                        })
                      }
                    >
                      <option value="">{t.snEmpty}</option>
                      {policy.base &&
                        !report?.bases?.some((b) => b.id === policy.base) && (
                          <option value={policy.base}>{policy.base}</option>
                        )}
                      {report?.bases?.map((b) => (
                        <option key={b.id} value={b.id}>
                          {b.label}
                        </option>
                      ))}
                    </select>
                  </label>
                  {!!report?.categories?.length && policy.base && (
                    <details>
                      <summary>
                        {t.snCategory} ·{" "}
                        {policy.categories?.length || t.snAllCategories}
                      </summary>
                      {option("descendants", t.snDescendants)}
                      <label>
                        {t.snFilter}
                        <input
                          type="search"
                          value={filter}
                          onChange={(e) => search(e.target.value)}
                        />
                      </label>
                      <div className="snList">
                        {categoryOptions(report.categories, policy.base)
                          .filter((c) =>
                            c.label
                              .toLowerCase()
                              .includes(filter.toLowerCase()),
                          )
                          .map((c) => (
                            <label key={c.id} className="check">
                              <input
                                type="checkbox"
                                checked={
                                  policy.categories?.includes(c.id) ?? false
                                }
                                onChange={() =>
                                  edit({
                                    categories: toggle(policy.categories, c.id),
                                  })
                                }
                              />
                              {c.label}
                            </label>
                          ))}
                      </div>
                    </details>
                  )}
                  <label>
                    {t.snDestination}
                    <select
                      value={policy.destination ?? ""}
                      onChange={(e) =>
                        edit({ destination: e.target.value || null })
                      }
                    >
                      <option value="">{t.snEmpty}</option>
                      {choices
                        .filter((f) => f.editable)
                        .map((f) => (
                          <option key={f.id} value={f.id}>
                            {label(f.id)}
                          </option>
                        ))}
                    </select>
                  </label>
                  <div className="row">
                    {(["fr", "en"] as const).map((lang) => (
                      <label className="check" key={lang}>
                        <input
                          type="checkbox"
                          checked={policy.languages?.includes(lang) ?? false}
                          onChange={() =>
                            edit({
                              languages: policy.languages?.includes(lang)
                                ? policy.languages.filter((l) => l !== lang)
                                : [...(policy.languages ?? []), lang],
                            })
                          }
                        />
                        {lang === "fr" ? "Français" : "English"}
                      </label>
                    ))}
                  </div>
                  {policy.publication && policy.publication !== "knowledge" ? (
                    <p>
                      {t.snReviewed} · {policy.publication}
                    </p>
                  ) : (
                    option("files", t.snFiles)
                  )}
                  {option("incremental", t.snIncremental)}
                  {(report?.events || policy.events) &&
                    option("events", t.snEvents)}
                  <label>
                    {t.snInterval}
                    <input
                      type="number"
                      min={5}
                      max={1440}
                      required
                      value={policy.interval}
                      onChange={(e) =>
                        edit({ interval: Number(e.target.value) })
                      }
                    />
                  </label>
                </fieldset>
              )}
              {searching && (
                <fieldset>
                  <legend>{t.snSearch}</legend>
                  <p>{t.snNoData}</p>
                  {option("internal", t.snInternal)}
                  {option("imported", t.snImported)}
                  <h3>{t.snFolders}</h3>
                  <div className="snList">
                    {choices.map((f) => (
                      <label className="check" key={f.id}>
                        <input
                          type="checkbox"
                          checked={policy.folders?.includes(f.id) ?? false}
                          onChange={() =>
                            edit({ folders: toggle(policy.folders, f.id) })
                          }
                        />
                        {label(f.id)}
                      </label>
                    ))}
                  </div>
                  <details>
                    <summary>{t.snAdvanced}</summary>
                    <p>
                      {policy.transport === "private"
                        ? t.snPrivate
                        : t.snDirect}
                    </p>
                    <label>
                      {t.snProfile}
                      <input
                        required
                        maxLength={96}
                        value={policy.profile}
                        onChange={(e) => edit({ profile: e.target.value })}
                      />
                    </label>
                    {option("generation", t.snAnswers)}
                    {policy.generation &&
                      option("advanced_answers", t.snAdvancedAnswers)}
                  </details>
                </fieldset>
              )}
              {!folders.value && <Loading state={folders} />}
            </>
          )}
          {step === 3 && shown && (
            <>
              <div>
                <h3>{shown.name}</h3>
                <p>
                  {shown.origin} · {shown.environment}
                </p>
              </div>
              <Health item={shown} />
              <p className="snNote">{t.snBilling}</p>
              {reading && (
                <fieldset>
                  <legend>{t.snIndex}</legend>
                  <p>
                    {shown.policy.destination
                      ? label(shown.policy.destination)
                      : t.snPending}{" "}
                    · {number(shown.policy.interval)} {t.snMinutes}
                  </p>
                  <div className="snButtons">
                    {command("test_index")}
                    {shown.importing ? (
                      <>
                        {command("sync")}
                        {!shown.suspended && command("pause")}
                      </>
                    ) : (
                      command("enable_index", !!shown.read_checked)
                    )}
                  </div>
                </fieldset>
              )}
              {searching && (
                <fieldset>
                  <legend>{t.snSearch}</legend>
                  <p>
                    {shown.policy.profile} ·{" "}
                    {policy.transport === "private" ? t.snPrivate : t.snDirect}
                  </p>
                  <p>{t.snNoProof}</p>
                  {report?.channels && (
                    <div>
                      <p>{t.snModules}</p>
                      <ul>
                        {(
                          [
                            "classic",
                            "workspace",
                            "portal",
                            "workflow",
                            "virtual_agent",
                            "zing",
                            "answers",
                            "advanced_answers",
                          ] as const
                        ).map((key) => (
                          <li key={key}>
                            {
                              {
                                classic: t.snClassic,
                                workspace: "Configurable Workspace",
                                portal: "Service Portal",
                                workflow: "Workflow Studio",
                                virtual_agent: "Virtual Agent",
                                zing: "Zing",
                                answers: "Fast",
                                advanced_answers: "Auto / Deep Think",
                              }[key]
                            }{" "}
                            ·{" "}
                            {report.channels?.[key]
                              ? t.snConfirmed
                              : t.snUnavailable}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  <div className="snButtons">
                    {command("test_search")}
                    {shown.searching
                      ? command("stop_search")
                      : command("enable_search", !!shown.return_checked)}
                  </div>
                </fieldset>
              )}
              <div className="snButtons">
                {command("simulate")}
                <button type="button" onClick={() => move(0)}>
                  {t.snManage}
                </button>
              </div>
              {report?.estimate != null && (
                <p role="status">
                  {t.snEstimate} · {number(report.estimate)}
                </p>
              )}
              {report?.confirmation && (
                <div>
                  <p>
                    {t.snHidden} · {number(report.missing ?? 0)}
                  </p>
                  {command("purge_missing")}
                </div>
              )}
              <details>
                <summary>{t.snHistory}</summary>
                {shown.activity.map((a) => (
                  <p key={a.id}>
                    {date(a.created)} · {operations[a.action] ?? t.snTransport}
                    {["inventory", "delta"].includes(a.action) && (
                      <>
                        {" "}
                        · {t.snChanged} · {number(a.amount)}
                      </>
                    )}{" "}
                    ·{" "}
                    {a.outcome === "ok"
                      ? "OK"
                      : (outcomes[a.outcome] ?? message(t, a.outcome))}{" "}
                    · {number(a.milliseconds)} ms
                  </p>
                ))}
              </details>
              <details>
                <summary>{t.snAdvanced}</summary>
                <div className="snButtons">
                  {command("disable")}
                  {command("revoke")}
                  {command("purge")}
                </div>
              </details>
            </>
          )}
          <Feedback work={work} />
          <div className="actions">
            {step > 0 && (
              <button
                type="button"
                disabled={work.busy}
                onClick={() => move(step - 1)}
              >
                {t.previous}
              </button>
            )}
            {step < 3 ? (
              <Submit busy={work.busy}>{step === 2 ? t.save : t.next}</Submit>
            ) : (
              <button type="button" onClick={close}>
                {t.close}
              </button>
            )}
          </div>
        </Form>
      </section>
      {confirm && shown && (
        <Confirm
          title={actions[confirm]}
          description={
            <>
              {confirm === "purge"
                ? t.snDelete
                : confirm === "purge_missing"
                  ? t.snWithdrawNote
                  : t.snDisconnect}
              <br />
              {t.snImpact} ·{" "}
              {number(
                confirm === "purge_missing"
                  ? (report?.missing ?? 0)
                  : shown.documents,
              )}
            </>
          }
          close={() => ask(undefined)}
          label={actions[confirm]}
          submit={async () => {
            await handle(confirm);
            ask(undefined);
          }}
        />
      )}
    </div>
  );
}
