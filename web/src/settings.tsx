import { useEffect, useState, useRef } from "react";
import {
  RefreshCw,
  KeyRound,
  Globe2,
  ShieldCheck,
  Plug,
  Trash2,
  Check,
  LockKeyhole,
  UsersRound,
  FolderTree,
} from "lucide-react";
import {
  api,
  params,
  reason,
  read,
  useLoad,
  useWork,
  type Org,
  type Profile,
  type Model,
  type Update,
} from "./client";
import {
  Confirm,
  Feedback,
  Form,
  field,
  Header,
  Loading,
  Submit,
  Avatar,
} from "./shared";
import { message, useText } from "./i18n";

function Names() {
  return (
    <>
      <option value="fr">Français</option>
      <option value="en">English</option>
    </>
  );
}
export function Settings({
  org,
  update,
  profile,
}: {
  org: Org;
  update: Update;
  profile: Profile;
}) {
  const { t } = useText(),
    work = useWork();
  const state = useLoad(
    () =>
      read(
        api.GET("/api/v1/organizations/{org_id}/generation", {
          params: params(org.id),
        }),
      ),
    org.id,
  );
  return (
    <>
      <Header title={t.settings} />
      <div className="settings">
        {!state.value ? (
          <Loading state={state} />
        ) : (
          <Generation
            org={org}
            saved={state.value}
            refresh={(saved) => {
              state.setValue(saved);
              update({
                ...profile,
                organizations: profile.organizations.map((group) =>
                  group.id === org.id
                    ? { ...group, ready: saved.configured }
                    : group,
                ),
              });
            }}
          />
        )}
        <section className="box padded">
          <h2>
            <Globe2 />
            {t.general}
          </h2>
          <Form
            submit={(data) =>
              work.run(async () => {
                const language = field(data, "language") === "en" ? "en" : "fr";
                update(
                  await read(
                    api.PUT("/api/v1/organizations/{org_id}/defaults", {
                      params: params(org.id),
                      body: { language, name: field(data, "name") },
                    }),
                  ),
                );
                work.setNotice("saved");
              })
            }
          >
            <div className="two">
              <label>
                {t.orgName}
                <input
                  name="name"
                  required
                  maxLength={96}
                  defaultValue={org.name}
                />
              </label>
              <label>
                {t.defaultLang}
                <select name="language" defaultValue={org.language}>
                  <Names />
                </select>
              </label>
            </div>
            <div className="row split">
              <Feedback work={work} />
              <button className="end" disabled={work.busy}>
                {t.save}
              </button>
            </div>
          </Form>
        </section>
      </div>
    </>
  );
}

function useDiscovery(orgId: string, saved: Model["Settings"]) {
  const [version, bump] = useState(0);
  const [result, setResult] = useState<{
    saved: Model["Settings"];
    models?: string[];
    error?: string;
  }>();
  useEffect(() => {
    if (!saved.configured) return;
    let active = true;
    read(
      api.POST("/api/v1/organizations/{org_id}/generation/models", {
        params: params(orgId),
      }),
    )
      .then(({ provider, models }) => {
        if (active)
          setResult(
            provider === saved.provider
              ? { saved, models }
              : { saved, error: "unavailable" },
          );
      })
      .catch((e) => {
        if (active) setResult({ saved, error: reason(e) });
      });
    return () => {
      active = false;
    };
  }, [orgId, saved, version]);
  return {
    result: result?.saved === saved ? result : undefined,
    reload: () => {
      setResult(undefined);
      bump((n) => n + 1);
    },
  };
}

