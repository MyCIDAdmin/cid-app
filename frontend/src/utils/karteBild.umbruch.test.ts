import { describe, expect, it } from "vitest";

import { umbrechen } from "./karteBild";

const messen = (t: string) => t.length;

describe("umbrechen", () => {
  it("bricht an Wörtern um und verliert nichts", () => {
    const text = "Mitgliedschaft in der Cellule de Supporters des Club Africain";
    const zeilen = umbrechen(text, 20, messen);
    expect(zeilen.every((z) => z.length <= 20)).toBe(true);
    expect(zeilen.join(" ")).toBe(text);
  });

  it("teilt ein zu langes Wort", () => {
    expect(umbrechen("Überraschungspaket", 8, messen)).toEqual(["Überrasc", "hungspak", "et"]);
  });
});
