import { api, Failure, params, read, useLoad } from "./client";
import { useRefresh } from "./knowledge";

export function useEditorLimit(
  org: string,
  maximum: number,
  file?: Blob,
  active = true,
) {
  const state = useLoad(async () => {
    if (!active) return;
    const policy = await read(
      api.GET("/api/v1/organizations/{org_id}/ingestion/capabilities", {
        params: params(org),
      }),
    );
    return Math.min(maximum, policy.limits.file_mib);
  }, [org, maximum, active].join(":"));
  useRefresh(() => {
    if (active) state.reload();
  }, 30000);
  const oversized =
    !!file && state.value !== undefined && file.size > state.value * 1024 ** 2;
  return {
    ...state,
    oversized,
    allowed: !!file && !!state.value && !oversized,
  };
}

// Keep titles and descriptions in the body. An opaque name avoids copying
// directory or clipboard metadata from a File into Content-Disposition.
export function editorForm(body: { content: Blob | string }) {
  if (!(body.content instanceof Blob)) throw new Failure("invalid_file");
  const form = new FormData();
  for (const [name, value] of Object.entries(body)) {
    if (name === "content" || value == null) continue;
    if (typeof value !== "string" && typeof value !== "number")
      throw new Failure("invalid");
    form.set(name, String(value));
  }
  form.set(
    "content",
    body.content.slice(0, body.content.size, "application/octet-stream"),
    "blob",
  );
  return form;
}
