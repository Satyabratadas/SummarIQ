import { type Claim, type Claims, type Summary, toClaims } from "./api";

/** One statement, with the place it has in the summary, such as "results-1". */
export interface Chosen {
  id: string;
  claim: Claim;
}

const PARTS = [
  ["problem", "Problem"],
  ["contributions", "Contributions"],
  ["method", "Method"],
  ["results", "Results"],
  ["limitations", "Limitations"],
] as const;

export type PartId = "overview" | (typeof PARTS)[number][0] | "equations" | "sections";

/** The parts that this summary has. Missing limitations are mentioned when the model looked for them. */
export function parts(data: Summary): { id: PartId; title: string }[] {
  const looked = Object.keys(data.passages ?? {}).length > 0;
  return [
    { id: "overview", title: "Overview" },
    ...PARTS.filter(([id]) => toClaims(data[id]).length || (id === "limitations" && looked))
      .map(([id, title]) => ({ id, title })),
    ...(data.important_equations?.length ? [{ id: "equations" as const, title: "Key equations" }] : []),
    ...(data.sections?.length ? [{ id: "sections" as const, title: "Section by section" }] : []),
  ];
}

export function allClaims(data: Summary): Chosen[] {
  const named = (value: Claims, name: string) => toClaims(value).map((claim, i) => ({ id: `${name}-${i}`, claim }));
  return [
    ...named(data.tldr ?? data.abstract_summary, "tldr"),
    ...PARTS.flatMap(([id]) => named(data[id], id)),
    ...(data.important_equations ?? []).flatMap((e, i) => named(e.explanation, `equation-${i}`)),
    ...(data.sections ?? []).flatMap((s, i) => named(s.section_summary, `section-${i}`)),
  ];
}
