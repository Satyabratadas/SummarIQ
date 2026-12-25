export interface Side {
  latex: string;
  marked: string | null;
  original: string;
  skipped: string[];
  section: string | null;
  page: number | null;
}

export interface Change {
  change: keyof typeof CHANGES;
  latex: string;
  where: string | null;
}

export interface Step {
  symbol: string;
  status: "changed" | "added" | "removed" | "not sure" | "same";
  first: Side | null;
  second: Side | null;
  changes: Change[];
  unsure: string[];
}

export interface SymbolSide {
  symbol: string;
  quote: string | null;
  section: string | null;
  page: number | null;
}

export interface SymbolRow {
  status: string;
  first: SymbolSide | null;
  second: SymbolSide | null;
  reason: string;
}

export interface Comparison {
  papers: [ComparedPaper, ComparedPaper];
  steps: Step[];
  symbols: SymbolRow[];
  notation: { symbol: string; shown: string }[];
  check: {
    status: "equal" | "equal when" | "different" | "not computed";
    settings: Record<string, string | number>;
    detail: string | null;
    assumed: string[];
    projection: boolean;
    constant: string[];
  };
}

export interface ComparedPaper {
  /** Set for an uploaded file, which has no link. */
  file?: string;
  /** The equations were copied from images of a PDF by a language model. */
  by_model?: boolean;
  title: string;
  url: string | null;
  source_type: string;
}

export const CHANGES = {
  "term added": "New term",
  "term removed": "Term gone",
  "factor added": "New factor",
  "factor removed": "Factor gone",
  "function added": "New function around it",
  "function removed": "Function around it gone",
  "index added": "Can now change every step",
  "index removed": "No longer changes every step",
};

/** Inline math. A dollar sign or a line break inside would end it. */
export function formula(latex: string) {
  return `$${latex.replace(/\s+/g, " ").replaceAll("$", "").trim()}$`;
}

function all(symbols: string[]) {
  return symbols.map(formula).join(" and ");
}

/** What the check with numbers found, as [short answer, conditions]. */
export function verdict(check: Comparison["check"]): [string, string] {
  let fixed = check.constant.length ? `, as long as ${all(check.constant)} ${check.constant.length > 1 ? "stay" : "stays"} the same` : "";
  if (check.projection) fixed += `, where the projection ${formula("\\Pi")} changes nothing`;
  if (check.assumed.length) {
    fixed += `. This holds only if ${all(check.assumed)} ${check.assumed.length > 1 ? "mean" : "means"} the same in both papers, which nothing proves`;
  }
  const settings = all(Object.entries(check.settings).map(([name, value]) => `${name} = ${value}`));
  switch (check.status) {
    case "equal":
      return ["Same results", `Checked with numbers: both update rules give the same results${fixed}.`];
    case "equal when":
      return [
        `Same results when ${settings}`,
        `Checked with numbers: both update rules give the same results when ${settings}${fixed}.`,
      ];
    case "different":
      return ["Different results", "Checked with numbers: the two update rules give different results."];
    default:
      return ["Not checked with numbers", plainSymbols(check.detail ?? "")];
  }
}

/** The symbols in a message, such as \phi, as math. */
export function plainSymbols(text: string) {
  return text.replace(/\\[a-zA-Z]+(?:\{[^{}]*\})?(?:_\w)?/g, formula);
}

export function notation(name: { symbol: string; shown: string }) {
  const old = name.symbol;
  return old.startsWith("corrected ")
    ? `the corrected ${formula(old.slice("corrected ".length))} is shown as ${formula(name.shown)}`
    : `${formula(old)} is shown as ${formula(name.shown)}`;
}

export function place(side: { section: string | null; page: number | null }) {
  return [side.section, side.page && `page ${side.page}`].filter(Boolean).join(", ");
}

export const NAMES = ["First paper", "Second paper"] as const;

const GROUPS = [
  ["changed", "What changed"],
  ["added", "New in the second paper"],
  ["removed", "Only in the first paper"],
  ["not sure", "Not sure"],
  ["same", "The same in both"],
] as const;

/** The steps by what happened to them. `number` is the place in `data.steps`. */
export function groups(data: Comparison) {
  return GROUPS.map(([status, title]) => ({
    id: `steps-${status.replace(" ", "-")}`,
    title,
    steps: data.steps.map((step, number) => ({ step, number })).filter(({ step }) => step.status === status),
  })).filter(({ steps }) => steps.length > 0);
}
