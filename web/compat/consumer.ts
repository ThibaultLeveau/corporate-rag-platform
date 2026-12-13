/** No current contract, extensions or custom version negotiation in this program. */
import assert from "node:assert/strict";
import { setTimeout as delay } from "node:timers/promises";
import createClient from "openapi-fetch";
import type { components, paths } from "./schema.js";

type Version = components["schemas"]["Version"];
const states: Record<Version["state"], number> = {
  pending: 1,
  indexing: 2,
  ready: 3,
  failed: 4,
};
const formats: Record<Version["format"], number> = {
  pdf: 1,
  docx: 2,
  md: 3,
  txt: 4,
};
function check(row: Version) {
  // A generated union alone does not reject unknown values at runtime.
  assert(Object.hasOwn(formats, row.format), "Unknown V1 format");
  assert(Object.hasOwn(states, row.state), "Unknown V1 state");
}

const baseUrl = process.env.BASE_URL;
const password = process.env.TEST_PASSWORD;
assert(
  baseUrl === "http://127.0.0.1:18417" || baseUrl === "http://127.0.0.1:18521",
);
assert(password);
const api = createClient<paths>({
  baseUrl,
  fetch: (request) =>
    fetch(request, { signal: AbortSignal.timeout(10000), redirect: "error" }),
});
const login = await api.POST("/api/v1/session", {
  body: { email: "camille@fr-mobile.legacy.atlas.example.com", password },
});
const cookie = login.response.headers
  .getSetCookie()
  .find((c) => c.startsWith("corporate="))
  ?.split(";")[0];
const account = login.data;
assert(cookie && account?.selected);
api.use({
  onRequest({ request }) {
    request.headers.set("Cookie", cookie);
    if (request.method !== "GET")
      request.headers.set("X-CSRF-Token", account.csrf);
  },
});
const params = { path: { org_id: account.selected } };
const docs = "/api/v1/organizations/{org_id}/documents";
const item = "/api/v1/organizations/{org_id}/documents/{document_id}";
const versions =
  "/api/v1/organizations/{org_id}/documents/{document_id}/versions";
const file =
  "/api/v1/organizations/{org_id}/documents/{document_id}/versions/{version}/file";
function target(document_id: string) {
  return { path: { ...params.path, document_id } };
}
function source(document_id: string, version = 1) {
  return { path: { ...params.path, document_id, version } };
}

try {
  const text = "Incident P1 : 15 minutes.";
  const body: components["schemas"]["Publication"] = {
    title: "Support",
    format: "txt",
    content: Buffer.from(text).toString("base64"),
  };
  const upload = await api.POST(docs, { params, body });
  assert.equal(upload.response.status, 202);
  assert(upload.data);
  const own = target(upload.data.id);
  const deadline = Date.now() + 25000;
  for (;;) {
    const row = (await api.GET(item, { params: own })).data;
    assert(row);
    check(row.latest);
    if (row.published === 1) break;
    assert(row.latest.state !== "failed" && Date.now() < deadline);
    await delay(250);
  }
  const listing = (await api.GET(docs, { params })).data;
  assert(listing && listing.total === 3);
  for (const doc of listing.items) {
    check(doc.latest);
    const history = (await api.GET(versions, { params: target(doc.id) })).data;
    assert(history?.length === 1 && history[0]);
    check(history[0]);
    assert.equal(history[0].state, doc.latest.state);
    const result = await api.GET(file, {
      params: source(doc.id),
      parseAs: "text",
    });
    if (doc.title === "Invoice") {
      assert.equal(doc.latest.state, "pending");
      assert.equal(result.response.status, 404);
    } else {
      assert.equal(doc.latest.format, "txt");
      assert.equal(result.response.status, 200);
      assert(result.data);
      if (doc.title === "Catalogue") {
        assert(
          result.data.includes("149 € HT") && !result.data.includes("MASKED"),
        );
        assert(
          result.response.headers.get("content-disposition")?.endsWith(".txt"),
        );
      } else assert.equal(result.data, text);
    }
  }
  const query = { question: "Quel délai pour un incident P1 ?" };
  const hits = (
    await api.POST("/api/v1/organizations/{org_id}/search", {
      params,
      body: query,
    })
  ).data;
  assert(hits?.some((hit) => hit.document_id === upload.data.id));
  const answer = (
    await api.POST("/api/v1/organizations/{org_id}/answers", {
      params,
      body: query,
    })
  ).data;
  const turn = answer?.turns[0];
  const citation = turn?.citations[0];
  assert(citation && turn.answer?.includes("15 minutes"));
  const reference = await api.GET(
    "/api/v1/organizations/{org_id}/citations/{passage_id}",
    { params: { path: { ...params.path, passage_id: citation } } },
  );
  assert.equal(reference.data?.document_id, upload.data.id);
  assert.equal(reference.data?.body, text);
} finally {
  assert((await api.DELETE("/api/v1/session")).response.ok);
}
assert.equal((await api.GET(docs, { params })).response.status, 401);
console.log(
  "Verified generated V1 client, mixed formats, review, citation, download and denials",
);
