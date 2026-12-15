export const maximumSelection = 50;

export function pageSelection(picked: string[], page: string[]) {
  const members = new Set(page);
  const rest = picked.filter((id) => !members.has(id));
  const count = picked.length - rest.length;
  const full = page.length > 0 && count === page.length;
  return {
    checked: full,
    partial: count > 0 && !full,
    exceeds: !full && rest.length + page.length > maximumSelection,
    // Preserve the choice order, even after re-sorting the catalogue.
    next: full ? rest : [...new Set([...picked, ...page])],
  };
}
