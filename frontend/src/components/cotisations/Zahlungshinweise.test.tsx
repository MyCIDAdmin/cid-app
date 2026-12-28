import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as api from "../../api/zahlungshinweise";
import ZahlungsverbindungPage from "../../pages/admin/ZahlungsverbindungPage";
import { useAuthStore } from "../../store/authStore";
import { renderWithProviders } from "../../test/renderWithProviders";
import type { ErinnerungsRegel, Zahlungsverbindung } from "../../types/zahlungshinweis";
import PaymentInstructions from "../ui/PaymentInstructions";
import ErinnerungsRegeln from "./ErinnerungsRegeln";
import ZahlungshinweisDialog from "./ZahlungshinweisDialog";

vi.mock("../../api/zahlungshinweise");
const mock = vi.mocked(api);

const REGEL: ErinnerungsRegel = {
  art: "evenement",
  aktiv: false,
  faellig_tage: 7,
  tage_vor: [2],
  tage_nach: [2, 7],
  updated_at: "2026-12-28T10:00:00Z",
};
const VERBINDUNG: Zahlungsverbindung = {
  kontoinhaber: "Verein",
  iban: "DE38100900002891490006",
  bic: "",
  bank: "",
  paypal_email: "kasse@example.org",
  paypal_hinweis_de: "Hinweis DE",
  paypal_hinweis_fr: "Hinweis FR",
  qr_bank_url: "",
  qr_paypal_url: "",
  paypal_modus: "sandbox",
  paypal_client_id: "",
  paypal_webhook_id: "",
  paypal_secret_gesetzt: false,
  paypal_quelle: "fehlt",
  updated_at: "2026-12-28T10:00:00Z",
};

function alsRolle(role: string) {
  useAuthStore.setState({ user: { id: "1", role } as never, isAuthenticated: true });
}

beforeEach(() => {
  vi.resetAllMocks();
  mock.listZahlungshinweise.mockResolvedValue([]);
  mock.listErinnerungsregeln.mockResolvedValue([REGEL]);
  mock.getZahlungsverbindung.mockResolvedValue(VERBINDUNG);
  mock.getZahlungsdaten.mockResolvedValue({ ...VERBINDUNG, iban: "DE38 1009" });
});

describe("ZahlungshinweisDialog", () => {
  it("sendet die Nachricht und zeigt das Ergebnis je Gruppe", async () => {
    mock.sendeZahlungshinweise.mockResolvedValue({ a: "gesendet", b: "gesperrt" });
    renderWithProviders(
      <ZahlungshinweisDialog quelle="cotisation" objekte={["a", "b"]} onClose={() => {}} />,
    );
    fireEvent.change(screen.getByLabelText("zahlungshinweis.nachricht"), {
      target: { value: " Bitte bald " },
    });
    fireEvent.click(screen.getByRole("button", { name: "zahlungshinweis.senden" }));
    const ergebnis = within(await screen.findByRole("status"));
    expect(mock.sendeZahlungshinweise).toHaveBeenCalledWith({
      quelle: "cotisation",
      objekte: ["a", "b"],
      nachricht: "Bitte bald",
    });
    expect(ergebnis.getByText("zahlungshinweis.ergebnis.gesendet")).toBeInTheDocument();
    expect(ergebnis.getByText("zahlungshinweis.ergebnis.gesperrt")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "zahlungshinweis.senden" })).toBeNull();
  });
});

describe("ErinnerungsRegeln", () => {
  it("speichert mehrere Tage und lehnt ungültige Eingaben ab", async () => {
    mock.aendereErinnerungsregel.mockResolvedValue({ ...REGEL, aktiv: true, tage_vor: [7, 2] });
    renderWithProviders(<ErinnerungsRegeln modifiable />);
    const name = "erinnerungsregeln.art.evenement";
    fireEvent.click(await screen.findByRole("checkbox", { name }));
    const vor = screen.getByLabelText(`${name}: erinnerungsregeln.vor`);
    const speichern = screen.getByRole("button", { name: `${name}: erinnerungsregeln.speichern` });

    fireEvent.change(vor, { target: { value: "zwei" } });
    expect(speichern).toBeDisabled();
    expect(screen.getByText("erinnerungsregeln.ungueltig")).toBeInTheDocument();

    fireEvent.change(vor, { target: { value: "2, 7" } });
    fireEvent.click(speichern);
    await waitFor(() => expect(vor).toHaveValue("7, 2"));
    expect(mock.aendereErinnerungsregel).toHaveBeenCalledWith("evenement", {
      aktiv: true,
      faellig_tage: 7,
      tage_vor: [2, 7],
      tage_nach: [2, 7],
    });
  });

  it("ist ohne Schreibrecht gesperrt", async () => {
    renderWithProviders(<ErinnerungsRegeln modifiable={false} />);
    expect(await screen.findByRole("checkbox")).toBeDisabled();
  });
});