function Generation({
  org,
  saved,
  refresh,
}: {
  org: Org;
  saved: Model["Settings"];
  refresh: (s: Model["Settings"]) => void;
}) {
  const { t, number } = useText(),
    work = useWork();
  const [provider, choose] = useState(saved.provider ?? ""),
    [model, select] = useState(saved.model ?? ""),
    [replace, setReplace] = useState(false),
    [remove, setRemove] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const discovery = useDiscovery(org.id, saved);
  const approved = saved.providers[provider] ?? [];
  const needsKey = replace || !saved.configured || saved.provider !== provider;
  const detected = needsKey ? undefined : discovery.result;
  const models = detected?.models ?? approved;
  const loading = !needsKey && !detected;
  const changed =
    needsKey || model !== saved.model || !approved.includes(model);
  const missing = model && !models.includes(model);
  function discoveryStatus() {
    if (!detected) return t.detecting;
    if (detected.error) {
      if (work.error === detected.error) return t.manualModels;
      return message(t, detected.error) + " " + t.manualModels;
    }
    if (!models.length) return t.noModels;
    if (missing) return t.missingModel;
    return models.length === 1
      ? t.detectedOne
      : [number(models.length), t.detected].join(" ");
  }

  function submit(data: FormData) {
    void work.run(async () => {
      const success = await read(
        api.PUT("/api/v1/organizations/{org_id}/generation", {
          params: params(org.id),
          body: {
            provider,
            model,
            ...(needsKey ? { key: field(data, "secret") } : {}),
          },
        }),
      );
      if (input.current) input.current.value = "";
      refresh(success);
      setReplace(false);
      work.setNotice("keySaved");
    });
  }
  return (
    <section className="box padded">
      <div className="row split">
        <h2>
          <KeyRound />
          {t.modelTitle}
        </h2>
        <span className={saved.configured ? "pill green" : "pill"}>
          {saved.configured ? (
            <>
              <Check />
              {t.configured}
            </>
          ) : (
            t.missing
          )}
        </span>
      </div>
      {Object.keys(saved.providers).length === 0 ? (
        <p>{t.noProvider}</p>
      ) : (
        <Form submit={submit}>
          <div className="two">
            <label>
              {t.provider}
              <select
                value={provider}
                disabled={work.busy}
                required
                onChange={(e) => {
                  work.clear();
                  choose(e.target.value);
                  select("");
                  if (input.current) input.current.value = "";
                }}
              >
                <option value="" disabled>
                  {t.selectProvider}
                </option>
                {Object.keys(saved.providers).map((k) => (
                  <option key={k}>{k}</option>
                ))}
              </select>
            </label>
            <label>
              {t.model}
              <select
                disabled={!models.length || work.busy || loading}
                required
                value={model}
                onChange={(e) => {
                  work.clear();
                  select(e.target.value);
                }}
              >
                <option value="" disabled>
                  {t.selectModel}
                </option>
                {missing && (
                  <option value={model} disabled>
                    {model}
                  </option>
                )}
                {models.map((k) => (
                  <option key={k}>{k}</option>
                ))}
              </select>
            </label>
          </div>
          {!needsKey && (
            <div className="row split discovery">
              <p
                className={
                  detected?.error || missing || !models.length
                    ? "error"
                    : "hint"
                }
                aria-live="polite"
              >
                {discoveryStatus()}
              </p>
              <button
                type="button"
                disabled={loading || work.busy}
                onClick={() => {
                  work.clear();
                  discovery.reload();
                }}
              >
                <RefreshCw className={loading ? "spin" : ""} />
                {t.refreshModels}
              </button>
            </div>
          )}
          {needsKey ? (
            <div className="stack">
              <label>
                {t.key}
                <input
                  ref={input}
                  name="secret"
                  type="password"
                  autoComplete="off"
                  autoCapitalize="off"
                  spellCheck={false}
                  required
                  maxLength={1024}
                  disabled={work.busy}
                  onChange={work.clear}
                />
              </label>
              <p className="hint">
                <LockKeyhole />
                {saved.provider && saved.provider !== provider
                  ? t.switchKey
                  : t.keyHint}
              </p>
            </div>
          ) : (
            <div className="row">
              <button
                type="button"
                disabled={work.busy}
                onClick={() => {
                  work.clear();
                  setReplace(true);
                }}
              >
                <KeyRound />
                {t.replace}
              </button>
            </div>
          )}
          {changed && (
            <div className="actions">
              {saved.configured && (
                <button
                  type="button"
                  disabled={work.busy}
                  onClick={() => {
                    choose(saved.provider ?? "");
                    select(saved.model ?? "");
                    setReplace(false);
                    work.clear();
                  }}
                >
                  {t.cancel}
                </button>
              )}
              <Submit
                busy={work.busy}
                disabled={loading || !models.includes(model)}
              >
                {t.save}
              </Submit>
            </div>
          )}
        </Form>
      )}
      <Feedback work={work} />
      {saved.configured && (
        <div className="divider stack">
          <p>{t.testHelp}</p>
          <div className="row split">
            <button
              className={changed ? "" : "primary"}
              disabled={changed || work.busy}
              onClick={() =>
                work.run(async () => {
                  await read(
                    api.POST("/api/v1/organizations/{org_id}/generation/test", {
                      params: params(org.id),
                    }),
                  );
                  work.setNotice("success");
                })
              }
            >
              <Plug />
              {t.test}
            </button>
            <button
              className="textDanger"
              disabled={work.busy}
              onClick={() => setRemove(true)}
            >
              <Trash2 />
              {t.remove}
            </button>
          </div>
        </div>
      )}
      {remove && (
        <Confirm
          title={t.removeAsk}
          description={t.removeInfo}
          label={t.remove}
          close={() => setRemove(false)}
          submit={async () => {
            const result = await read(
              api.DELETE("/api/v1/organizations/{org_id}/generation/key", {
                params: params(org.id),
              }),
            );
            refresh(result);
            setRemove(false);
            setReplace(false);
            choose(result.provider ?? "");
            select(result.model ?? "");
            if (input.current) input.current.value = "";
            work.clear();
            work.setNotice("keyRemoved");
          }}
        />
      )}
    </section>
  );
}

