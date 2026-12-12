import { useEffect, useState } from "react";
import { Layers, RefreshCw, CircleCheck, AlertCircle } from "lucide-react";
import type { components } from "./contract";

export const fr = {
  status: "État du service",
  ok: "Service disponible",
  unavailable: "Service indisponible",
  pending: "Vérification en cours…",
  retry: "Vérifier à nouveau",
  help: "Aide",
  api: "Guide API",
  diagnose: "Vérifier la disponibilité",
  steps:
    "1. Ouvrez État du service. 2. Sélectionnez Vérifier à nouveau. Si le service reste indisponible, contactez votre administrateur.",
  health:
    "Accès public, sans paramètres ni corps. Le service répond 200 (ok) ou 503 (unavailable) selon la disponibilité de PostgreSQL et pgvector.",
};
export const en: typeof fr = {
  status: "Service status",
  ok: "Service available",
  unavailable: "Service unavailable",
  pending: "Checking…",
  retry: "Check again",
  help: "Help",
  api: "API guide",
  diagnose: "Check availability",
  steps:
    "1. Open Service status. 2. Select Check again. If the service remains unavailable, contact your administrator.",
  health:
    "Public access, no parameters or body. Returns 200 (ok) or 503 (unavailable) depending on PostgreSQL and pgvector availability.",
};
export function browserLocale(locale: string) {
  return locale.toLowerCase().split("-")[0] === "en" ? "en" : "fr";
}
export function Brand() {
  return (
    <div className="brand">
      <span>
        <Layers size={21} />
      </span>
      Corporate RAG
    </div>
  );
}
export function Status({ lang, page }: { lang: "fr" | "en"; page: string }) {
  const t = lang === "fr" ? fr : en;
  const [status, setStatus] = useState<
    components["schemas"]["Health"]["status"] | "pending"
  >("pending");
  async function check() {
    setStatus("pending");
    try {
      const r = await fetch("/api/v1/health", {
        signal: AbortSignal.timeout(6000),
      });
      setStatus(
        r.ok && (await r.json()).status === "ok" ? "ok" : "unavailable",
      );
    } catch {
      setStatus("unavailable");
    }
  }
  useEffect(() => {
    void check();
  }, []);
  return (
    <main className="center">
      <div className="compact">
        <Brand />
        <section className="panel">
          {page === "/docs/api" ? (
            <>
              <h1>{t.api}</h1>
              <h2>GET /api/v1/health</h2>
              <p>{t.health}</p>
              <pre>curl "$BASE_URL/api/v1/health"</pre>
              <a href="/api/v1/openapi.json">OpenAPI</a>
            </>
          ) : page === "/aide" ? (
            <>
              <h1>{t.diagnose}</h1>
              <p>{t.steps}</p>
              <a href={`/guide/status-${lang}-desktop.png`}>
                <img
                  style={{ width: "100%" }}
                  alt={t.ok}
                  src={`/guide/status-${lang}-mobile.png`}
                />
                {t.status}
              </a>
            </>
          ) : (
            <>
              <h1>{t.status}</h1>
              <p className={status} role="status">
                {status === "ok" ? (
                  <CircleCheck />
                ) : status === "unavailable" ? (
                  <AlertCircle />
                ) : null}
                {t[status]}
              </p>
              <button
                className="primary"
                onClick={check}
                disabled={status === "pending"}
              >
                <RefreshCw />
                {t.retry}
              </button>
            </>
          )}
        </section>
        <nav>
          {page !== "/status" && page !== "/" && (
            <a href="/status">{t.status}</a>
          )}{" "}
          {page !== "/aide" && <a href="/aide">{t.help}</a>}{" "}
          {page !== "/docs/api" && <a href="/docs/api">{t.api}</a>}
        </nav>
      </div>
    </main>
  );
}
