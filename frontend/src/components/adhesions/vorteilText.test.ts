import { afterEach, describe, expect, it } from "vitest";

import i18n from "../../i18n";
import { vorteilText, vorteileFuerSpeichern } from "./vorteile";

const vorteil = {
  ordre: 1,
  texte_fr: "Karte",
  uebersetzungen: { texte_fr: { fr: "Carte" } },
};

describe("vorteilText", () => {
  const vorher = i18n.language;
  afterEach(() => {
    i18n.language = vorher;
  });

  it("zeigt den Vorteil in der gewählten Sprache, sonst das Original", () => {
    i18n.language = "fr";
    expect(vorteilText(vorteil)).toBe("Carte");
    i18n.language = "de";
    expect(vorteilText(vorteil)).toBe("Karte");
  });

  it("sendet Übersetzungen beim Speichern nicht mit", () => {
    expect(vorteileFuerSpeichern([vorteil])[0]).toEqual({
      ordre: 1,
      texte_fr: "Karte",
      icone: "",
      ziel: "",
    });
  });
});