describe("ZahlungsverbindungPage", () => {
  it("App-Administrator : neue IBAN nur nach Rückfrage, nur geänderte Felder", async () => {
    alsRolle("super_admin");
    const frage = vi.spyOn(window, "confirm").mockReturnValueOnce(false).mockReturnValue(true);
    mock.aendereZahlungsverbindung.mockResolvedValue({ ...VERBINDUNG, iban: "FR1" });
    renderWithProviders(<ZahlungsverbindungPage />);
    const iban = await screen.findByLabelText("zahlungsverbindung.feld.iban");
    fireEvent.change(iban, { target: { value: "FR1" } });
    const speichern = screen.getByRole("button", { name: "zahlungsverbindung.speichern" });
    fireEvent.click(speichern);
    expect(mock.aendereZahlungsverbindung).not.toHaveBeenCalled();
    fireEvent.click(speichern);
    await waitFor(() =>
      expect(mock.aendereZahlungsverbindung).toHaveBeenCalledWith({ iban: "FR1" }),
    );
    expect(frage).toHaveBeenCalledTimes(2);
  });

  it("lädt ein QR-Bild hoch und warnt, dass eine neue IBAN es entfernt", async () => {
    alsRolle("super_admin");
    const frage = vi.spyOn(window, "confirm").mockReturnValue(false);
    mock.setzeQrBild.mockResolvedValue({ ...VERBINDUNG, qr_bank_url: "https://bild/qr.png" });
    renderWithProviders(<ZahlungsverbindungPage />);
    const datei = new File(["x"], "qr.png", { type: "image/png" });
    fireEvent.change(await screen.findByLabelText("zahlungsverbindung.qr.bank"), {
      target: { files: [datei] },
    });
    expect(await screen.findByRole("img")).toHaveAttribute("src", "https://bild/qr.png");
    expect(mock.setzeQrBild).toHaveBeenCalledWith("bank", datei);

    fireEvent.change(screen.getByLabelText("zahlungsverbindung.feld.iban"), {
      target: { value: "FR1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "zahlungsverbindung.speichern" }));
    expect(frage.mock.calls[0][0]).toContain("zahlungsverbindung.qr.wird_entfernt");
    expect(mock.aendereZahlungsverbindung).not.toHaveBeenCalled();
  });

  it("Finanzdirektor sieht die Daten, kann sie aber nicht ändern", async () => {
    alsRolle("dir_financier");
    renderWithProviders(<ZahlungsverbindungPage />);
    expect(await screen.findByLabelText("zahlungsverbindung.feld.iban")).toBeDisabled();
    expect(screen.getByLabelText("zahlungsverbindung.feld.secret")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "zahlungsverbindung.speichern" })).toBeNull();
  });
});

describe("PaymentInstructions", () => {
  it("zeigt Kontodaten aus der App und den Verwendungszweck", async () => {
    renderWithProviders(<PaymentInstructions mode="virement_sepa" referenz="CID-1234" />);
    expect(await screen.findByText("DE38 1009")).toBeInTheDocument();
    expect(screen.getByText("CID-1234")).toBeInTheDocument();
  });

  it("zeigt das passende QR-Bild nur, wenn eines hinterlegt ist", async () => {
    mock.getZahlungsdaten.mockResolvedValue({
      ...VERBINDUNG,
      qr_paypal_url: "https://bild/pp.png",
    });
    const { unmount } = renderWithProviders(<PaymentInstructions mode="paypal" />);
    expect(await screen.findByRole("img")).toHaveAttribute("src", "https://bild/pp.png");
    unmount();
    renderWithProviders(<PaymentInstructions mode="virement_sepa" />);
    await screen.findByText(VERBINDUNG.iban);
    expect(screen.queryByRole("img")).toBeNull();
  });

  it("zeigt bei einem Ladefehler keine veralteten Kontodaten", async () => {
    mock.getZahlungsdaten.mockRejectedValue(new Error("x"));
    renderWithProviders(<PaymentInstructions mode="virement_sepa" />);
    expect(await screen.findByText("paiement_instructions.fehlt")).toBeInTheDocument();
  });
});
