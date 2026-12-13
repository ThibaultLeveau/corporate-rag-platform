import { Failure, type Model } from "./client";

export type LocalFile = { file: File; path: string };
export type LocalSet = { files: LocalFile[]; zip: boolean };
export const maximumSize = 8388608;
const binaryCap = 64 * 1024 ** 2;

async function fingerprint(file: File) {
  // SubtleCrypto has no incremental digest. Never materialize the whole
  // large original, even for a resumed selection with the same path.
  if (file.size <= 1024 ** 2) return checksum(await file.arrayBuffer());
  const { sha256 } = await import("@noble/hashes/sha2.js");
  const hash = sha256.create();
  const part = 1024 ** 2;
  for (let offset = 0; offset < file.size; offset += part) {
    hash.update(
      new Uint8Array(await file.slice(offset, offset + part).arrayBuffer()),
    );
  }
  return Array.from(hash.digest(), (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
}

export async function checksum(bytes: ArrayBuffer) {
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(hash), (byte) =>
    byte.toString(16).padStart(2, "0"),
  ).join("");
}

export async function contents(bytes: ArrayBuffer) {
  return await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",")[1] ?? "");
    reader.onerror = () => reject(new Failure("invalid_file"));
    reader.readAsDataURL(new Blob([bytes]));
  });
}

export async function payload(file: File) {
  if (!file.size || file.size > maximumSize)
    throw new Failure("too_large_file");
  const bytes = await file.arrayBuffer();
  return { sha256: await checksum(bytes), content: await contents(bytes) };
}

export function asFiles(files: File[]): LocalFile[] {
  return files
    .map((file) => ({
      file,
      path: (file.webkitRelativePath || file.name).normalize("NFC"),
    }))
    .sort((a, b) => (a.path < b.path ? -1 : a.path > b.path ? 1 : 0));
}

export function dropped(data: DataTransfer): Promise<LocalSet> {
  const files = Array.from(data.files);
  // Browser drag data is readable only during the synchronous drop handler.
  const entries = Array.from(data.items)
    .filter((i) => i.kind === "file")
    .map((i) => i.webkitGetAsEntry?.());
  if (!entries.some((i) => i?.isDirectory)) {
    return Promise.resolve({
      files: asFiles(files),
      zip: files.length === 1 && /\.zip$/i.test(files[0]?.name ?? ""),
    });
  }
  const output: LocalFile[] = [];
  let folders = 0;
  async function visit(
    entry: FileSystemEntry | null,
    prefix: string,
    depth: number,
  ): Promise<void> {
    if (!entry) throw new Failure("invalid_file");
    if (entry instanceof FileSystemFileEntry) {
      if (output.length >= 500) throw new Failure("import_limit");
      const file = await new Promise<File>((resolve, reject) =>
        entry.file(resolve, reject),
      );
      output.push({ file, path: (prefix + file.name).normalize("NFC") });
    } else if (entry instanceof FileSystemDirectoryEntry) {
      if (++folders > 1500 || depth >= 12) throw new Failure("folder_depth");
      const reader = entry.createReader();
      for (;;) {
        const children = await new Promise<FileSystemEntry[]>(
          (resolve, reject) => reader.readEntries(resolve, reject),
        );
        if (!children.length) return;
        for (const child of children)
          await visit(child, prefix + entry.name + "/", depth + 1);
      }
    } else throw new Failure("invalid_file");
  }
  return (async () => {
    for (const entry of entries) await visit(entry, "", 0);
    if (!output.length) throw new Failure("invalid_file");
    return { files: output, zip: false };
  })();
}

export async function manifest(
  files: LocalFile[],
  limits: Model["BatchLimits"],
) {
  if (
    !files.length ||
    files.length > limits.batch_files ||
    files.reduce((total, x) => total + x.file.size, 0) >
      limits.batch_mib * 1024 ** 2
  )
    throw new Failure("import_limit");
  const items: Model["Entry"][] = [];
  for (const { file, path } of files) {
    if (file.size > binaryCap) throw new Failure("binary_limit");
    items.push({
      path,
      size: file.size,
      sha256: await fingerprint(file),
    });
  }
  return items;
}

// A resume may contain files already submitted. Reattach only a matching
// relative path or a uniquely identifiable, unchanged leaf.
export async function reconnect(
  items: Model["ImportItem"][],
  files: LocalFile[],
) {
  const waiting = items.filter((i) => i.state === "waiting");
  const matches = new Map<string, File>();
  for (const { file, path } of files) {
    if (file.size > binaryCap) continue;
    const same = waiting.filter(
      (i) =>
        i.size === file.size &&
        (i.path === path ||
          (!path.includes("/") && i.path.endsWith("/" + path))),
    );
    if (!same.length) continue;
    const hash = await fingerprint(file);
    const exact = same.filter((i) => i.sha256 === hash);
    const candidate =
      exact.find((i) => i.path === path) ??
      (exact.length === 1 ? exact[0] : undefined);
    if (candidate) matches.set(candidate.path, file);
  }
  if (!matches.size) throw new Failure("resume_mismatch");
  return matches;
}
