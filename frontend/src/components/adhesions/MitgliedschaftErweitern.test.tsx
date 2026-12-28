import { fireEvent, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as hooks from "../../hooks/useAdhesions";
import { renderWithProviders } from "../../test/renderWithProviders";
import type {
  AntraegeUebersicht,
  CampagneAdhesion,
  OffreAdhesion,
  Souscription,
} from "../../types/adhesion";
import AntraegeBuero from "./AntraegeBuero";
import MitgliedschaftErweitern from "./MitgliedschaftErweitern";
import { angebotPasst } from "./personenEingabe";
import { spaltenFuer } from "./useSpalten";

vi.mock("../../hooks/useAdhesions");

const stellen = vi.fn();
const zurueckziehen = vi.fn();
const entscheiden = vi.fn();

function offre(teil: Partial<OffreAdhesion>): OffreAdhesion {
  return {
    id: "x",
    campagne: "c1",
    nom: "X",
    prix_plein: "80.00",
    description: "",
    avantages: [],
    condition_age_min: null,
    condition_age_max: null,
    visible: true,
    ordre: 0,
    icone: null,
    couleur: "",
    populaire: false,
    ist_familienpaket: false,
    familie_rabatt_pct: "0.00",
    familie_angebot_hauptperson: null,
    familie_angebot_erwachsene: null,
    familie_angebot_kinder: null,
    max_erwachsene: 0,
    max_kinder: 0,
    rabais: [],
    ...teil,
  };
}

const plus = offre({ id: "plus", nom: "Plus", prix_plein: "120.00" });
const junior = offre({
  id: "junior",
  nom: "Junior",
  prix_plein: "20.00",
  condition_age_min: 12,
  condition_age_max: 17,
});
const campagne = {
  id: "c1",
  annee: 2027,
  familie_max_alter_kind: 17,
  offres: [offre({ id: "basic", nom: "Basic" }), plus, junior],
} as unknown as CampagneAdhesion;
const souscription = { id: "s1", statut: "payee", offre: "basic" } as unknown as Souscription;

function zeige(daten: Partial<AntraegeUebersicht>, s: Souscription = souscription) {
  vi.mocked(hooks.useAntraege).mockReturnValue({
    data: { antraege: [], upgrades: [], personen_angebote: [], ...daten },
  } as unknown as ReturnType<typeof hooks.useAntraege>);
  return renderWithProviders(<MitgliedschaftErweitern souscription={s} campagne={campagne} />);
}

const antrag = {
  id: "a1",
  art: "kind" as const,
  status: "zahlung_offen" as const,
  offre: "junior",
  angebot: "Junior",
  von_angebot: "",
  betrag: "20.00",
  cotisation: "z1",
  vorname: "Lina",
  nachname: "Test",
  geburtsjahr: 2014,
  beziehung: "kind" as const,
  ablehnungsgrund: "",
  created_at: "2026-12-28T10:00:00Z",
};

beforeEach(() => {
  vi.clearAllMocks();
  const mutation = (mutate: unknown) => ({ mutate, isPending: false, isError: false });
  vi.mocked(hooks.useAntragStellen).mockReturnValue(mutation(stellen) as never);
  vi.mocked(hooks.useAntragZurueckziehen).mockReturnValue(mutation(zurueckziehen) as never);
  vi.mocked(hooks.useAntragEntscheiden).mockReturnValue(mutation(entscheiden) as never);
});

describe("MitgliedschaftErweitern", () => {
  it("zeigt nichts, wenn nichts freigegeben ist", () => {
    zeige({});
    expect(screen.queryByText("erweitern.titel")).toBeNull();
  });

  it("Upgrade: zeigt den Aufpreis und fragt vor dem Antrag nach", () => {
    zeige({
      upgrades: [{ offre: "plus", aufpreis: "40.00", rabatt: "", buero_zustimmung: false }],
    });
    expect(screen.getByText(/\+ 40,00/)).toBeInTheDocument();
    fireEvent.click(screen.getByText("erweitern.upgrade_knopf"));
    expect(stellen).not.toHaveBeenCalled();
    fireEvent.click(screen.getByText("action.confirmer"));
    expect(stellen.mock.calls[0][0]).toEqual({ art: "upgrade", offre: "plus" });
  });

  it("Kind: einziges passendes Angebot ist gewählt, Einwilligung ist Pflicht", () => {
    zeige({ personen_angebote: ["junior"] });
    expect(screen.queryByText("erweitern.erwachsenen_hinzufuegen")).toBeNull();
    fireEvent.click(screen.getByText("erweitern.kind_hinzufuegen"));
    const fuelle = (label: string, value: string) =>
      fireEvent.change(screen.getByLabelText(label), { target: { value } });
    fuelle("familie.vorname", "Lina ");
    fuelle("familie.nachname", "Test");
    fuelle("familie.geburtsjahr", "2014");
    const senden = screen.getByText("erweitern.anmelden");
    expect(senden).toBeDisabled();
    fireEvent.click(screen.getByLabelText("erweitern.einwilligung"));
    expect(senden).toBeEnabled();
    fireEvent.click(senden);
    expect(stellen.mock.calls[0][0]).toEqual({
      personen: [
        {
          art: "kind",
          offre: "junior",
          vorname: "Lina",
          nachname: "Test",
          beziehung: "kind",
          geburtsjahr: 2014,
          einwilligung: true,
        },
      ],
    });
    // Zu jung : kein Angebot mehr, also auch kein Absenden.
    fuelle("familie.geburtsjahr", "2024");
    expect(screen.getByText("erweitern.kein_angebot")).toBeInTheDocument();
    expect(senden).toBeDisabled();
  });

  it("offene Anträge: ein Zahlungsknopf je Rechnung, Zurückziehen mit Rückfrage", () => {
    zeige({ antraege: [antrag, { ...antrag, id: "a2", vorname: "Sami" }] });
    expect(screen.getAllByText("erweitern.bezahlen")).toHaveLength(1);
    expect(screen.getByText("erweitern.bezahlen")).toHaveAttribute(
      "href",
      "/mon-adhesion?paiement=z1",
    );
    fireEvent.click(screen.getAllByText("erweitern.zurueckziehen")[0]);
    fireEvent.click(screen.getByText("action.confirmer"));
    expect(zurueckziehen.mock.calls[0][0]).toBe("a1");
  });

  it("vor der eigenen Zahlung gibt es nur den Hinweis auf die gemeinsame Rechnung", () => {
    zeige({ antraege: [antrag] }, { ...souscription, statut: "en_attente_paiement" });
    expect(screen.getByText("erweitern.gemeinsame_rechnung")).toBeInTheDocument();
    expect(screen.queryByText("erweitern.bezahlen")).toBeNull();
  });
});

describe("AntraegeBuero", () => {
  it("genehmigt direkt, lehnt nur mit Grund ab", () => {
    vi.mocked(hooks.useAntraegeBuero).mockReturnValue({
      data: [
        {
          ...antrag,
          status: "beantragt",
          mitglied: "Amal T",
          numero_membre: "1",
          voraussetzung: "",
        },
      ],
    } as never);
    renderWithProviders(<AntraegeBuero modifiable />);
    fireEvent.click(screen.getByText("antraege_buero.genehmigen"));
    expect(entscheiden).toHaveBeenLastCalledWith({ id: "a1", zustimmen: true });
    fireEvent.click(screen.getByText("antraege_buero.ablehnen"));
    expect(screen.getByText("antraege_buero.ablehnung_senden")).toBeDisabled();
    fireEvent.change(screen.getByLabelText("antraege_buero.grund"), {
      target: { value: "Nachweis fehlt" },
    });
    fireEvent.click(screen.getByText("antraege_buero.ablehnung_senden"));
    expect(entscheiden).toHaveBeenLastCalledWith({
      id: "a1",
      zustimmen: false,
      grund: "Nachweis fehlt",
    });
  });
});

describe("Hilfen", () => {
  it("angebotPasst", () => {
    expect(angebotPasst(junior, { art: "erwachsener" }, campagne)).toBe(false);
    expect(angebotPasst(plus, { art: "erwachsener" }, campagne)).toBe(true);
    expect(angebotPasst(junior, { art: "kind", geburtsjahr: "2015" }, campagne)).toBe(true);
    expect(angebotPasst(junior, { art: "kind", geburtsjahr: "2016" }, campagne)).toBe(false);
  });

  it("spaltenFuer verteilt gleichmäßig statt eine Kachel allein zu lassen", () => {
    const s = (n: number, breite: number) => spaltenFuer(n, breite, 216, 12);
    expect(s(4, 1200)).toBe(4);
    expect(s(4, 800)).toBe(2);
    expect(s(5, 1000)).toBe(3);
    expect(s(6, 1000)).toBe(3);
    expect(s(8, 1300)).toBe(4);
    expect(s(3, 200)).toBe(1);
  });
});
