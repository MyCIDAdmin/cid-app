import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import VerpixelnDialog from "./VerpixelnDialog";

function ziehe(flaeche: HTMLElement, von: [number, number], bis: [number, number]) {
  // jsdom kennt bei Pointer-Ereignissen keine Koordinaten, ein MouseEvent gleichen Namens schon.
  const melde = (typ: string, [clientX, clientY]: [number, number]) =>
    fireEvent(flaeche, new MouseEvent(typ, { bubbles: true, clientX, clientY }));
  melde("pointerdown", von);
  melde("pointermove", bis);
  melde("pointerup", bis);
}

describe("VerpixelnDialog", () => {
  it("meldet gezogene Rahmen als Anteile des Bildes und verwirft versehentliche Klicks", () => {
    const onSpeichern = vi.fn();
    renderWithProviders(
      <VerpixelnDialog
        src="x.jpg"
        laeuft={false}
        fehler={false}
        onSpeichern={onSpeichern}
        onClose={vi.fn()}
      />,
    );
    const knopf = screen.getByRole("button", { name: "verpixeln.speichern" });
    expect(knopf).toBeDisabled();
    const flaeche = screen.getByTestId("verpixeln-flaeche");
    flaeche.getBoundingClientRect = () => ({ left: 0, top: 0, width: 200, height: 100 }) as DOMRect;
    ziehe(flaeche, [20, 20], [20, 20]);
    expect(screen.queryByTestId("verpixelt")).not.toBeInTheDocument();
    ziehe(flaeche, [100, 50], [50, 25]);
    fireEvent.click(knopf);
    expect(onSpeichern).toHaveBeenCalledWith([{ x: 0.25, y: 0.25, b: 0.25, h: 0.25 }]);
  });
});
