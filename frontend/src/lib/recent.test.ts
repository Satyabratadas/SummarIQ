import { afterEach, describe, expect, it, vi } from "vitest";
import { addRecent, loadRecent } from "./recent";

afterEach(() => vi.unstubAllGlobals());

describe("recent papers", () => {
  it("keeps each paper once, without moving it", () => {
    const list = addRecent(addRecent([], { id: "1", title: "A" }), { id: "2", title: "B" });
    expect(list.map((r) => r.id)).toEqual(["2", "1"]);
    expect(addRecent(list, { id: "1", title: "A2" })).toEqual([{ id: "2", title: "B" }, { id: "1", title: "A2" }]);
  });

  it.each([null, "no json", "{}", '[1, {"id": 2}, {"id": "3", "title": "ok"}]'])("survives %s in storage", (saved) => {
    vi.stubGlobal("localStorage", { getItem: () => saved });
    expect(loadRecent()).toEqual(saved?.startsWith("[1") ? [{ id: "3", title: "ok" }] : []);
  });
});