export function Account({
  profile,
  org,
  update,
}: {
  profile: Profile;
  org?: Org;
  update: Update;
}) {
  const { t } = useText(),
    work = useWork(),
    password = useWork();
  const [version, reset] = useState(0);
  return (
    <>
      <Header title={t.account} />
      <div className="settings">
        <section className="box padded">
          <div className="row">
            <Avatar name={profile.name} />
            <div className="grow">
              <h2>{profile.name}</h2>
              <p>{profile.email}</p>
            </div>
          </div>
          {org && (
            <Form
              submit={(data) =>
                work.run(async () => {
                  const value = field(data, "language");
                  update(
                    await read(
                      api.PUT("/api/v1/organizations/{org_id}/preference", {
                        params: params(org.id),
                        body: {
                          language:
                            value === "fr" || value === "en" ? value : null,
                        },
                      }),
                    ),
                  );
                  work.setNotice("saved");
                })
              }
            >
              <label>
                {t.preference}
                <select name="language" defaultValue={org.preference ?? ""}>
                  <option value="">
                    {t.followOrg} ·{" "}
                    {org.language === "en" ? "English" : "Français"}
                  </option>
                  <Names />
                </select>
              </label>
              <p>{t.personal}</p>
              <div className="row split">
                <Feedback work={work} />
                <Submit busy={work.busy}>{t.save}</Submit>
              </div>
            </Form>
          )}
        </section>
        <section className="box padded">
          <h2>
            <ShieldCheck />
            {t.changePassword}
          </h2>
          <Form
            key={version}
            submit={(data) =>
              password.run(async () => {
                update(
                  await read(
                    api.PUT("/api/v1/password", {
                      body: {
                        current: field(data, "current"),
                        password: field(data, "password"),
                      },
                    }),
                  ),
                );
                reset((n) => n + 1);
                password.setNotice("saved");
              })
            }
          >
            <div className="two">
              <label>
                {t.current}
                <input
                  name="current"
                  type="password"
                  required
                  maxLength={256}
                  autoComplete="current-password"
                />
              </label>
              <label>
                {t.newPassword}
                <input
                  name="password"
                  type="password"
                  required
                  minLength={12}
                  maxLength={256}
                  autoComplete="new-password"
                />
              </label>
            </div>
            <p>{t.passHint}</p>
            <Feedback work={password} />
            <div className="actions">
              <button disabled={password.busy}>{t.changePassword}</button>
            </div>
          </Form>
        </section>
      </div>
    </>
  );
}

export function MyAccess({ org }: { org: Org }) {
  const { t } = useText();
  const state = useLoad(
    () =>
      read(
        api.GET("/api/v1/organizations/{org_id}/access", {
          params: params(org.id),
        }),
      ),
    org.id,
  );
  const access = state.value;
  return (
    <>
      <Header title={t.access} />
      {!access ? (
        <Loading state={state} />
      ) : (
        <section className="box padded">
          <h2>
            <FolderTree />
            {org.name}
          </h2>
          <p>{t[org.role]}</p>
          {!org.ready && <p className="info">{t.missingMember}</p>}
          <h3>{t.teams}</h3>
          {access.teams.length === 0 && <p>{t.noTeam}</p>}
          {access.teams.map((team) => (
            <div className="listRow" key={team.id}>
              <UsersRound />
              <div>
                <strong>{team.name}</strong>
                <p>{pathFor(team.parent_id, access.branches)}</p>
              </div>
            </div>
          ))}
          <h3>{t.contribute}</h3>
          <div className="row">
            {access.grants.common && <span className="pill">{t.common}</span>}
            {access.branches
              .filter((b) => access.grants.branches?.includes(b.id))
              .map((b) => (
                <span className="pill" key={b.id}>
                  {pathFor(b.id, access.branches)}
                </span>
              ))}
            {access.teams
              .filter((b) => access.grants.teams?.includes(b.id))
              .map((b) => (
                <span className="pill" key={b.id}>
                  {b.name}
                </span>
              ))}
            {!access.grants.common &&
              !access.grants.teams?.length &&
              !access.grants.branches?.length &&
              "—"}
          </div>
        </section>
      )}
    </>
  );
}
export function pathFor(id: string | null, nodes: Model["NodeInfo"][]): string {
  const node = nodes.find((item) => item.id === id);
  return !node
    ? ""
    : (node.parent_id ? pathFor(node.parent_id, nodes) + " / " : "") +
        node.name;
}
