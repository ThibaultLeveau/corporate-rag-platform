import createClient from "openapi-fetch";
import type { components, paths } from "./contract";
import { useEffect, useRef, useState } from "react";
export type Model = components["schemas"];
export function versionDetails(
  version: Model["Version"],
): Model["VersionDetails"] {
  return version.details ?? version;
}
export type Profile = Model["Profile"];
export type Org = Model["Membership"];
export type Update = (profile: Profile | null) => void;
export type Kind = "branches" | "teams";
export function params(org_id: string) {
  return { path: { org_id } };
}
let csrf = "";
export function session(p: Profile | null) {
  csrf = p?.csrf ?? "";
}
export const api = createClient<paths>({
  fetch: (request) =>
    fetch(request, { signal: AbortSignal.timeout(35000), cache: "no-store" }),
});
api.use({
  onRequest({ request }) {
    if (csrf && request.method !== "GET")
      request.headers.set("X-CSRF-Token", csrf);
  },
});

export class Failure extends Error {}
export async function read<T>(
  request: Promise<{ data?: T; error?: { code: string } }>,
): Promise<T> {
  const { data, error } = await request;
  if (data === undefined) {
    if (error?.code === "unauthorized")
      window.dispatchEvent(new Event("expired"));
    throw new Failure(error?.code ?? "unavailable");
  }
  return data;
}
export function reason(e: unknown) {
  return e instanceof Failure ? e.message : "unavailable";
}
// The form owns the UUID only while a response is missing. A different
// selection starts a new intent. Never persist the request or replay it automatically.
export function useRequestKey() {
  const pending = useRef(new Map<string, { signature: string; key: string }>());
  return async function submit<T>(
    slot: string,
    input: object,
    send: (header: { "Idempotency-Key": string }) => Promise<T>,
  ): Promise<T> {
    const signature = JSON.stringify(input);
    const previous = pending.current.get(slot);
    const key =
      previous?.signature === signature ? previous.key : crypto.randomUUID();
    pending.current.set(slot, { signature, key });
    try {
      const result = await send({ "Idempotency-Key": key });
      pending.current.delete(slot);
      return result;
    } catch (error) {
      if (error instanceof Failure) throw error;
      throw new Failure("deliveryUnknown");
    }
  };
}

export function useWork() {
  const [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [notice, setNotice] = useState("");
  async function run(action: () => Promise<void>) {
    if (busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
    } catch (e) {
      setError(reason(e));
    } finally {
      setBusy(false);
    }
  }
  return {
    error,
    busy,
    notice,
    run,
    report: (exception: unknown) => setError(reason(exception)),
    setNotice,
    clear: () => {
      setNotice("");
      setError("");
    },
  };
}
export function useLoad<T>(loader: () => Promise<T>, key: string) {
  const [value, setValue] = useState<T>(),
    [error, setError] = useState(""),
    [version, refresh] = useState(0),
    [loaded, remember] = useState<string>();
  useEffect(() => {
    let active = true;
    setError("");
    loader()
      .then((data) => {
        if (active) {
          remember(key);
          setValue(data);
        }
      })
      .catch((e) => {
        if (active) {
          setValue(undefined);
          setError(reason(e));
        }
      });
    return () => {
      active = false;
    };
  }, [version, key]);
  // Don't show results from a previous scope while its replacement is loading.
  return {
    value: loaded === key ? value : undefined,
    setValue,
    error,
    reload: () => refresh((n) => n + 1),
  };
}
