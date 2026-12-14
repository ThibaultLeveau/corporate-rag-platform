import { test, expect, vi } from "vitest";
import {
  archiveExtension,
  asFiles,
  manifest,
  reconnect,
  checksum,
  evaluateFiles,
  pastedImage,
} from "./import-files";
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
    excluded: false,
    retryable: false,
    cancellable: false,
    related_path: null,
    error: null,
    document_id: null,
  };
}
test("preflight omits hidden metadata and invalid paths before reading any bytes", async () => {
  const unread = new File(["metadata"], ".env");
  const read = vi
    .spyOn(unread, "arrayBuffer")
    .mockRejectedValue(new Error("read"));
  const names = [
    ".secret/data.txt",
    "folder/Thumbs.DB",
    "~$Office.docx",
    "folder/backup.tmp",
    "a.txt~",
    "__MACOSX/secret",
    "folder/.env",
    "desktop.ini",
  ];
  const absolute = [
    "C:/files/A.txt",
    "/var/A.txt",
    "../A.txt",
    "A//B.txt",
    "bad\\path.txt",
    "A/\u202eFile.txt",
  ];
  const policy = {
    limits,
    formats: ["txt", "png", "pdf"],
    large_formats: ["pdf", "png"],
    inline_mib: 8,
    archives: ["zip"],
    archive_mib: limits.file_mib,
  };
  const files = [
    ...names.map((path) => ({ path, file: unread })),
    ...absolute.map((path) => ({ path, file: unread })),
    { path: "Guide.exe", file: unread },
    { path: "Macro.XLSM", file: unread },
    { path: "Documents/Équipe/Atlas.txt", file: original },
  ];
  const checked = evaluateFiles({ files, archive: false }, policy);
  expect(checked.hidden).toBe(names.length);
  expect(checked.invalid).toBe(absolute.length);
  expect(checked.rows[0]?.issue).toBe("unsupported_format");
  expect(checked.rows[1]?.issue).toBe("macros_refused");
  expect(checked.accepted.files.map((f) => f.path)).toEqual([
    "Documents/Équipe/Atlas.txt",
  ]);
  expect(await manifest(checked.accepted.files, limits)).toHaveLength(1);
  await expect(
    manifest([{ path: "/private/A.txt", file: unread }], limits),
  ).rejects.toThrow("path_conflict");
  expect(read).not.toHaveBeenCalled();
});

test("repeated image pastes get local filenames and effective format limits", () => {
  const png = new File(["bytes"], "Clipboard.png", { type: "image/png" });
  const item = pastedImage([png], ["Capture-1.png"]);
  expect(item.files[0]?.path).toBe("Capture-2.png");
  expect(() => pastedImage([original], [])).toThrow("paste_image");
  const long = new File([new Uint8Array(9 * 1024 ** 2)], "A.txt");
  const pdf = new File([long], "A.pdf");
  const policy = {
    limits: { ...limits, file_mib: 64 },
    formats: ["txt", "pdf"],
    large_formats: ["pdf"],
    inline_mib: 8,
    archives: ["zip"],
    archive_mib: limits.file_mib,
  };
  const checked = evaluateFiles(
    { files: asFiles([pdf, long]), archive: false },
    policy,
  );
  expect(checked.rows.map((r) => r.issue)).toEqual([undefined, "file_limit"]);
  expect(checked.accepted.files).toHaveLength(1);
});
test("archive transfers honor the current container limit separately from inline documents", () => {
  expect(archiveExtension("Atlas.TAR.GZ")).toBe("tar.gz");
  expect(archiveExtension("Atlas.TAR")).toBe("tar");
  expect(archiveExtension("Atlas.7Z")).toBe("7z");
  expect(archiveExtension("Équipe.TgZ")).toBe("tgz");
  expect(archiveExtension("G.txt.gz")).toBe("gz");
  expect(archiveExtension("Atlas.gz.exe")).toBeUndefined();
  const file = new File([new Uint8Array(9 * 1024 ** 2)], "A.ZIP");
  const selection = { files: asFiles([file]), archive: true };
  const policy = {
    limits: { ...limits, file_mib: 32 },
    formats: ["pdf"],
    large_formats: ["pdf"],
    inline_mib: 8,
    archives: ["zip"],
    archive_mib: 32,
  };
  expect(evaluateFiles(selection, policy).accepted.files).toHaveLength(1);
  expect(
    evaluateFiles(selection, { ...policy, archive_mib: 8 }).rows[0]?.issue,
  ).toBe("file_limit");
  expect(
    evaluateFiles(selection, { ...policy, archives: [] }).rows[0]?.issue,
  ).toBe("dependency_missing");
});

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
