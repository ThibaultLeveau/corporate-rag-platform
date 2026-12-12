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
};
export const en: typeof fr = {
  status: "Service status",
  ok: "Service available",
  unavailable: "Service unavailable",
  pending: "Checking…",
  retry: "Check again",
  help: "Help",
  api: "API guide",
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
export function Status({ lang }: { lang: "fr" | "en" }) {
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
        </section>
        <nav>
          <a href="/aide">{t.help}</a>
          <a href="/docs/api">{t.api}</a>
        </nav>
      </div>
    </main>
  );
}
