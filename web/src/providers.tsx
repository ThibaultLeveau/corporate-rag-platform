import { useState, useEffect } from "react";
import {
  ArrowLeft,
  KeyRound,
  LockKeyhole,
  Plus,
  Check,
  Plug,
  Trash2,
  Database,
  RefreshCw,
} from "lucide-react";
import { api, params, reason, read, useWork, type Model } from "./client";
import {
  Actions,
  Confirm,
  Feedback,
  field,
  Form,
  Modal,
  Submit,
} from "./shared";
import { useText, message } from "./i18n";

type Index = Model["OrganizationIndex"];
type Generation = Model["Settings"];
type Purpose = "generation" | "embedding";
export type Connection = { provider: string; purpose: Purpose };

export function useDiscovery(
  orgId: string,
  saved: Generation | Index,
  provider: string,
  purpose: Purpose,
) {
  const [version, bump] = useState(0);
  const [result, setResult] = useState<{
    saved: Generation | Index;
    provider: string;
    models?: string[];
    error?: string;
  }>();
  useEffect(() => {
    if (!saved.connected.includes(provider) || !saved.providers[provider])
      return;
    let active = true;
    const request =
      purpose === "generation" && saved.provider === provider
        ? api.POST("/api/v1/organizations/{org_id}/generation/models", {
            params: params(orgId),
          })
        : api.POST(
            "/api/v1/organizations/{org_id}/providers/{purpose}/models",
            {
              params: { path: { org_id: orgId, purpose } },
              body: { provider },
            },
          );
    read(request)
      .then((data) => {
        if (active)
          setResult(
            data.provider === provider
              ? { saved, provider, models: data.models }
              : { saved, provider, error: "unavailable" },
          );
      })
      .catch((e) => {
        if (active) setResult({ saved, provider, error: reason(e) });
      });
    return () => {
      active = false;
    };
  }, [orgId, saved, provider, purpose, version]);
  if (provider && !Object.hasOwn(saved.providers, provider))
    return {
      result: { provider, saved, models: [], error: "unapproved" },
      reload: () => {},
    };
  return {
    result:
      result?.saved === saved && result.provider === provider
        ? result
        : undefined,
    reload: () => {
      setResult(undefined);
      bump((n) => n + 1);
    },
  };
}

export function ConnectionChanged({
  reload,
  focus = false,
}: {
  reload: () => void;
  focus?: boolean;
}) {
  const { t } = useText();
  return (
    <div className="stack">
      <p className="error" role="alert">
        {t.provider_changed}
      </p>
      <div>
        <button type="button" onClick={reload} autoFocus={focus}>
          <RefreshCw />
          {t.reloadConnection}
        </button>
      </div>
    </div>
  );
}

export function Providers({
  orgId,
  generation,
  index,
  initial,
  reload,
  close,
}: {
  orgId: string;
  generation: Generation;
  index: Index;
  initial: Connection | null;
  reload: (purpose: Purpose) => void;
  close: () => void;
}) {
  const { t } = useText();
  const [selected, select] = useState(initial);
  const settings = { generation, embedding: index };
  if (selected)
    return (
      <ConnectionEditor
        orgId={orgId}
        connection={selected}
        settings={settings[selected.purpose]}
        back={() => select(null)}
        close={close}
        reload={() => reload(selected.purpose)}
      />
    );
  const names = new Set([
    ...Object.keys(generation.providers),
    ...Object.keys(index.providers),
    ...generation.connected,
    ...index.connected,
  ]);
  function capability(provider: string, purpose: Purpose) {
    const saved = settings[purpose],
      connected = saved.connected.includes(provider);
    if (!saved.providers[provider] && !connected) return null;
    return (
      <button
        className={connected ? "linked" : ""}
        aria-label={[
          provider,
          t[purpose],
          connected ? t.configured : t.addKey,
        ].join(" · ")}
        onClick={() => select({ provider, purpose })}
      >
        {connected ? <Check /> : <Plus />}
        {t[purpose]}
      </button>
    );
  }
  return (
    <Modal title={t.providers} close={close}>
      <p>{t.providersHelp}</p>
      <div className="connections">
        {Array.from(names, (name) => (
          <div className="row split" key={name}>
            <strong>{name}</strong>
            <div className="row">
              {capability(name, "generation")}
              {capability(name, "embedding")}
            </div>
          </div>
        ))}
      </div>
      <p className="hint">
        <LockKeyhole />
        {t.separateKeys}
      </p>
    </Modal>
  );
}

