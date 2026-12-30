import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as api from "../../api/zahlungskorrekturen";
import { renderWithProviders } from "../../test/renderWithProviders";
import type { Zahlungskorrektur } from "../../types/zahlungskorrektur";
import KorrekturKarte from "./KorrekturKarte";
import ZahlungsTeile, { TeilStand } from "./ZahlungsTeile";

vi.mock("../../api/zahlungskorrekturen");

const props = {
  quelle: "cotisation" as const,
  objekt: "c1",
  bezeichnung: "Amel Bekir: CID Plus",
  betrag: "120.00",
  teilBezahlt: "60.00",
  modes: [
    { wert: "virement_sepa", label: "SEPA" },
    { wert: "especes", label: "Bar" },
  ],
  modeStart: "virement_sepa",
};

const korrektur: Zahlungskorrektur = {
  id: "k1",
  quelle: "cotisation",
  objekt_id: "c1",
  membre_name: "Amel Bekir",
  bezeichnung: "CID Plus",
  aktion: "zuruecksetzen",
  begruendung: "Zurückgebucht",
  erhalten: "0.00",
  neu_betrag: null,
  neu_datum: null,
  neu_mode: "",
  teilzahlung_betrag: null,
  vorher: { statut: "payee", betrag: "120.00", datum: "2026-12-01", mode_paiement: "especes" },
  folgen: [
    { art: "mitgliedschaft", name: "CID Plus 2027", zurueck: true },
    { art: "anmeldung_genutzt", name: "Fest", zurueck: false },
  ],
  status: "offen",
  beantragt_von_name: "Fin Anz",
  created_at: "2026-12-30T10:00:00Z",
  entschieden_von_name: "",
  entschieden_am: null,
  entscheidung_grund: "",
  eigene: false,
  darf_entscheiden: true,
};

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(api.listTeilzahlungen).mockResolvedValue([]);
  vi.mocked(api.korrekturVorschau).mockResolvedValue(korrektur.folgen);
});

describe("Teilzahlung", () => {
  it("zeigt den Stand nur, wenn schon etwas bezahlt ist", () => {
    const { rerender } = renderWithProviders(<TeilStand betrag="120.00" teilBezahlt="60.00" />);
    expect(screen.getByText("teilzahlung.fortschritt")).toBeInTheDocument();
    rerender(<TeilStand betrag="120.00" teilBezahlt="0.00" />);
    expect(screen.queryByText("teilzahlung.fortschritt")).toBeNull();
  });

  it("erfasst einen Teil mit Komma-Betrag, aber nie mehr als offen", async () => {
    vi.mocked(api.erfasseTeilzahlung).mockResolvedValue({} as never);
    renderWithProviders(<ZahlungsTeile {...props} zustand="offen" />);
    fireEvent.click(screen.getByText("teilzahlung.knopf"));
    const betrag = screen.getByLabelText("teilzahlung.betrag");
    const speichern = screen.getByText("teilzahlung.speichern");

    fireEvent.change(betrag, { target: { value: "60,01" } });
    expect(screen.getByText("teilzahlung.zu_viel")).toBeInTheDocument();
    expect(speichern).toBeDisabled();

    fireEvent.change(betrag, { target: { value: "12,5" } });
    fireEvent.click(speichern);
    await waitFor(() =>
      expect(vi.mocked(api.erfasseTeilzahlung).mock.calls[0][0]).toMatchObject({
        quelle: "cotisation",
        objekt: "c1",
        betrag: "12.5",
        mode_paiement: "virement_sepa",
      }),
    );
    expect(await screen.findByText("teilzahlung.gespeichert")).toBeInTheDocument();
  });
});

