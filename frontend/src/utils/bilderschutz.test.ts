import { beforeAll, describe, expect, it } from "vitest";

import { initBilderschutz } from "./bilderschutz";

function gesperrt(html: string, art = "contextmenu") {
  document.body.innerHTML = html;
  const e = new Event(art, { bubbles: true, cancelable: true });
  document.querySelector("[data-ziel]")!.dispatchEvent(e);
  return e.defaultPrevented;
}

describe("bilderschutz", () => {
  beforeAll(() => initBilderschutz());

  it("sperrt Rechtsklick und Ziehen bei Bildern und Videos", () => {
    expect(gesperrt("<img data-ziel />")).toBe(true);
    expect(gesperrt("<img data-ziel />", "dragstart")).toBe(true);
    expect(gesperrt("<video data-ziel></video>")).toBe(true);
    expect(gesperrt("<div data-geschuetzt><span data-ziel></span></div>")).toBe(true);
  });

  it("lässt Text, Karten zum Verschieben und erlaubte Bilder in Ruhe", () => {
    expect(gesperrt("<p data-ziel>Text</p>")).toBe(false);
    expect(gesperrt("<div draggable='true' data-ziel></div>", "dragstart")).toBe(false);
    expect(gesperrt("<div data-speichern-erlaubt><img data-ziel /></div>")).toBe(false);
  });
});
