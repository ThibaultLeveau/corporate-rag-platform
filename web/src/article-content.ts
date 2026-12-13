// The editor never resolves user-authored image URLs. Only server-owned
// resources under the active draft or the published version can be requested.
export function mediaURL(base: string, src: unknown) {
  if (typeof src !== "string" || !/^media\/[a-f0-9]{64}$/.test(src)) return;
  return base + "/images/" + src.slice(6);
}
export function safeHref(value: string) {
  if (
    !/^https:\/\//i.test(value) ||
    value.length > 2048 ||
    /[\s\\]/.test(value)
  )
    return false;
  try {
    const url = new URL(value);
    return !!url.hostname && !url.username && !url.password;
  } catch {
    return false;
  }
}
export function safeMarkdown(source: string) {
  // No raw HTML tokens can enter the Markdown library's DOM parser.
  return source.replace(/<(?!br>)/g, "&lt;");
}
