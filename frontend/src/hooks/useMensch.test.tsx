/** Mensch-Prüfung : Ein vom Handy ausgefülltes verstecktes Feld darf niemanden aussperren. */
import { render, screen, waitFor, fireEvent } from "@testing-library/react";
import { AxiosError, type AxiosResponse } from "axios";
import { beforeEach, expect, it, vi } from "vitest";

import * as authApi from "../api/auth";
import MenschFalle from "../components/auth/MenschFalle";
import { useMensch } from "./useMensch";

vi.mock("../api/auth");
vi.mock("../utils/mensch", () => ({ loeseAufgabe: async () => "7" }));

const abgelehnt = (code: string) =>
  new AxiosError("400", "ERR", undefined, undefined, { data: { code } } as AxiosResponse);

function Formular({ senden }: { senden: (extra: unknown) => Promise<void> }) {
  const { mitPruefung, falle } = useMensch();
  return (
    <>
      <MenschFalle feld={falle} />
      <button onClick={() => void mitPruefung(senden).catch(() => undefined)}>los</button>
    </>
  );
}

beforeEach(() => {
  vi.mocked(authApi.getMenschAufgabe).mockResolvedValue({ aufgabe: "a", bits: 1 });
  // Mindestwartezeit überspringen.
  let zeit = 0;
  vi.spyOn(Date, "now").mockImplementation(() => (zeit += 10_000));
});

it("leert ein automatisch ausgefülltes Feld und versucht es noch einmal", async () => {
  const senden = vi
    .fn()
    .mockRejectedValueOnce(abgelehnt("mensch_pruefung"))
    .mockResolvedValue(undefined);
  const { container } = render(<Formular senden={senden} />);
  const feld = container.querySelector("input")!;
  expect(feld.name).not.toMatch(/web|url|mail|name|city|company/i);
  feld.value = "Chemnitz";
  fireEvent.click(screen.getByText("los"));
  await waitFor(() => expect(senden).toHaveBeenCalledTimes(2));
  expect(senden.mock.calls[0][0]).toMatchObject({ website: "Chemnitz" });
  expect(senden.mock.calls[1][0]).toMatchObject({ website: undefined });
});

it("wiederholt andere Fehler nicht", async () => {
  const senden = vi.fn().mockRejectedValue(abgelehnt("invalid"));
  render(<Formular senden={senden} />);
  fireEvent.click(screen.getByText("los"));
  await waitFor(() => expect(senden).toHaveBeenCalled());
  await new Promise((r) => setTimeout(r, 20));
  expect(senden).toHaveBeenCalledTimes(1);
});
