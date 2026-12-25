import { describe, expect, it } from "vitest";
import { arxivId, otherSource, fileProblem, toClaims } from "./api";
import { closest, parse, sentences } from "./text";

describe("parse", () => {
  it("finds math, notes and escaped signs", () => {
    expect(parse(String.raw`Costs 5\$, 57\% of $W_0$ [citation] and $$a = b$$.`)).toEqual([
      { kind: "text", value: "Costs 5$, 57% of " },
      { kind: "inline", value: "W_0" },
      { kind: "text", value: " " },
      { kind: "note", value: "citation" },
      { kind: "text", value: " and " },
      { kind: "display", value: "a = b" },
      { kind: "text", value: "." },
    ]);
  });
  it("leaves markup from a paper as text", () => {
    expect(parse("<img src=x onerror=alert(1)>")).toEqual([
      { kind: "text", value: "<img src=x onerror=alert(1)>" },
    ]);
  });
});

describe("sentences", () => {
  const passage = "First one. Then $x = 1. Y$ holds. • A point with 3.5 days. Last";
  it("keeps math whole and loses nothing", () => {
    expect(sentences(passage)).toEqual([
      "First one. ", "Then $x = 1. Y$ holds. ", "• A point with 3.5 days. ", "Last",
    ]);
    expect(sentences(passage).join("")).toBe(passage);
  });
});

it("ends a sentence after a formula on its own line", () => {
  expect(sentences("We minimize: $$a = b$$ One drawback is $x$. End")).toEqual([
    "We minimize: $$a = b$$ ", "One drawback is $x$. ", "End",
  ]);
  expect(sentences("Here $$a$$ where b holds.")).toHaveLength(1);
});

describe("closest", () => {
  const options = ["Models are large. ", "Memory drops by 10,000 times in training. ", "We thank everyone."];
  it("picks the sentence with the same words and numbers", () => {
    expect(closest("Training memory falls 10000 times.", options)).toBe(1);
  });
  it("marks nothing when no sentence is close", () => {
    expect(closest("Birds can fly south.", options)).toBe(-1);
  });
});

describe("input", () => {
  it("reads arXiv links", () => {
    expect(arxivId("https://arxiv.org/pdf/1706.03762v7")).toBe("1706.03762v7");
    expect(arxivId("https://arxiv.org/abs/math.GT/0309136")).toBe("math.GT/0309136");
    expect(arxivId(" arXiv:1706.03762V5 [cs.CL]")).toBe("1706.03762v5");
    expect(arxivId("https://doi.org/10.48550/arXiv.2106.09685")).toBe("2106.09685");
    expect(arxivId("hello")).toBeNull();
  });
  it("does not take numbers in other links for an arXiv ID", () => {
    for (const [link, source] of [
      ["https://ieeexplore.ieee.org/document/4385722", "ieeexplore.ieee.org"],
      ["www.nature.com/articles/4385722", "nature.com"],
      ["10.1109/TPAMI.2016.2577031", "a DOI"],
      ["https://doi.org/10.1145/3292500.3330701", "a DOI"],
      ["Attention is all you need", null],
      ["https://arxiv.org/list/cs.CL/recent", null],
    ] as const) {
      expect(arxivId(link)).toBeNull();
      expect(otherSource(link)).toBe(source);
    }
  });
  it("refuses other files before the upload", () => {
    expect(fileProblem(new File(["x"], "a.docx"), 20)).toMatch("PDF");
    expect(fileProblem(new File(["x"], "A.PDF"), 20)).toBeNull();
    const large = new File([new Uint8Array(2 * 1024 * 1024)], "a.pdf");
    expect(fileProblem(large, 1)).toMatch("at most 1 MB");
    expect(fileProblem(large, 2)).toBeNull();
  });
  it("accepts plain text of the T5 backend", () => {
    expect(toClaims("Text")).toEqual([{ text: "Text", sources: [], warning: null }]);
    expect(toClaims(null)).toEqual([]);
  });
});
