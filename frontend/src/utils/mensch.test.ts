import { describe, expect, it } from "vitest";

import { loeseAufgabe, sha256 } from "./mensch";

const hex = (w: Int32Array) => [...w].map((x) => (x >>> 0).toString(16).padStart(8, "0")).join("");

describe("mensch", () => {
  // Offizielle Prüfwerte (FIPS 180-4), der letzte über zwei Blöcke.
  it.each([
    ["", "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"],
    ["abc", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"],
    [
      "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq",
      "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1",
    ],
  ])("rechnet SHA-256 von %j wie der Server", (text, erwartet) => {
    expect(hex(sha256(text))).toBe(erwartet);
  });

  it("findet eine gültige Lösung", async () => {
    const n = await loeseAufgabe("abc", 10);
    expect(sha256(`abc:${n}`)[0] >>> 22).toBe(0);
  });
});
