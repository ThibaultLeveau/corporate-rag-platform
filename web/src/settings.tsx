import { Integrations, PersonalLinks } from "./servicenow";
import { ImportPolicy } from "./import-controls";
import { CapturePolicy } from "./review";
import { useState, useRef, useEffect } from "react";
import {
  RefreshCw,
  Cable,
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

import {
  ConnectionChanged,
  IndexSettings,
  Providers,
  useDiscovery,
  type Connection,
} from "./providers";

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
  const index = useLoad(
    () =>
      read(
        api.GET("/api/v1/organizations/{org_id}/embeddings", {
          params: params(org.id),
        }),
      ),
    org.id,
  );
  const [dialog, open] = useState<Connection | null>();
  useEffect(() => {
    const saved = state.value;
    if (!saved || org.ready === saved.configured) return;
    update({
      ...profile,
      organizations: profile.organizations.map((group) =>
        group.id === org.id ? { ...group, ready: saved.configured } : group,
      ),
    });
  }, [state.value]);
  const [store, showStore] = useState(false);
  if (store) return <Integrations org={org} close={() => showStore(false)} />;
  const enabled =
    state.value &&
    index.value &&
    Object.keys(state.value.providers).length +
      Object.keys(index.value.providers).length +
      state.value.connected.length +
      index.value.connected.length >
      0;
  return (
    <>
      <Header title={t.settings}>
        <button onClick={() => showStore(true)}>
          <Plug />
          {t.integrations}
        </button>
        {enabled && (
          <button className="primary" onClick={() => open(null)}>
            <Cable />
            {t.providers}
          </button>
        )}
      </Header>
      {dialog !== undefined && state.value && index.value && (
        <Providers
          orgId={org.id}
          generation={state.value}
          index={index.value}
          initial={dialog}
          reload={(purpose) => {
            if (purpose === "embedding") index.reload();
            else state.reload();
          }}
          close={() => open(undefined)}
        />
      )}
      <div className="settings">
        {!state.value ? (
          <Loading state={state} />
        ) : (
          <Generation
            org={org}
            saved={state.value}
            refresh={state.setValue}
            reload={() => {
              state.setValue(undefined);
              state.reload();
            }}
          />
        )}
        {!index.value ? (
          <Loading state={index} />
        ) : (
          <IndexSettings
            key={JSON.stringify([index.value.provider, index.value.model])}
            orgId={org.id}
            saved={index.value}
            refresh={index.setValue}
            reload={index.reload}
            connect={open}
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
        {org.role === "owner" && <CapturePolicy key={org.id} org={org} />}
        {org.role === "owner" && (
          <ImportPolicy key={"imports-" + org.id} org={org} />
        )}
      </div>
    </>
  );
}

function Generation({
  org,
  saved,
  refresh,
  reload,
}: {
  org: Org;
  saved: Model["Settings"];
  refresh: (s: Model["Settings"]) => void;
  reload: () => void;
}) {
  const { t, number } = useText(),
    work = useWork();
  const [provider, choose] = useState(saved.provider ?? ""),
    [model, select] = useState(saved.model ?? ""),
    [replace, setReplace] = useState(false),
    [remove, setRemove] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const discovery = useDiscovery(org.id, saved, provider, "generation");
  const approved = saved.providers[provider] ?? [];
  const needsKey = replace || !saved.connected.includes(provider);
  const detected = needsKey ? undefined : discovery.result;
  const models = detected?.models ?? approved;
  const loading = !needsKey && !detected;
  const changed =
    needsKey ||
    provider !== saved.provider ||
    model !== saved.model ||
    !approved.includes(model);
  const missing = model && !models.includes(model);
  if (
    work.error === "provider_changed" ||
    detected?.error === "provider_changed"
  )
    return (
      <section className="box padded">
        <h2>
          <KeyRound />
          {t.modelTitle}
        </h2>
        <ConnectionChanged
          reload={reload}
          focus={work.error === "provider_changed"}
        />
      </section>
    );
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
        <span
          className={saved.connected.includes(provider) ? "pill green" : "pill"}
        >
          {saved.connected.includes(provider) ? (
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
                  setReplace(false);
                  select(
                    e.target.value === saved.provider
                      ? (saved.model ?? "")
                      : "",
                  );
                  if (input.current) input.current.value = "";
                }}
              >
                <option value="" disabled>
                  {t.selectProvider}
                </option>
                {saved.provider && !saved.providers[saved.provider] && (
                  <option disabled>{saved.provider}</option>
                )}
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
          {provider &&
            approved.length > 0 &&
            (needsKey ? (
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
            ))}
          {provider && changed && (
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
      {saved.configured && !changed && (
        <div className="divider stack">
          <p>{t.testHelp}</p>
          <div className="row split">
            <button
              className="primary"
              disabled={work.busy}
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
        {org && <PersonalLinks org={org} />}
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
