import { test, expect, vi } from "vitest";
import { asFiles, manifest, reconnect, checksum } from "./import-files";
import type { Model } from "./client";

const limits = { file_mib: 8, batch_mib: 256, batch_files: 100 };
const original = new File(["trusted"], "Atlas.txt");
const altered = new File(["changed"], "Atlas.txt");
function waiting(path: string, sha256: string): Model["ImportItem"] {
  return {
    path,
    title: "Atlas",
    sha256,
    size: original.size,
    received_bytes: 0,
    state: "waiting",
    position: 1,
    version: null,
    collision: null,
    existing_document: null,
    existing_version: null,
    existing_title: null,
    replaceable: false,
    identical: false,
    related_path: null,
    error: null,
    document_id: null,
  };
}
test("a resumed upload needs a unique path and intact bytes", async () => {
  const entries = await manifest(asFiles([original]), limits);
  const first = waiting("A/Atlas.txt", entries[0]?.sha256 ?? "");
  const peer = waiting("B/Atlas.txt", first.sha256);
  await expect(reconnect([first, peer], asFiles([original]))).rejects.toThrow(
    "resume_mismatch",
  );
  await expect(reconnect([first], asFiles([altered]))).rejects.toThrow(
    "resume_mismatch",
  );
  const files = await reconnect(
    [first, { ...peer, state: "ready" }],
    asFiles([original]),
  );
  expect(files.size).toBe(1);
  expect(files.get(first.path)).toBe(original);
  const addressed = await reconnect(
    [first, peer],
    [{ path: peer.path, file: original }],
  );
  expect([...addressed.keys()]).toEqual([peer.path]);
});
test("manifest limits apply before reading file bodies", async () => {
  await expect(
    manifest(asFiles([original, altered]), { ...limits, batch_files: 1 }),
  ).rejects.toThrow("import_limit");
  const file = new File([new Uint8Array(1024 ** 2 + 1)], "Long.csv");
  await expect(
    manifest(asFiles([file]), { ...limits, batch_mib: 1 }),
  ).rejects.toThrow("import_limit");
});

test("large manifests and resume use bounded reads with the same SHA-256", async () => {
  const bytes = new Uint8Array(9 * 1024 ** 2 + 3);
  bytes.set([42, 43, 44], bytes.length - 3);
  const digest = await checksum(bytes.buffer);
  const pdf = new File([bytes], "Long.pdf");
  const full = vi
    .spyOn(pdf, "arrayBuffer")
    .mockRejectedValue(new Error("full read"));
  const parts = vi.spyOn(pdf, "slice");
  const files = asFiles([pdf]);
  const entries = await manifest(files, { ...limits, file_mib: 64 });
  expect(entries[0]?.sha256).toBe(digest);
  const item = { ...waiting("Long.pdf", digest), size: pdf.size };
  expect((await reconnect([item], files)).get(item.path)).toBe(pdf);
  expect(full).not.toHaveBeenCalled();
  expect(parts).toHaveBeenCalledTimes(20);
  for (const [from, to] of parts.mock.calls)
    expect((to ?? 0) - (from ?? 0)).toBeLessThanOrEqual(1024 ** 2);
});