describe("Korrektur beantragen", () => {
  it("zeigt die Folgen und verlangt eine Begründung", async () => {
    vi.mocked(api.beantrageKorrektur).mockResolvedValue(korrektur);
    renderWithProviders(<ZahlungsTeile {...props} zustand="bezahlt" />);
    fireEvent.click(screen.getByText("korrektur.knopf"));
    expect(await screen.findByText("korrektur.folge.mitgliedschaft")).toBeInTheDocument();
    expect(screen.getByText("korrektur.folge.anmeldung_genutzt")).toBeInTheDocument();
    expect(screen.getByText("korrektur.beantragen")).toBeDisabled();

    fireEvent.change(screen.getByLabelText("korrektur.erhalten_frage"), {
      target: { value: "60" },
    });
    fireEvent.change(screen.getByLabelText("korrektur.begruendung"), {
      target: { value: "Nur die Hälfte ist da" },
    });
    fireEvent.click(screen.getByText("korrektur.beantragen"));
    await waitFor(() =>
      expect(vi.mocked(api.beantrageKorrektur).mock.calls[0][0]).toEqual({
        quelle: "cotisation",
        objekt: "c1",
        aktion: "zuruecksetzen",
        begruendung: "Nur die Hälfte ist da",
        erhalten: "60",
      }),
    );
    expect(await screen.findByText("korrektur.beantragt")).toBeInTheDocument();
  });

  it("nimmt eine eigene frische Bestätigung sofort zurück", async () => {
    vi.mocked(api.beantrageKorrektur).mockResolvedValue({
      ...korrektur,
      status: "genehmigt",
      sofort: true,
    });
    renderWithProviders(<ZahlungsTeile {...props} zustand="bezahlt" sofort />);
    fireEvent.click(screen.getByText("korrektur.knopf_sofort"));
    expect(screen.getByText("korrektur.erklaerung_sofort")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("korrektur.aktion.erstattet"));
    expect(screen.getByText("korrektur.erklaerung")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("korrektur.aktion.zuruecksetzen"));
    fireEvent.change(screen.getByLabelText("korrektur.begruendung"), {
      target: { value: "Aus Versehen" },
    });
    fireEvent.click(screen.getByText("korrektur.sofort_senden"));
    expect(await screen.findByText("korrektur.sofort_fertig")).toBeInTheDocument();
  });

  it("bietet bei wartender Korrektur keine zweite an, sondern den Stand", async () => {
    vi.mocked(api.listKorrekturen).mockResolvedValue([
      { ...korrektur, eigene: true, darf_entscheiden: false },
    ]);
    renderWithProviders(<ZahlungsTeile {...props} zustand="bezahlt" korrekturOffen />);
    expect(screen.queryByText("korrektur.knopf")).toBeNull();
    fireEvent.click(screen.getByText("korrektur.wartet"));
    expect(await screen.findByText("korrektur.zurueckziehen")).toBeInTheDocument();
    expect(screen.queryByText("korrektur.genehmigen")).toBeNull();
  });
});

describe("Korrektur entscheiden", () => {
  it("genehmigt mit einem Klick", async () => {
    vi.mocked(api.entscheideKorrektur).mockResolvedValue(korrektur);
    renderWithProviders(<KorrekturKarte korrektur={korrektur} />);
    fireEvent.click(screen.getByText("korrektur.genehmigen"));
    await waitFor(() =>
      expect(api.entscheideKorrektur).toHaveBeenCalledWith("k1", "genehmigen", undefined),
    );
  });

  it("lehnt nur mit Grund ab", async () => {
    vi.mocked(api.entscheideKorrektur).mockResolvedValue(korrektur);
    renderWithProviders(<KorrekturKarte korrektur={korrektur} />);
    fireEvent.click(screen.getByText("korrektur.ablehnen"));
    expect(screen.getByText("korrektur.ablehnen_senden")).toBeDisabled();
    fireEvent.change(screen.getByLabelText("korrektur.grund"), { target: { value: "Falsch" } });
    fireEvent.click(screen.getByText("korrektur.ablehnen_senden"));
    await waitFor(() =>
      expect(api.entscheideKorrektur).toHaveBeenCalledWith("k1", "ablehnen", "Falsch"),
    );
  });
});
