import { lazy, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { useEffect, useState } from "react";
import "@fontsource-variable/inter/index.css";
import "./style.css";
import "./workspace.css";
import "./knowledge.css";
import "./library.css";
import type { Focus } from "./folders";
import { Assistant } from "./assistant";
import { Documents } from "./documents";
import { EmbeddingSettings } from "./knowledge";
import { Status, Brand, browserLocale } from "./status";
import { Language, type Lang, useText } from "./i18n";
import {
  api,
  read,
  session,
  useWork,
  type Org,
  type Profile,
  type Update,
  params,
} from "./client";
import { Login, Platform } from "./auth";
import { Directory, type Section } from "./directory";
import { Account, MyAccess, Settings } from "./settings";
import { Avatar, Feedback, Modal } from "./shared";
import {
  Building2,
  CircleHelp,
  FolderTree,
  MessageSquare,
  Files,
  Layers,
  Users,
  Mail,
  SlidersHorizontal,
  LogOut,
  Menu,
  ChevronDown,
  ChevronRight,
  UserRoundCheck,
  LoaderCircle,
} from "lucide-react";

// Load the illustrated guide and API reference only on their own routes.
const Guide = lazy(async () => ({ default: (await import("./guides")).Guide }));

const token =
  location.pathname === "/invitation" ? location.hash.slice(1) : null;
if (token !== null) history.replaceState(null, "", "/invitation");
type Page =
  | Section
  | "assistant"
  | "documents"
  | "embeddings"
  | "organizations"
  | "settings"
  | "account"
  | "access";

function Workspace({
  profile,
  org,
  update,
}: {
  profile: Profile;
  org?: Org;
  update: Update;
}) {
  const { t, lang } = useText(),
    work = useWork();
  const manage = org && org.role !== "member";
  const start = org
    ? "assistant"
    : profile.operator
      ? "organizations"
      : "access";
  const [page, navigate] = useState<Page>(start),
    [drawer, open] = useState(false);
  const [background, keep] = useState<Page>(start);
  const [focus, requestFocus] = useState<Focus>();
  function go(target: Page) {
    if (target !== "account") requestFocus(undefined);
    if (target !== "account") keep(target);

    open(false);
    navigate(target);
    window.scrollTo(0, 0);
  }
  function switchOrg(id: string) {
    void work.run(async () => {
      update(
        await read(
          api.POST("/api/v1/organizations/{org_id}/select", {
            params: params(id),
          }),
        ),
      );
      open(false);
    });
  }
  function item(target: Page, Icon: typeof Building2) {
    return (
      <button
        aria-current={page === target ? "page" : undefined}
        onClick={() => go(target)}
      >
        <Icon />
        {t[target]}
      </button>
    );
  }
  const menu = (
    <div className="sidebar">
      <div className="brandPlacement">
        <Brand />
      </div>
      {org && (
        <label className="switch">
          <Building2 />
          <select
            aria-label={t.choose}
            onChange={(event) => switchOrg(event.target.value)}
            value={org.id}
            disabled={work.busy}
          >
            {profile.organizations.map((group) => (
              <option key={group.id} value={group.id}>
                {group.name}
              </option>
            ))}
          </select>
          <ChevronDown />
        </label>
      )}
      <nav aria-label={t.organization}>
        {org && item("assistant", MessageSquare)}
        {org && item("documents", Files)}
        {profile.operator && item("organizations", Building2)}
        {profile.operator && item("embeddings", Layers)}
        {org && <div className="navTitle">{t.organization}</div>}
        {manage && (
          <>
            {item("structure", FolderTree)}
            {item("members", Users)}
            {item("invitations", Mail)}
          </>
        )}
        {org?.role === "owner" && item("settings", SlidersHorizontal)}
        {org && item("access", UserRoundCheck)}
      </nav>
      <div className="bottom">
        <nav>
          <a href={"/aide?lang=" + lang}>
            <CircleHelp />
            {t.help}
          </a>
        </nav>
        <div className="user">
          <button
            className="userInfo"
            aria-label={t.account}
            aria-current={page === "account" ? "page" : undefined}
            onClick={() => go("account")}
          >
            <Avatar name={profile.name} />
            <span className="grow">
              <strong>{profile.name}</strong>
              <small>{t.account}</small>
            </span>
          </button>
          <button
            className="icon"
            title={t.signOut}
            aria-label={t.signOut}
            disabled={work.busy}
            onClick={() =>
              work.run(async () => {
                await read(api.DELETE("/api/v1/session"));
                update(null);
              })
            }
          >
            <LogOut />
          </button>
        </div>
      </div>
    </div>
  );
  return (
    <div className="shell">
      <aside className="desktop">{menu}</aside>
      {drawer && (
        <Modal title={t.menu} close={() => open(false)} drawer>
          {menu}
        </Modal>
      )}
      <div className="stage">
        <div className="topline">
          <button
            className="icon menuButton"
            aria-label={t.menu}
            onClick={() => open(true)}
          >
            <Menu />
          </button>
          <div className="crumb">
            <Building2 />
            <span>{org?.name ?? "Corporate RAG"}</span>
            <ChevronRight />
            <span>{t[page]}</span>
          </div>
          <span className="pill roleBadge">
            {org
              ? org.role === "owner"
                ? t.ownerFull
                : t[org.role]
              : profile.operator
                ? t.operator
                : t.account}
          </span>
        </div>
        <main
          className={
            "content" + (page === "assistant" ? " assistantContent" : "")
          }
        >
          {org && background === "assistant" && (
            <div className="chatHolder" hidden={page !== "assistant"}>
              <Assistant
                org={org}
                initial={focus}
                settings={() => go("settings")}
              />
            </div>
          )}
          {org && background === "documents" && (
            <div className="docHolder" hidden={page !== "documents"}>
              <Documents
                org={org}
                ask={(choice) => {
                  go("assistant");
                  requestFocus(choice);
                }}
              />
            </div>
          )}
          <Feedback work={work} />
          {page === "account" ? (
            <Account profile={profile} org={org} update={update} />
          ) : page === "organizations" && profile.operator ? (
            <Platform />
          ) : profile.operator && page === "embeddings" ? (
            <EmbeddingSettings />
          ) : page === "assistant" || page === "documents" ? null : !org ? (
            <p className="info">{t.noAccess}</p>
          ) : page === "settings" && org.role === "owner" ? (
            <Settings profile={profile} org={org} update={update} />
          ) : manage &&
            (page === "structure" ||
              page === "members" ||
              page === "invitations") ? (
            <Directory
              key={page}
              org={org}
              me={profile.id}
              page={page}
              go={go}
            />
          ) : (
            <MyAccess org={org} />
          )}
        </main>
      </div>
    </div>
  );
}

function App() {
  const [local, change] = useState<Lang>(browserLocale(navigator.language)),
    [profile, set] = useState<Profile | null>(),
    [issue, setIssue] = useState(false),
    [invitation, consume] = useState(token);
  const org = profile?.organizations.find(
    (group) => group.id === profile.selected,
  );
  const lang = org?.preference ?? org?.language ?? local;
  function update(value: Profile | null) {
    session(value);
    set(value);
    if (value) consume(null);
  }
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  useEffect(() => {
    if (invitation !== null) {
      update(null);
      return;
    }
    let active = true;
    const expired = () => update(null);
    async function check() {
      try {
        const result = await api.GET("/api/v1/session");
        if (!active) return;
        if (result.data) update(result.data);
        else if (result.response.status === 401) update(null);
        else setIssue(true);
      } catch {
        if (active) setIssue(true);
      }
    }
    if (profile === undefined) void check();
    const interval = profile ? window.setInterval(check, 30000) : undefined;
    window.addEventListener("expired", expired);
    if (profile) window.addEventListener("focus", check);
    return () => {
      active = false;
      window.clearInterval(interval);
      window.removeEventListener("expired", expired);
      window.removeEventListener("focus", check);
    };
  }, [profile, invitation]);
  return (
    <Language.Provider value={lang}>
      {profile === undefined ? (
        <Startup error={issue} />
      ) : profile ? (
        <Workspace
          key={profile.id + (org?.id ?? "") + (org?.role ?? "")}
          profile={profile}
          org={org}
          update={update}
        />
      ) : (
        <Login update={update} token={invitation} change={change} />
      )}
    </Language.Provider>
  );
}
function Startup({ error }: { error: boolean }) {
  const { t } = useText();
  return (
    <main className="center">
      {error ? (
        <div className="stack">
          <p role="alert">{t.unavailable}</p>
          <button onClick={() => location.reload()}>{t.retry}</button>
        </div>
      ) : (
        <p className="row">
          <LoaderCircle className="spin" />
          {t.loading}
        </p>
      )}
    </main>
  );
}
const root = document.getElementById("root");
const chosen = new URLSearchParams(location.search).get("lang");
const lang =
  chosen === "fr" || chosen === "en"
    ? chosen
    : browserLocale(navigator.language);
document.documentElement.lang = lang;
if (root)
  createRoot(root).render(
    location.pathname === "/status" ? (
      <Status lang={lang} />
    ) : ["/aide", "/docs/api"].includes(location.pathname) ? (
      <Language.Provider value={lang}>
        <Suspense fallback={<Startup error={false} />}>
          <Guide api={location.pathname === "/docs/api"} lang={lang} />
        </Suspense>
      </Language.Provider>
    ) : (
      <App />
    ),
  );
