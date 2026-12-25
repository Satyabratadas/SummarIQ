import { describe, expect, it } from "vitest";
import type { Summary } from "./api";
import { aspects, isOverview, outlineOf, type Overview, symbolTable } from "./overview";

const say = (text: string) => [{ text, sources: [1], warning: null }];

function summary(symbols: [string, string][], rest: Partial<Summary> = {}): Summary {
  return {
    title: "T", tldr: say("Short."),
    important_equations: symbols.length
      ? [{ latex: "a", symbols: symbols.map(([symbol, meaning]) => ({ symbol, meaning })) }]
      : [],
    ...rest,
  };
}

function overview(first: Summary, second: Summary): Overview {
  const paper = { title: "T", url: null, source_type: "pdf" };
  return { kind: "overview", reason: "R", papers: [paper, paper], summaries: [first, second] };
}

describe("symbolTable", () => {
  it("finds a symbol that both papers use, however it is typed", () => {
    const { both, only } = symbolTable(overview(
      summary([["$x_{t}$", "a point"], ["$K$", "camera"], ["$ x_t $", "A point"], ["$x_t$", "a state"]]),
      summary([["\\(x_t\\)", "an input"], ["$\\mathbf{K}$", "kernel"]]),
    ));
    expect(both).toEqual([{ symbol: "$x_{t}$", meanings: [["a point", "a state"], ["an input"]] }]);
    // Bold can be another thing, so it is not taken for the same symbol.
    expect(only.map((rows) => rows.map((row) => row.symbol))).toEqual([["$K$"], ["$\\mathbf{K}$"]]);
  });
  it("takes a list of symbols apart, but not a function", () => {
    const { both, only } = symbolTable(overview(
      summary([["$W_1, W_2$", "weights"], ["$d(x, y)$", "distance"], ["$\\{a, b\\}$", "a pair"]]),
      summary([["$W_2$", "matrix"]]),
    ));
    expect(both).toEqual([{ symbol: "$W_2$", meanings: [["weights"], ["matrix"]] }]);
    expect(only[0].map((row) => row.symbol)).toEqual(["$W_1$", "$d(x, y)$", "$\\{a, b\\}$"]);
  });
  it("does not confuse commands with the letters in them", () => {
    const { both } = symbolTable(overview(summary([["$\\lambda$", "a"]]), summary([["$\\leftarrow$", "b"], ["$l$", "c"]])));
    expect(both).toEqual([]);
  });
});

describe("aspects", () => {
  it("lists what at least one paper has", () => {
    const data = overview(summary([], { results: say("R") }), summary([], { abstract_summary: "old" }));
    expect(aspects(data).map((a) => a.id)).toEqual(["tldr", "results"]);
    expect(outlineOf(data).map((part) => part.id)).toEqual(["overview", "aspect-tldr", "aspect-results"]);
    expect(isOverview(data)).toBe(true);
  });
});