function ConnectionEditor({
  orgId,
  connection,
  settings,
  reload,
  back,
  close,
}: {
  orgId: string;
  connection: Connection;
  settings: Generation | Index;
  reload: () => void;
  back: () => void;
  close: () => void;
}) {
  const { t } = useText(),
    work = useWork();
  const { provider, purpose } = connection;
  const [replace, setReplace] = useState(false),
    [remove, setRemove] = useState(false);
  const [model, choose] = useState("");
  const connected = settings.connected.includes(provider);
  const approved = settings.providers[provider];
  const discovery = useDiscovery(orgId, settings, provider, purpose);
  const models = discovery.result?.models ?? approved ?? [];
  const path = { org_id: orgId, purpose };
  const title = provider + " · " + t[purpose];
  const active = settings.provider === provider;
  const editing = !connected || replace;
  if (
    !editing &&
    (work.error === "provider_changed" ||
      discovery.result?.error === "provider_changed")
  )
    return (
      <Modal title={title} close={close}>
        <ConnectionChanged
          focus
          reload={() => {
            reload();
            back();
          }}
        />
      </Modal>
    );
  return (
    <Modal title={title} close={close} busy={work.busy}>
      <div className="row split">
        <button onClick={back} disabled={work.busy}>
          <ArrowLeft />
          {t.providers}
        </button>
        {connected && (
          <span className="pill green">
            <Check />
            {t.configured}
          </span>
        )}
      </div>
      {!approved ? (
        <p className="error">{t.unapproved}</p>
      ) : editing ? (
        <Form
          submit={(data) =>
            work.run(async () => {
              await read(
                api.PUT("/api/v1/organizations/{org_id}/providers/{purpose}", {
                  params: { path },
                  body: { provider, key: field(data, "secret") },
                }),
              );
              reload();
              back();
            })
          }
        >
          <label>
            {t.key}
            <input
              type="password"
              autoComplete="off"
              autoCapitalize="off"
              spellCheck={false}
              required
              maxLength={1024}
              name="secret"
              disabled={work.busy}
              onChange={work.clear}
            />
          </label>
          <p>
            {t.keyHint} {t.separateKeys}
          </p>
          <Feedback work={work} />
          <Actions
            busy={work.busy}
            close={() => {
              work.clear();
              if (replace) setReplace(false);
              else back();
            }}
          >
            {replace ? t.replace : t.addKey}
          </Actions>
        </Form>
      ) : (
        <>
          <Form
            submit={() =>
              work.run(async () => {
                await read(
                  api.POST(
                    "/api/v1/organizations/{org_id}/providers/{purpose}/test",
                    { params: { path }, body: { provider, model } },
                  ),
                );
                work.setNotice("success");
              })
            }
          >
            <label>
              {t.testModel}
              <select
                required
                disabled={work.busy || !discovery.result || !models.length}
                value={model}
                onChange={(e) => {
                  choose(e.target.value);
                  work.clear();
                }}
              >
                <option value="" disabled>
                  {discovery.result ? t.selectModel : t.detecting}
                </option>
                {models.map((m) => (
                  <option key={m}>{m}</option>
                ))}
              </select>
            </label>
            {discovery.result?.error && (
              <p className="error">
                {message(t, discovery.result.error)} {t.manualModels}
              </p>
            )}
            {!models.length && <p>{t.noModels}</p>}
            <p>{t.testHelp}</p>
            <Feedback work={work} />
            <div className="actions">
              <Submit busy={work.busy} disabled={!models.includes(model)}>
                <Plug />
                {t.test}
              </Submit>
            </div>
          </Form>
        </>
      )}
      {connected && !editing && (
        <div className="row split divider">
          {approved && (
            <button
              disabled={work.busy}
              onClick={() => {
                work.clear();
                setReplace(true);
              }}
            >
              <KeyRound />
              {t.replace}
            </button>
          )}
          <button
            disabled={work.busy}
            className="textDanger"
            onClick={() => setRemove(true)}
          >
            <Trash2 />
            {t.remove}
          </button>
        </div>
      )}
      {remove && (
        <Confirm
          title={t.removeAsk}
          label={t.remove}
          close={() => setRemove(false)}
          description={
            title +
            " — " +
            (active
              ? purpose === "generation"
                ? t.removeInfo
                : t.removeIndexKey
              : t.removeConnection)
          }
          submit={async () => {
            await read(
              api.DELETE("/api/v1/organizations/{org_id}/providers/{purpose}", {
                params: { path, query: { provider } },
              }),
            );
            reload();
            back();
          }}
        />
      )}
    </Modal>
  );
}

