import { fireEvent, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as api from "../../api/datenschutz";
import DatenAbschnitt from "../../components/profil/DatenAbschnitt";
import { useAuthStore } from "../../store/authStore";
import { renderWithProviders } from "../../test/renderWithProviders";
import AdminDatenschutzPage from "./AdminDatenschutzPage";

vi.mock("../../api/datenschutz");
const mock = vi.mocked(api);

const LINA: api.Person = {
  membre: "m1",
  user: "u1",
  name: "Lina P.",
  email: "l@x.de",
  nummer: "CA-2024-001",
  statut: "actif",
  anonym: false,
};
const vorgang = (x: Partial<api.Loeschvorgang>): api.Loeschvorgang => ({
  id: "v1",
  status: "beantragt",
  person: LINA,
  selbst_beantragt: true,
  grund: "",
  beantragt_am: "2026-12-29T10:00:00Z",
  frist: "2027-01-28",
  entschieden_am: null,
  ablehnungsgrund: "",
  restfunde: {},
  archiv_vorhanden: false,
  aufbewahren_bis: null,
  ...x,
});
const vorschau = (x: Partial<api.Vorschau> = {}): api.Vorschau => ({
  person: LINA,
  hindernisse: [],
  hinweise: [{ code: "fotos", anzahl: 2 }],
  aufbewahren_bis: "2036-12-31",
  ...x,
});
const alsRolle = (role: string) =>
  useAuthStore.setState({ user: { id: "a", email: "a@x.de", role } as never });

describe("AdminDatenschutzPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    alsRolle("super_admin");
    mock.getVorgaenge.mockResolvedValue([vorgang({})]);
    mock.getVorschau.mockResolvedValue(vorschau());
    mock.anonymisiere.mockResolvedValue(vorgang({ status: "anonymisiert" }));
  });

  it("anonymisiert erst nach dem eingetippten Wort", async () => {
    renderWithProviders(<AdminDatenschutzPage />);
    fireEvent.click(await screen.findByText("pruefen"));
    const knopf = await screen.findByText("person.ausfuehren");
    expect(knopf).toBeDisabled();
    fireEvent.change(screen.getByLabelText("person.wort"), { target: { value: "ANONYMISIEREN" } });
    fireEvent.click(knopf);
    await waitFor(() => expect(mock.anonymisiere).toHaveBeenCalled());
    expect(mock.anonymisiere.mock.calls[0][0].person).toEqual(LINA);
    expect(await screen.findByText("erledigt_meldung")).toBeInTheDocument();
  });

  it("bietet bei Hindernissen keinen Knopf an", async () => {
    mock.getVorschau.mockResolvedValue(vorschau({ hindernisse: ["offene_zahlung"] }));
    renderWithProviders(<AdminDatenschutzPage />);
    fireEvent.click(await screen.findByText("pruefen"));
    expect(await screen.findByText("hindernis.offene_zahlung")).toBeInTheDocument();
    expect(screen.queryByText("person.ausfuehren")).not.toBeInTheDocument();
  });

  it("verlangt beim Ablehnen einen Grund", async () => {
    mock.lehneAb.mockResolvedValue(vorgang({ status: "abgelehnt" }));
    renderWithProviders(<AdminDatenschutzPage />);
    fireEvent.click(await screen.findByText("offen.ablehnen"));
    expect(screen.getByText("offen.ablehnen")).toBeDisabled();
    fireEvent.change(screen.getByLabelText("offen.ablehnen_frage"), { target: { value: "Weil" } });
    fireEvent.click(screen.getByText("offen.ablehnen"));
    await waitFor(() => expect(mock.lehneAb).toHaveBeenCalled());
    expect(mock.lehneAb.mock.calls[0][0]).toEqual({ id: "v1", grund: "Weil" });
  });

  it("zeigt der Finanzleitung nur das Archiv und fragt nach dem Grund", async () => {
    alsRolle("dir_financier");
    mock.getVorgaenge.mockResolvedValue([
      vorgang({ status: "anonymisiert", archiv_vorhanden: true, aufbewahren_bis: "2036-12-31" }),
    ]);
    mock.oeffneArchiv.mockResolvedValue({
      name: "Lina Probemann",
      anschrift: "Weg 1",
      bestellungen: [],
      eingaenge: [],
    });
    renderWithProviders(<AdminDatenschutzPage />);
    fireEvent.click(await screen.findByText("archiv.oeffnen"));
    expect(screen.queryByText("suche.titel")).not.toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("archiv.frage"), { target: { value: "Prüfung" } });
    fireEvent.click(screen.getByText("archiv.oeffnen"));
    expect(await screen.findByText("Lina Probemann")).toBeInTheDocument();
  });
});

describe("DatenAbschnitt", () => {
  it("beantragt nach Rückfrage und zeigt die Frist", async () => {
    mock.getMeinAntrag.mockResolvedValue({ offen: false, beantragt_am: null, frist: null });
    mock.stelleAntrag.mockResolvedValue({
      offen: true,
      beantragt_am: "2026-12-29T10:00:00Z",
      frist: "2027-01-28",
    });
    renderWithProviders(<DatenAbschnitt />);
    fireEvent.click(await screen.findByText("mein.beantragen"));
    expect(mock.stelleAntrag).not.toHaveBeenCalled();
    fireEvent.click(screen.getAllByText("mein.beantragen")[1]);
    expect(await screen.findByText("mein.laeuft")).toBeInTheDocument();
    expect(screen.getByText("mein.zurueckziehen")).toBeInTheDocument();
  });
});
