import { type Claims, type Summary, toClaims } from "./api";
import type { ComparedPaper, Comparison } from "./compare";

/** Two papers next to each other, when their equations have no steps that can be lined up. */
export interface Overview {
  kind: "overview";
  /** Why there is no comparison step by step. */
  reason: string;
  papers: [ComparedPaper, ComparedPaper];
  summaries: [Summary, Summary];
}

export function isOverview(data: Comparison | Overview): data is Overview {
  return "kind" in data && data.kind === "overview";
}

const ASPECTS = [
  ["tldr", "In short"],
  ["problem", "Problem"],
  ["contributions", "Contributions"],
  ["method", "Method"],
  ["results", "Results"],
  ["limitations", "Limitations"],
] as const;

type AspectId = (typeof ASPECTS)[number][0];

export function claimsOf(data: Summary, id: AspectId): Claims {
  return id === "tldr" ? data.tldr ?? data.abstract_summary : data[id];
}

/** What at least one of the two papers says something about. */
export function aspects({ summaries }: Overview): { id: AspectId; title: string }[] {
  return ASPECTS.filter(([id]) => summaries.some((data) => toClaims(claimsOf(data, id)).length))
    .map(([id, title]) => ({ id, title }));
}

export function outlineOf(data: Overview) {
  return [
    { id: "overview", title: "Overview" },
    ...aspects(data).map(({ id, title }) => ({ id: `aspect-${id}`, title })),
    ...(data.summaries.some((s) => s.important_equations?.length) ? [{ id: "aspect-equations", title: "Key equations" }] : []),
  ];
}

export interface Meaning {
  symbol: string;
  meanings: string[];
}

/** The same symbol can be typed in several ways: "$x_{t}$" is "$x_t$". */
function plain(symbol: string) {
  return symbol
    .replace(/\\(?:left|right|displaystyle|,|;|!|:)(?![a-zA-Z])/g, "")
    .replace(/\$|\\[()[\]]/g, "")
    .replace(/([_^])\{(\w|\\[a-zA-Z]+)\}/g, "$1$2")
    .replace(/\s+/g, "");
}

/** "$W_1, W_2$" explains two symbols. The comma in "$d(x, y)$" separates nothing. */
function each(symbols: string) {
  const inner = symbols.trim().match(/^\$([^$]+)\$$/)?.[1];
  if (!inner) return [symbols];
  const parts = [""];
  let depth = 0;
  for (const token of inner.match(/\\[a-zA-Z]+|\\.|[\s\S]/g) ?? []) {
    if (/^\\?[({[]$/.test(token)) depth++;
    if (/^\\?[)}\]]$/.test(token)) depth--;
    if (token === "," && depth === 0) parts.push("");
    else parts[parts.length - 1] += token;
  }
  return parts.filter((part) => part.trim()).map((part) => `$${part.trim()}$`);
}

function symbolsOf(data: Summary) {
  const found = new Map<string, Meaning>();
  const rows = (data.important_equations ?? []).flatMap((e) => e.symbols ?? [])
    .flatMap(({ symbol, meaning }) => each(symbol).map((one) => ({ symbol: one, meaning })));
  for (const { symbol, meaning } of rows) {
    const key = plain(symbol);
    if (!key) continue;
    const known = found.get(key);
    if (!known) found.set(key, { symbol, meanings: [meaning] });
    else if (!known.meanings.some((m) => m.toLowerCase() === meaning.toLowerCase())) known.meanings.push(meaning);
  }
  return found;
}

/** The symbols of the key equations: those that both papers use, and those of one paper only. */
export function symbolTable({ summaries }: Overview) {
  const [first, second] = [symbolsOf(summaries[0]), symbolsOf(summaries[1])];
  return {
    both: [...first].flatMap(([key, one]) => {
      const other = second.get(key);
      return other ? [{ symbol: one.symbol, meanings: [one.meanings, other.meanings] as const }] : [];
    }),
    only: [
      [...first].filter(([key]) => !second.has(key)).map(([, row]) => row),
      [...second].filter(([key]) => !first.has(key)).map(([, row]) => row),
    ] as const,
  };
}
