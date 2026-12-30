/** Organigramm : Anzeige, Suche, Bewerbung, Zustimmung und Verwaltung. */
import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as api from "../../api/verein";
import AdminOrganigrammPage from "../../pages/admin/AdminOrganigrammPage";
import { renderWithProviders } from "../../test/renderWithProviders";
import type { Knoten, OrgaKnoten } from "../../types/verein";
import { baueBaum, initialen, mitTiefe, trefferIds } from "../../utils/organigramm";
import MeinEintrag from "./MeinEintrag";
import OrganigrammAnzeige from "./OrganigrammAnzeige";

vi.mock("../../api/verein");
const mock = vi.mocked(api);

const k = (id: string, extra: Partial<OrgaKnoten> = {}): OrgaKnoten => ({
  id,
  parent: null,
  art: "amt",
  titel_de: id,
  titel_fr: "",
  aufgaben_de: [],
  aufgaben_fr: [],
  ausschreibung: "keine",
  besetzt: false,
  person: null,
  vertretung: null,
  amtszeit_von: null,
  amtszeit_bis: null,
  stelle: null,
  ...extra,
});

const LISTE = [
  k("Vorsitz", {
    besetzt: true,
    person: { id: "p", name: "Amira Test", foto: null, kontakt: null },
    aufgaben_de: ["Eins", "Zwei", "Drei", "Vier"],
  }),
  k("HR", { parent: "Vorsitz", art: "bereich", aufgaben_de: ["Ehrenamtliche begleiten"] }),
  k("Assistenz", { parent: "HR", art: "frei", ausschreibung: "initiativ" }),
];

function zeige(kannBewerben = true, knoten = LISTE) {
  mock.holeOrganigramm.mockResolvedValue({
    stand: "2026-12-30T10:00:00Z",
    oeffentlich: false,
    kann_bewerben: kannBewerben,
    knoten,
  });
}

beforeEach(() => vi.clearAllMocks());

describe("Hilfen", () => {
  it("baut den Baum und verliert keine Einträge mit unbekannten Eltern", () => {
    const liste = [...LISTE, k("Waise", { parent: "weg" })];
    expect(mitTiefe(baueBaum(liste)).map((e) => [e.knoten.id, e.tiefe])).toEqual([
      ["Vorsitz", 0],
      ["HR", 1],
      ["Assistenz", 2],
      ["Waise", 0],
    ]);
  });

  it("sucht in Titeln, Aufgaben und Namen ohne Akzente", () => {
    expect([...trefferIds(LISTE, "ehrenamt begleiten")!]).toEqual(["HR"]);
    expect([...trefferIds(LISTE, "ÀMIRA")!]).toEqual(["Vorsitz"]);
    expect(trefferIds(LISTE, "  ")).toBeNull();
  });

  it("bildet Initialen", () => {
    expect(initialen("Amira Ben Test")).toBe("AT");
    expect(initialen("Sami")).toBe("S");
  });
});

describe("OrganigrammAnzeige", () => {
  it("zeigt höchstens drei Aufgaben im Kästchen und alle im Fenster", async () => {
    zeige();
    renderWithProviders(<OrganigrammAnzeige />);
    const kasten = await screen.findByRole("button", { name: /Vorsitz.*Amira Test/ });
    expect(within(kasten).queryByText("Vier")).not.toBeInTheDocument();
    fireEvent.click(kasten);
    expect(within(screen.getByRole("dialog")).getByText("Vier")).toBeInTheDocument();
  });

  it("sendet eine Initiativbewerbung", async () => {
    zeige();
    mock.bewerben.mockResolvedValue();
    renderWithProviders(<OrganigrammAnzeige />);
    fireEvent.click(await screen.findByRole("button", { name: /^Assistenz/ }));
    const senden = screen.getByRole("button", { name: "bewerbung.senden" });
    expect(senden).toBeDisabled();
    fireEvent.change(screen.getByLabelText("bewerbung.nachricht"), { target: { value: "Ich" } });
    fireEvent.click(senden);
    expect(await screen.findByText("bewerbung.gesendet")).toBeInTheDocument();
    expect(mock.bewerben).toHaveBeenCalledWith("Assistenz", {
      nachricht: "Ich",
      verfuegbarkeit: "",
    });
  });

  it("zeigt ohne Mitgliedschaft kein Formular", async () => {
    zeige(false);
    renderWithProviders(<OrganigrammAnzeige />);
    fireEvent.click(await screen.findByRole("button", { name: /^Assistenz/ }));
    expect(screen.getByText("bewerbung.nur_mitglieder")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "bewerbung.senden" })).not.toBeInTheDocument();
  });

  it("bleibt auf der öffentlichen Seite ohne Inhalt unsichtbar", async () => {
    zeige(false, []);
    const { container } = renderWithProviders(<OrganigrammAnzeige oeffentlich leerVerbergen />);
    await waitFor(() => expect(mock.holeOrganigramm).toHaveBeenCalled());
    expect(container.querySelector("section")).toBeNull();
  });
});

