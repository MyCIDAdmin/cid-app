import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { GeheimFeld } from "./ui";

const QUELLEN = import.meta.glob("./*.tsx", { query: "?raw", import: "default", eager: true });

describe("GeheimFeld", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("ist für den Browser kein Passwortfeld, zeigt aber Punkte", () => {
    vi.stubGlobal("CSS", { supports: () => true });
    render(<GeheimFeld aria-label="x" />);
    const feld = screen.getByLabelText("x");
    expect(feld).toHaveAttribute("type", "text");
    expect(feld).toHaveAttribute("autocomplete", "off");
    expect(feld.className).toContain("text-security:disc");
  });

  it("zeigt ohne diese CSS-Eigenschaft nie Klartext", () => {
    vi.stubGlobal("CSS", { supports: () => false });
    render(<GeheimFeld aria-label="x" />);
    expect(screen.getByLabelText("x")).toHaveAttribute("type", "password");
  });

  it("wird überall im Tresor benutzt", () => {
    for (const [datei, text] of Object.entries(QUELLEN))
      if (!/ui\.tsx|test/.test(datei))
        expect(text, datei).not.toMatch(/type="password"|"password"/);
  });
});
