import { useState } from "react";
import { ArrowRight, Plus, Building2, RefreshCw } from "lucide-react";
import { Brand } from "./status";
import {
  api,
  read,
  useLoad,
  useWork,
  type Model,
  type Update,
  params,
} from "./client";
import {
  Actions,
  Feedback,
  Form,
  field,
  Header,
  InvitationLink,
  Loading,
  Modal,
  Submit,
  Confirm,
} from "./shared";
import { type Lang, useText } from "./i18n";

export function Login({
  update,
  token,
  change,
}: {
  update: Update;
  token: string | null;
  change: (lang: Lang) => void;
}) {
  const { lang, t } = useText(),
    work = useWork();
  const invite = useLoad(
    async () =>
      token === null
        ? null
        : read(api.POST("/api/v1/invitations/preview", { body: { token } })),
    token ?? "",
  );
  function submit(data: FormData) {
    void work.run(async () => {
      const password = field(data, "password");
      const profile =
        token === null
          ? await read(
              api.POST("/api/v1/session", {
                body: { email: field(data, "email"), password },
              }),
            )
          : await read(
              api.POST("/api/v1/invitations/accept", {
                body: { name: field(data, "name"), password, token },
              }),
            );
      history.replaceState(null, "", "/");
      update(profile);
    });
  }
  return (
    <main className="center">
      <div className="compact">
        <Brand />
        <section className="panel">
          <h1>{token === null ? t.login : t.accept}</h1>
          {token !== null && !invite.value ? (
            <Loading state={invite} />
          ) : (
            <Form submit={submit}>
              {invite.value ? (
                <>
                  <div className="info">
                    <strong>{invite.value.name}</strong>
                    <p>{invite.value.email}</p>
                  </div>
                  <label>
                    {t.name}
                    <input
                      name="name"
                      autoComplete="name"
                      required
                      maxLength={96}
                    />
                  </label>
                  <p>{t.joinHint}</p>
                </>
              ) : (
                <label>
                  {t.email}
                  <input
                    type="email"
                    name="email"
                    autoComplete="username"
                    required
                    maxLength={254}
                  />
                </label>
              )}
              <label>
                {t.password}
                <input
                  type="password"
                  name="password"
                  autoComplete={
                    invite.value ? "new-password" : "current-password"
                  }
                  required
                  minLength={invite.value ? 12 : 1}
                  maxLength={256}
                />
              </label>
              <Feedback work={work} />
              <Submit busy={work.busy}>
                {invite.value ? t.join : t.connect}
                <ArrowRight />
              </Submit>
            </Form>
          )}
        </section>
        <nav>
          {token !== null && <a href="/">{t.login}</a>}
          <a href="/aide">{t.help}</a>
          <button
            className="link"
            onClick={() => change(lang === "fr" ? "en" : "fr")}
          >
            {lang === "fr" ? "English" : "Français"}
          </button>
        </nav>
      </div>
    </main>
  );
}

export function Platform() {
  const { t } = useText(),
    work = useWork();
  const state = useLoad(() => read(api.GET("/api/v1/organizations")), "list");
  const [creating, create] = useState(false),
    [link, setLink] = useState<Model["Link"]>(),
    [renew, setRenew] = useState<Model["PlatformOrg"]>();
  const close = () => {
    create(false);
    work.clear();
    setRenew(undefined);
  };
  function show(v: Model["Link"]) {
    close();
    setLink(v);
    state.reload();
  }
  return (
    <>
      <Header title={t.organizations}>
        <button className="primary" onClick={() => create(true)}>
          <Plus />
          {t.createOrg}
        </button>
      </Header>
      {!state.value ? (
        <Loading state={state} />
      ) : (
        <section className="box">
          {state.value.length === 0 ? (
            <div className="empty">
              <Building2 />
              {t.noOrgs}
            </div>
          ) : (
            state.value.map((group) => (
              <div className="listRow" key={group.id}>
                <Building2 />
                <div className="grow">
                  <strong>{group.name}</strong>
                  <p>{group.email}</p>
                </div>
                {group.pending ? (
                  <button onClick={() => setRenew(group)}>
                    <RefreshCw />
                    {t.renew}
                  </button>
                ) : (
                  <span className="pill green">{t.active}</span>
                )}
              </div>
            ))
          )}
        </section>
      )}
      {creating && (
        <Modal title={t.createOrg} close={close} busy={work.busy}>
          <Form
            submit={(data) =>
              work.run(async () =>
                show(
                  await read(
                    api.POST("/api/v1/organizations", {
                      body: {
                        name: field(data, "name"),
                        email: field(data, "email"),
                      },
                    }),
                  ),
                ),
              )
            }
          >
            <label>
              {t.orgName}
              <input required maxLength={96} name="name" />
            </label>
            <label>
              {t.ownerEmail}
              <input name="email" required type="email" maxLength={254} />
            </label>
            <Feedback work={work} />
            <Actions busy={work.busy} close={close}>
              {t.create}
            </Actions>
          </Form>
        </Modal>
      )}
      {renew && (
        <Confirm
          title={t.renewAsk}
          description={renew.email}
          label={t.renew}
          close={close}
          submit={async () =>
            show(
              await read(
                api.POST("/api/v1/organizations/{org_id}/owner-invitation", {
                  params: params(renew.id),
                }),
              ),
            )
          }
        />
      )}
      {link && <InvitationLink link={link} close={() => setLink(undefined)} />}
    </>
  );
}
