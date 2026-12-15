import { lazy, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { useEffect, useState } from "react";
import "@fontsource-variable/inter/index.css";
import "./style.css";
import "./workspace.css";
import "./knowledge.css";
import "./library.css";
import { Status, browserLocale } from "./status";
import { Language, type Lang, useText } from "./i18n";
import { api, session, type Profile } from "./client";
import { Login } from "./auth";
import { LoaderCircle } from "lucide-react";

// A session may be established just before a network interruption.
const Workspace = lazy(async () => {
  try {
    return { default: (await import("./workspace")).Workspace };
  } catch {
    return { default: () => <Startup error /> };
  }
});
// Load the illustrated guide and API reference only on their own routes.
const Help = lazy(async () => ({ default: (await import("./help")).Help }));
const Guide = lazy(async () => ({ default: (await import("./guides")).Guide }));

const token =
  location.pathname === "/invitation" ? location.hash.slice(1) : null;
if (token !== null) history.replaceState(null, "", "/invitation");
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
        <Suspense fallback={<Startup error={false} />}>
          <Workspace
            key={profile.id + (org?.id ?? "") + (org?.role ?? "")}
            profile={profile}
            org={org}
            update={update}
          />
        </Suspense>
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
          {location.pathname === "/docs/api" ? <Guide /> : <Help />}
        </Suspense>
      </Language.Provider>
    ) : (
      <App />
    ),
  );
