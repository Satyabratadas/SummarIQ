import katex from "katex";
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { CHANGES, type Comparison, formula, notation, verdict } from "./compare";
import { CHECKED, PAIRS } from "./papers";
import { parse } from "./text";

const saved: Record<string, Comparison> = JSON.parse(
  readFileSync(new URL("../../../src/examples.json", import.meta.url), "utf8"),
).results;

function check(changes: Partial<Comparison["check"]>): Comparison["check"] {
  return {
    status: "equal", settings: {}, detail: null, assumed: [], projection: false, constant: [], ...changes,
  };
}

describe("verdict", () => {
  it("names every condition", () => {
    expect(verdict(check({ status: "equal when", settings: { "\\lambda": 0 }, constant: ["\\alpha_t"] }))).toEqual([
      "Same results when $\\lambda = 0$",
      "Checked with numbers: both update rules give the same results when $\\lambda = 0$, as long as $\\alpha_t$ stays the same.",
    ]);
    expect(verdict(check({ projection: true, assumed: ["m", "v"] }))[1]).toBe(
      "Checked with numbers: both update rules give the same results, where the projection $\\Pi$ changes nothing. "
      + "This holds only if $m$ and $v$ mean the same in both papers, which nothing proves.",
    );
  });
  it("does not call an unchecked pair the same", () => {
    const [short, long] = verdict(check({ status: "not computed", detail: "The function \\phi is open." }));
    expect(short).toBe("Not checked with numbers");
    expect(long).toBe("The function $\\phi$ is open.");
  });
});

describe("saved examples", () => {
  it.each(PAIRS)("%s and %s can be shown", (first, second) => {
    const data = saved[`${CHECKED[first]}|${CHECKED[second]}`]!;
    const math = [verdict(data.check).join(" "), ...data.notation.map(notation)];
    for (const step of data.steps) {
      expect(["changed", "added", "removed", "not sure", "same"]).toContain(step.status);
      for (const side of [step.first, step.second]) {
        if (side) math.push(formula(side.marked ?? side.latex), formula(side.original), ...side.skipped);
      }
      for (const change of step.changes) {
        expect(CHANGES).toHaveProperty([change.change]);
        math.push(formula(change.latex));
      }
    }
    for (const row of data.symbols) {
      for (const side of [row.first, row.second]) if (side) math.push(formula(side.symbol), side.quote ?? "");
    }
    const broken = math.flatMap(parse).filter(
      (part) => (part.kind === "inline" || part.kind === "display")
        && katex.renderToString(part.value, { throwOnError: false }).includes("katex-error"),
    );
    expect(broken).toEqual([]);
  });
});
