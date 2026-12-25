/** Papers and pairs that were opened in this browser. Uploaded files are never stored. */
export interface Recent {
  /** An arXiv ID, or two with a comma for a comparison. */
  id: string;
  title: string;
}

const KEY = "recent";
const MOST = 30;

export function loadRecent(): Recent[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    if (!Array.isArray(saved)) return [];
    return saved.filter((r) => typeof r?.id === "string" && typeof r?.title === "string").slice(0, MOST);
  } catch {
    return [];
  }
}

export function saveRecent(list: Recent[]) {
  try {
    localStorage.setItem(KEY, JSON.stringify(list));
  } catch {
    // No room or not allowed. The list still works until the page is closed.
  }
}

/** The newest first, each one once. An open paper keeps its place, so the list does not jump. */
export function addRecent(list: Recent[], entry: Recent): Recent[] {
  if (list.some((r) => r.id === entry.id)) return list.map((r) => (r.id === entry.id ? entry : r));
  return [entry, ...list].slice(0, MOST);
}
