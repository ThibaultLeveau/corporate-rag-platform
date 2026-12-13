// The control edits wall time in UTC, independent of the workstation zone.
// Retain API precision when a user changes only the assigned contributor.
export function asInput(value: string | null) {
  return value ? new Date(value).toISOString().slice(0, 19) : "";
}

export function instant(value: string, previous: string | null) {
  if (!value) return null;
  const parsed = new Date(value + "Z");
  if (!Number.isFinite(parsed.valueOf()) || parsed.getUTCFullYear() > 9999)
    return value;
  const iso = parsed.toISOString();
  return previous && asInput(previous) === asInput(iso) ? previous : iso;
}