export function IndexSettings({
  orgId,
  saved,
  refresh,
  reload,
  connect,
}: {
  orgId: string;
  saved: Index;
  refresh: (value: Index) => void;
  reload: () => void;
  connect: (c: Connection) => void;
}) {
  const { t } = useText(),
    work = useWork();
  const [provider, choose] = useState(saved.provider ?? ""),
    [model, select] = useState(saved.model ?? "");
  const [confirm, setConfirm] = useState(false);
  useEffect(() => {
    if (confirm && work.error === "reindex_required" && !saved.indexed)
      reload();
  }, [work.error, confirm]);
  const { job } = saved;
  const running = job && job.state !== "failed";
  useEffect(() => {
    if (!running) return;
    const timer = setTimeout(reload, 2000);
    return () => clearTimeout(timer);
  }, [running, reload]);
  const discovery = useDiscovery(
    orgId,
    saved,
    running ? "" : provider,
    "embedding",
  );
  const needsKey =
    !!provider &&
    !!saved.providers[provider] &&
    !saved.connected.includes(provider);
  const loading = provider && !needsKey && !discovery.result;
  const models = provider
    ? (discovery.result?.models ?? saved.providers[provider] ?? [])
    : saved.default_model
      ? [saved.default_model]
      : [];
  const missing = model && !models.includes(model);
  const changed =
    provider !== (saved.provider ?? "") || model !== (saved.model ?? "");
  const disabled = work.busy || !!running;
  const title = job?.provider ?? t.platformDefault;
  if (!running && discovery.result?.error === "provider_changed")
    return (
      <section className="box padded">
        <h2>
          <Database />
          {t.embeddings}
        </h2>
        <ConnectionChanged reload={reload} />
      </section>
    );
  function reset() {
    choose(saved.provider ?? "");
    select(saved.model ?? "");
    work.clear();
  }
  return (
    <section className="box padded">
      <div className="row split">
        <h2>
          <Database />
          {t.embeddings}
        </h2>
        {saved.model && (
          <span className="pill">
            {t.currentIndex} · {saved.model}
          </span>
        )}
      </div>
      <div className="two">
        <label>
          {t.embeddingProvider}
          <select
            disabled={disabled}
            value={provider}
            onChange={(e) => {
              work.clear();
              choose(e.target.value);
              select(e.target.value ? "" : (saved.default_model ?? ""));
            }}
          >
            <option value="" disabled={!saved.default_model}>
              {t.platformDefault}
            </option>
            {saved.provider && !saved.providers[saved.provider] && (
              <option disabled>{saved.provider}</option>
            )}
            {Object.keys(saved.providers).map((p) => (
              <option key={p}>{p}</option>
            ))}
          </select>
        </label>
        <label>
          {t.embeddingModel}
          <select
            value={model}
            disabled={
              disabled || !!loading || !provider || !!needsKey || !models.length
            }
            onChange={(e) => {
              work.clear();
              select(e.target.value);
            }}
          >
            <option value="" disabled>
              {loading ? t.detecting : t.selectModel}
            </option>
            {missing && <option disabled>{model}</option>}
            {models.map((m) => (
              <option key={m}>{m}</option>
            ))}
          </select>
        </label>
      </div>
      {job && (
        <div className="stack info" role="status">
          <strong>
            {running ? t.indexRunning : t.indexFailed} · {title} / {job.model}
          </strong>
          <p>{job.error ? message(t, job.error) : t.indexProgress}</p>
          <div className="row">
            <button
              disabled={work.busy}
              onClick={() =>
                work.run(async () => {
                  refresh(
                    await read(
                      api.DELETE(
                        "/api/v1/organizations/{org_id}/embeddings/job",
                        { params: params(orgId) },
                      ),
                    ),
                  );
                })
              }
            >
              {running ? t.cancelIndex : t.dismissJob}
            </button>
          </div>
        </div>
      )}
      {!running && (
        <div className="row split discovery">
          {needsKey ? (
            <>
              <p>{t.separateKeys}</p>
              <button
                onClick={() => connect({ provider, purpose: "embedding" })}
              >
                <Plus />
                {t.addKey}
              </button>
            </>
          ) : provider ? (
            <>
              <p
                className={
                  discovery.result?.error || missing || !models.length
                    ? "error"
                    : ""
                }
                aria-live="polite"
              >
                {loading
                  ? t.detecting
                  : discovery.result?.error
                    ? message(t, discovery.result.error) + " " + t.manualModels
                    : !models.length
                      ? t.noModels
                      : missing
                        ? t.missingModel
                        : t.indexHelp}
              </p>
              <button
                onClick={discovery.reload}
                disabled={!!loading || work.busy}
              >
                <RefreshCw className={loading ? "spin" : ""} />
                {t.refreshModels}
              </button>
            </>
          ) : (
            <p>{saved.default_model ? t.indexHelp : t.embedding_missing}</p>
          )}
        </div>
      )}
      {!changed && !running && saved.indexed && saved.model && (
        <div className="actions">
          <button
            disabled={
              disabled || !!needsKey || !!loading || !models.includes(model)
            }
            onClick={() => setConfirm(true)}
          >
            <RefreshCw />
            {t.rebuildIndex}
          </button>
        </div>
      )}
      {changed && !running && (
        <div className="actions">
          <button disabled={disabled} onClick={reset}>
            {t.cancel}
          </button>
          <button
            className="primary"
            disabled={
              disabled || !!needsKey || !!loading || !models.includes(model)
            }
            onClick={() => setConfirm(true)}
          >
            {t.applyIndex}
          </button>
        </div>
      )}
      {!confirm && <Feedback work={work} />}
      {confirm && (
        <Modal
          title={saved.indexed ? t.rebuildIndex : t.applyIndex}
          close={() => {
            setConfirm(false);
            work.clear();
          }}
          busy={work.busy}
        >
          <Form
            submit={() =>
              work.run(async () => {
                const next = await read(
                  api.PUT("/api/v1/organizations/{org_id}/embeddings", {
                    params: params(orgId),
                    body: {
                      provider: provider || null,
                      model: provider ? model : null,
                      reindex: saved.indexed,
                    },
                  }),
                );
                refresh(next);
                setConfirm(false);
                if (next.job) reset();
              })
            }
          >
            <strong>
              {provider || t.platformDefault} · {model}
            </strong>
            <p>{t.indexConsent}</p>
            {saved.indexed && <p>{t.indexProgress}</p>}
            <Feedback work={work} />
            <Actions
              busy={work.busy}
              close={() => {
                setConfirm(false);
                work.clear();
              }}
            >
              {saved.indexed ? t.rebuildIndex : t.confirmIndex}
            </Actions>
          </Form>
        </Modal>
      )}
    </section>
  );
}