describe("MeinEintrag", () => {
  it("speichert erst nach einer bewussten Auswahl", async () => {
    mock.holeMeinenEintrag.mockResolvedValue({
      id: "p",
      membre: "m",
      name: "Amira Test",
      foto: "https://x/bild.jpg",
      sichtbarkeit: "offen",
      mit_bild: false,
      entschieden_am: null,
      angefragt_am: "2026-12-30T10:00:00Z",
      aktiv: true,
      aemter: [{ titel_de: "Kasse", titel_fr: "", vertretung: false }],
    });
    mock.entscheide.mockResolvedValue();
    renderWithProviders(<MeinEintrag />);
    const speichern = await screen.findByRole("button", { name: "mein.speichern" });
    expect(speichern).toBeDisabled();
    fireEvent.click(screen.getByLabelText("mein.wahl.intern"));
    expect(screen.getByLabelText("mein.mit_bild")).not.toBeChecked();
    fireEvent.click(speichern);
    await waitFor(() => expect(mock.entscheide).toHaveBeenCalled());
    expect(mock.entscheide.mock.calls[0][0]).toEqual({ sichtbarkeit: "intern", mit_bild: false });
  });
});

describe("AdminOrganigrammPage", () => {
  const knoten = (id: string, extra: Partial<Knoten> = {}): Knoten => ({
    ...k(id),
    reihenfolge: 0,
    person: null,
    person_detail: null,
    vertretung: null,
    vertretung_detail: null,
    stelle: null,
    stelle_status: null,
    angenommen: [],
    ...extra,
  });

  it("legt unter einem Kästchen ein neues an und bietet das Veröffentlichen an", async () => {
    mock.holeEntwurf.mockResolvedValue({
      knoten: [knoten("Vorsitz"), knoten("HR", { parent: "Vorsitz" })],
      geaendert: true,
      stand: null,
    });
    mock.speichereKnoten.mockResolvedValue(knoten("neu"));
    mock.veroeffentliche.mockResolvedValue();
    renderWithProviders(<AdminOrganigrammPage />);
    fireEvent.click((await screen.findAllByRole("button", { name: "admin.darunter" }))[1]);
    fireEvent.change(screen.getByLabelText("admin.titel_de"), { target: { value: "Team" } });
    fireEvent.change(screen.getByLabelText("admin.aufgaben_de"), {
      target: { value: "Eins\n\n Zwei " },
    });
    fireEvent.click(screen.getByRole("button", { name: "admin.speichern" }));
    await waitFor(() => expect(mock.speichereKnoten).toHaveBeenCalled());
    expect(mock.speichereKnoten).toHaveBeenCalledWith(
      null,
      expect.objectContaining({ parent: "HR", titel_de: "Team", aufgaben_de: ["Eins", "Zwei"] }),
    );
    fireEvent.click(screen.getByRole("button", { name: "admin.veroeffentlichen" }));
    await waitFor(() => expect(mock.veroeffentliche).toHaveBeenCalled());
  });

  it("bietet beim Verschieben keinen eigenen Zweig als Ziel an", async () => {
    mock.holeEntwurf.mockResolvedValue({
      knoten: [knoten("Vorsitz"), knoten("HR", { parent: "Vorsitz" }), knoten("Finanzen")],
      geaendert: false,
      stand: null,
    });
    renderWithProviders(<AdminOrganigrammPage />);
    fireEvent.click((await screen.findAllByRole("button", { name: "admin.bearbeiten" }))[0]);
    const ziele = within(screen.getByLabelText("admin.unter")).getAllByRole("option");
    expect(ziele.map((o) => o.textContent)).toEqual(["admin.ganz_oben", "Finanzen"]);
  });
});
