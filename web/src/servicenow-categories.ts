import type { Model } from "./client";

export function categoryOptions(
  items: Pick<Model["SelectionOption"], "id" | "parent" | "label">[],
  base: string,
) {
  const all = new Map(items.map((item) => [item.id, item]));
  return items.flatMap((item) => {
    const labels = [item.label],
      seen = new Set([item.id]);
    let parent = item.parent;
    while (parent && parent !== base) {
      const ancestor = all.get(parent);
      if (!ancestor || seen.has(parent) || labels.length >= 20) return [];
      seen.add(parent);
      labels.unshift(ancestor.label);
      parent = ancestor.parent;
    }
    return parent === base ? [{ id: item.id, label: labels.join(" / ") }] : [];
  });
}
