import { fireEvent, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import * as useAdhesionsHooks from "../../hooks/useAdhesions";
import * as useCotisationsHooks from "../../hooks/useCotisations";
import * as useMembresHooks from "../../hooks/useMembres";
import type { CampagneAdhesion, OffreAdhesion, Souscription } from "../../types/adhesion";
import MonAdhesionPage from "./MonAdhesionPage";

vi.mock("../../hooks/useAdhesions", async () => {
  const actual = await vi.importActual<typeof useAdhesionsHooks>("../../hooks/useAdhesions");
  return {
    ...actual,
    useCampagneActive: vi.fn(),
    useCampagnes: vi.fn(),
    useMesSouscriptions: vi.fn(),
    useMeineEinladungen: vi.fn(),
    useVorjahrFamilie: vi.fn(),
    useSouscrire: vi.fn(),
    useUploaderJustificatif: vi.fn(),
    useAnnulerSouscription: vi.fn(),
    useMeineKarte: vi.fn(),
  };
});

// Phase F (2026-09-26, fusion "Mitgliedsbeitrag" -> "Meine Mitgliedschaft") : cette page rend
// désormais aussi <PaiementStepper/> (voir components/adhesions/PaiementStepper.tsx), qui utilise
// ces mêmes hooks que l'ancienne CotisationStepperPage.test.tsx — mockés ici avec des valeurs
// neutres par défaut (aucune donnée) pour que les tests ci-dessus, qui ne portent que sur la
// grille offre/historique existante, ne dépendent pas d'un vrai appel réseau non mocké.
vi.mock("../../hooks/useCotisations", async () => {
  const actual = await vi.importActual<typeof useCotisationsHooks>("../../hooks/useCotisations");
  return {
    ...actual,
    useMesCotisations: vi.fn(),
    useCreerCotisation: vi.fn(),
    useInitierPaiementEnLigne: vi.fn(),
    useArticlesCatalogue: vi.fn(),
    useCotisation: vi.fn(),
  };
});

// Die Datenbestätigung bei der Anmeldung liest die eigene Mitgliedsfiche (useMembreMoi).
vi.mock("../../hooks/useMembres", async () => {
  const actual = await vi.importActual<typeof useMembresHooks>("../../hooks/useMembres");
  return { ...actual, useMembreMoi: vi.fn() };
});

function offre(overrides: Partial<OffreAdhesion> = {}): OffreAdhesion {
  return {
    id: "o1",
    campagne: "c1",
    nom: "Basic",
    prix_plein: "120.00",
    description: "Adhésion standard",
    avantages: [],
    condition_age_min: null,
    condition_age_max: null,
    visible: true,
    ordre: 1,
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
    rabais: [
      {
        id: "r1",
        offre: "o1",
        type_rabais: "etudiant",
        label_fr: "Étudiant -20%",
        label_de: "",
        label_ar: "",
        montant_reduction: null,
        pct_reduction: "20.00",
        justificatif_requis: true,
        instructions_fr: "",
        instructions_de: "",
        instructions_ar: "",
      },
    ],
    ...overrides,
  };
}

/** Die Kachel eines Angebots (Radio-Auswahl) über ihren Namen. */
function kachel(name: string) {
  return screen.getAllByText(name)[0].closest("[data-angebot]");
}

function waehleKachel(id: string) {
  const eingabe = document.querySelector(`[data-angebot="${id}"] input[type="radio"]`);
  if (!eingabe) throw new Error(`Keine Kachel ${id}`);
  fireEvent.click(eingabe);
}

function campagne(overrides: Partial<CampagneAdhesion> = {}): CampagneAdhesion {
  return {
    id: "c1",
    nom: "Test 2026",
    annee: 2026,
    date_debut: "2026-01-01",
    date_fin: "2026-12-31",
    description: "",
    statut: "publiee",

    date_limite_renouvellement: null,
    familie_max_alter_kind: 17,

    bascule_non_renouveles_le: null,
    created_by: "m-admin",
    created_at: "2026-01-01T00:00:00Z",
    offres: [offre()],
    ...overrides,
  };
}

function souscription(overrides: Partial<Souscription> = {}): Souscription {
  return {
    id: "s1",
    membre: "m1",
    offre: "o1",
    campagne: "c1",
    date_souscription: "2026-02-01T10:00:00Z",
    prix_paye: "96.00",
    rabais: "r1",
    statut: "en_attente_paiement",
    cotisation: null,
    snapshot_avantages: [{ ordre: 1, texte_fr: "Accès complet" }],
    plaetze_erwachsene: 0,
    plaetze_kinder: 0,
    kinder: [],
    erwachsene: [],
    familien_info: null,
    justificatif: null,
    created_at: "2026-02-01T10:00:00Z",
    updated_at: "2026-02-01T10:00:00Z",
    ...overrides,
  };
}

describe("MonAdhesionPage", () => {
  beforeEach(() => {
    vi.mocked(useMembresHooks.useMembreMoi).mockReturnValue({
      data: {
        prenom: "Ahmed",
        nom: "Test",
        date_naissance: "1990-05-17",
        email: "ahmed@example.de",
        telephone: "+49 170 1234567",
        pays: "DE",
        adresse_de: "Musterstraße 5",
        code_postal_de: "10115",
        ville_de: "Berlin",
      },
      isLoading: false,
    } as unknown as ReturnType<typeof useMembresHooks.useMembreMoi>);
    vi.mocked(useAdhesionsHooks.useMeineKarte).mockReturnValue({
      data: undefined,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMeineKarte>);
    vi.mocked(useAdhesionsHooks.useVorjahrFamilie).mockReturnValue({
      data: undefined,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useVorjahrFamilie>);
    vi.mocked(useAdhesionsHooks.useMeineEinladungen).mockReturnValue({
      data: [],
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMeineEinladungen>);
    vi.mocked(useAdhesionsHooks.useCampagnes).mockReturnValue({
      data: { next: null, previous: null, results: [campagne()] },
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagnes>);
    vi.mocked(useAdhesionsHooks.useUploaderJustificatif).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useUploaderJustificatif>);
    vi.mocked(useAdhesionsHooks.useAnnulerSouscription).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useAnnulerSouscription>);

    // Valeurs neutres par défaut pour <PaiementStepper/> (voir commentaire du mock ci-dessus) —
    // aucune de ces valeurs n'est exercée par les tests existants de cette page, qui ne portent
    // que sur la grille offre/historique ; voir PaiementStepper.test.tsx pour la couverture du
    // stepper lui-même.
    vi.mocked(useCotisationsHooks.useMesCotisations).mockReturnValue({
      data: { next: null, previous: null, results: [] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useCotisationsHooks.useMesCotisations>);
    vi.mocked(useCotisationsHooks.useArticlesCatalogue).mockReturnValue({
      data: { next: null, previous: null, results: [] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useCotisationsHooks.useArticlesCatalogue>);
    vi.mocked(useCotisationsHooks.useCreerCotisation).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
      reset: vi.fn(),
    } as unknown as ReturnType<typeof useCotisationsHooks.useCreerCotisation>);
    vi.mocked(useCotisationsHooks.useInitierPaiementEnLigne).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
    } as unknown as ReturnType<typeof useCotisationsHooks.useInitierPaiementEnLigne>);
    vi.mocked(useCotisationsHooks.useCotisation).mockReturnValue({
      data: undefined,
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useCotisationsHooks.useCotisation>);
  });

  it("intègre la section de paiement libre-service (Phase F, fusion Mitgliedsbeitrag -> Meine Mitgliedschaft)", () => {
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: undefined,
      isLoading: false,
      isError: true,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    // PaiementStepper (ex-CotisationStepperPage) est bien rendu comme section de cette page.
    expect(screen.getByText("etape.choisir")).toBeInTheDocument();
    expect(screen.getByText("continuer")).toBeInTheDocument();
  });

  it("affiche un message quand aucune campagne n'est publiée", () => {
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: undefined,
      isLoading: false,
      isError: true,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    expect(screen.getAllByText("offres.aucune_campagne").length).toBeGreaterThan(0);
  });

  it("affiche la carte d'adhésion active et l'historique quand une souscription existe", () => {
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne(),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [souscription()] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    expect(screen.getByText("hero.titre")).toBeInTheDocument();
    // "Basic" apparaît quatre fois : dans la carte d'adhésion active, dans la liste des offres
    // disponibles (changement d'offre toujours permis tant que la souscription n'est pas payée ;
    // une fois dans l'aperçu de carte, une fois dans le titre de la tuile) et dans l'historique.
    expect(screen.getAllByText("Basic").length).toBe(4);
    // Idem : prix affiché à la fois dans la carte active et l'historique.
    expect(screen.getAllByText("96,00 €").length).toBe(2);
    expect(screen.getByText(/Accès complet/)).toBeInTheDocument();
  });

  it("souscrit avec le rabais sélectionné", () => {
    const mutate = vi.fn();
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne(),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate,
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    // Release 2026.11 (Angebote A) : die Kachel ist eine Radio-Auswahl, die feste Beitrittsleiste
    // trägt den Knopf — voir docstring MonAdhesionPage.tsx.
    waehleKachel("o1");
    fireEvent.change(screen.getByLabelText("offres.rabais_label"), { target: { value: "r1" } });
    // Ohne bestätigte Daten gibt es keinen Beitritt.
    fireEvent.click(screen.getByText("offres.souscrire"));
    expect(mutate).not.toHaveBeenCalled();
    expect(screen.getByText("daten.pflicht")).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("daten.bestaetigen"));
    fireEvent.click(screen.getByText("offres.souscrire"));

    expect(mutate).toHaveBeenCalledTimes(1);
    expect(mutate.mock.calls[0][0]).toEqual({
      offre: "o1",
      rabais: "r1",
      daten_bestaetigt: true,
    });
  });

  it("Familienpaket: sendet alle Personen in einem Schritt mit der Anmeldung", () => {
    const mutate = vi.fn();
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne({
        offres: [
          offre({
            ist_familienpaket: true,
            prix_plein: "60.00",
            familie_rabatt_pct: "10.00",
            familie_angebot_hauptperson: "o2",
            familie_angebot_erwachsene: "o2",
            familie_angebot_kinder: "o3",
            max_erwachsene: 2,
            max_kinder: 4,
            rabais: [],
          }),
          offre({ id: "o2", nom: "PLUS", prix_plein: "50.00", rabais: [] }),
          offre({ id: "o3", nom: "JUNIOR", prix_plein: "10.00", rabais: [] }),
        ],
      }),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate,
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    expect(screen.getByText("familie.ab")).toBeInTheDocument();
    waehleKachel("o1");
    const weiter = screen.getByText("familie.weiter_zur_zahlung");
    // Ohne weitere Person gibt es keine Zahlung.
    expect(weiter).toBeDisabled();

    fireEvent.click(screen.getByText("familie.erwachsenen_hinzufuegen"));
    fireEvent.click(screen.getByText("familie.kind_hinzufuegen"));
    expect(weiter).toBeDisabled();

    fireEvent.change(screen.getByLabelText("familie.email"), {
      target: { value: "nora@example.de" },
    });
    const vornamen = screen.getAllByLabelText("familie.vorname");
    const nachnamen = screen.getAllByLabelText("familie.nachname");
    fireEvent.change(vornamen[0], { target: { value: "Nora" } });
    fireEvent.change(nachnamen[0], { target: { value: "Muster" } });
    fireEvent.change(screen.getAllByLabelText("familie.beziehung")[0], {
      target: { value: "ehepartner" },
    });
    fireEvent.change(vornamen[1], { target: { value: "Lina" } });
    fireEvent.change(nachnamen[1], { target: { value: "Muster" } });
    fireEvent.change(screen.getByLabelText("familie.geburtsjahr"), { target: { value: "2018" } });
    // Für sich selbst wählt die Hauptperson hier das günstigere Angebot.
    fireEvent.change(screen.getByLabelText("familie.dein_angebot"), { target: { value: "o3" } });
    // Die Einwilligung für Kinder und die Datenbestätigung sind Pflicht.
    expect(weiter).toBeDisabled();
    fireEvent.click(screen.getByLabelText("familie.einwilligung"));
    fireEvent.click(weiter);
    expect(mutate).not.toHaveBeenCalled();
    fireEvent.click(screen.getByLabelText("daten.bestaetigen"));
    expect(weiter).toBeEnabled();
    fireEvent.click(weiter);

    expect(mutate.mock.calls[0][0]).toEqual({
      offre: "o1",
      rabais: undefined,
      daten_bestaetigt: true,
      hauptperson_angebot: "o3",
      erwachsene: [
        {
          angebot: "o2",
          vorname: "Nora",
          nachname: "Muster",
          email: "nora@example.de",
          beziehung: "ehepartner",
        },
      ],
      kinder: [
        {
          angebot: "o3",
          vorname: "Lina",
          nachname: "Muster",
          geburtsjahr: 2018,
          beziehung: "kind",
          einwilligung: true,
        },
      ],
    });
  });

  it("zeigt offene Einladungen an die eigene Adresse als Hinweis", () => {
    vi.mocked(useAdhesionsHooks.useMeineEinladungen).mockReturnValue({
      data: [
        {
          token: "tok",
          hauptperson: "Sami Ben Salah",
          kampagne: "Test 2026",
          angebot: "PLUS",
          vorname: "Nora",
          nachname: "Muster",
          email: "nora@example.de",
          beziehung: "ehepartner",
          status: "eingeladen",
          bezahlt: true,
          konto_vorhanden: true,
        },
      ],
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMeineEinladungen>);
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: undefined,
      isLoading: false,
      isError: true,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    expect(screen.getByText("einladung.banner_titel")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "einladung.ansehen" })).toHaveAttribute(
      "href",
      "/einladung/tok",
    );
  });

  it("ouvre le fenêtre d'infos de paiement via le bouton (virement/PayPal, comme le shop)", () => {
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne(),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [souscription()] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);

    renderWithProviders(<MonAdhesionPage />);

    expect(screen.queryByText("zahlung.titel")).not.toBeInTheDocument();
    fireEvent.click(screen.getByText("zahlung.anzeigen"));
    expect(screen.getByText("zahlung.titel")).toBeInTheDocument();
    expect(screen.getByText("paiement_instructions.virement_titre")).toBeInTheDocument();
    expect(screen.getByText("paiement_instructions.paypal_titre")).toBeInTheDocument();
    fireEvent.click(screen.getByText("zahlung.schliessen"));
    expect(screen.queryByText("zahlung.titel")).not.toBeInTheDocument();
  });

  it("affiche le formulaire d'upload de justificatif et l'envoie (AHM-20)", () => {
    const mutate = vi.fn();
    vi.mocked(useAdhesionsHooks.useUploaderJustificatif).mockReturnValue({
      mutate,
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useUploaderJustificatif>);
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne(),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: {
        next: null,
        previous: null,
        results: [souscription({ statut: "en_attente_justificatif" })],
      },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    expect(screen.getByText("justificatif.titre")).toBeInTheDocument();
    const fichierInput = screen.getByLabelText("justificatif.fichier_label") as HTMLInputElement;
    const fichier = new File(["contenu"], "carte-etudiante.pdf", { type: "application/pdf" });
    fireEvent.change(fichierInput, { target: { files: [fichier] } });

    fireEvent.click(screen.getByText("justificatif.envoyer"));

    expect(mutate).toHaveBeenCalledTimes(1);
    expect(mutate.mock.calls[0][0]).toEqual({ souscriptionId: "s1", fichier });
  });

  it("affiche le motif de rejet quand le rabais a été refusé (AHM-20)", () => {
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne(),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: {
        next: null,
        previous: null,
        results: [
          souscription({
            statut: "rabais_refuse",
            justificatif: {
              id: "j1",
              souscription: "s1",
              type_justificatif: "",
              statut: "rejete",
              valide_par: "m-rh",
              date_decision: "2026-02-02T10:00:00Z",
              motif_rejet: "Carte étudiante expirée.",
              created_at: "2026-02-01T10:00:00Z",
            },
          }),
        ],
      },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    expect(screen.getByText("Carte étudiante expirée.")).toBeInTheDocument();
  });

  it("propose de retirer sa demande tant qu'elle n'est pas payée et confirme avant d'agir (demande utilisateur du 2026-09-16)", () => {
    const mutate = vi.fn();
    vi.mocked(useAdhesionsHooks.useAnnulerSouscription).mockReturnValue({
      mutate,
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useAnnulerSouscription>);
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne(),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: {
        next: null,
        previous: null,
        results: [souscription({ statut: "en_attente_paiement" })],
      },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    fireEvent.click(screen.getByText("hero.retirer"));
    expect(mutate).not.toHaveBeenCalled(); // confirmation requise avant d'agir
    fireEvent.click(screen.getByText("action.confirmer"));

    expect(mutate).toHaveBeenCalledWith("s1", expect.anything());
  });

  it("affiche les avantages et la tranche d'âge de chaque offre, avec une couleur propre à chacune (demande utilisateur 2026-09-25)", () => {
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne({
        offres: [
          offre({
            id: "o1",
            nom: "Basic",
            avantages: [{ ordre: 1, texte_fr: "Accès au fil d'actualité" }],
            condition_age_min: 18,
          }),
          offre({
            id: "o2",
            nom: "Famille",
            prix_plein: "200.00",
            avantages: [{ ordre: 1, texte_fr: "Jusqu'à 4 membres" }],
            condition_age_min: 0,
            condition_age_max: 17,
          }),
        ],
      }),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    // Jeder Vorteil steht auf der Kachel und noch einmal in der Vergleichstabelle.
    expect(screen.getAllByText("Accès au fil d'actualité").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Jusqu'à 4 membres").length).toBeGreaterThan(0);
    expect(screen.getByText("offres.condition_age_min")).toBeInTheDocument();
    expect(screen.getByText("offres.condition_age_min_max")).toBeInTheDocument();

    // Chaque offre porte un liseré de couleur distinct et fixe (palette catégorielle, pas de
    // recyclage arbitraire) — repéré ici via la carte englobant son nom. Bordure HAUTE depuis le
    // passage au style carte façon mycid.org/membership (retour utilisateur du 2026-09-27, voir
    // docstring MonAdhesionPage.tsx), auparavant une bordure gauche.
    const carteBasic = kachel("Basic");
    const carteFamille = kachel("Famille");
    expect(carteBasic).toHaveClass("border-t-cat-1");
    expect(carteFamille).toHaveClass("border-t-cat-2");
  });

  // Retour utilisateur du 2026-09-29 ("Verwaltung der Mitgliedschaftskampagnen" : "2. Färblich
  // highlighten") — une couleur choisie côté admin (offre.couleur) l'emporte sur l'attribution
  // automatique par index vérifiée par le test ci-dessus.
  it("une couleur explicite (offre.couleur) l'emporte sur l'attribution automatique par index", () => {
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne({
        offres: [
          offre({ id: "o1", nom: "Basic", couleur: "cat_3" }),
          offre({ id: "o2", nom: "Famille", prix_plein: "200.00" }),
        ],
      }),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    const carteBasic = kachel("Basic");
    const carteFamille = kachel("Famille");
    // "Basic" force cat_3 malgré son index 0 (qui donnerait cat_1 par défaut) ; "Famille" n'a
    // pas de couleur explicite et retombe donc sur l'attribution automatique par index (1).
    expect(carteBasic).toHaveClass("border-t-cat-3");
    expect(carteFamille).toHaveClass("border-t-cat-2");
  });

  // Retour utilisateur du 2026-09-29 ("3. Tags hinzufügen wie... der Tag 'Popular'") — un tag
  // "Populaire" explicite remplace entièrement l'ancien repère par position (offre du milieu).
  it("le tag 'Populaire' explicite remplace le repère par position, une seule offre porte le badge", () => {
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne({
        offres: [
          offre({ id: "o1", nom: "Basic", populaire: false }),
          offre({ id: "o2", nom: "Famille", prix_plein: "200.00", populaire: true }),
          offre({ id: "o3", nom: "Gold", prix_plein: "300.00", populaire: false }),
        ],
      }),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    // Sans tag explicite, l'offre du milieu (index 1, "Famille") aurait de toute façon porté le
    // badge par le repli historique — le vrai test est qu'un SEUL badge s'affiche.
    expect(screen.getAllByText("offres.badge_populaire")).toHaveLength(1);
  });

  it("affiche l'icône d'une offre quand elle est définie", () => {
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne({
        offres: [offre({ id: "o1", nom: "Basic", icone: "https://cdn.example/icone.png" })],
      }),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    const carteBasic = kachel("Basic");
    expect(carteBasic?.querySelector('img[src="https://cdn.example/icone.png"]')).not.toBeNull();
  });

  it("ne propose pas de retirer une adhésion déjà payée", () => {
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne(),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [souscription({ statut: "payee" })] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    expect(screen.queryByText("hero.retirer")).not.toBeInTheDocument();
  });

  it("zeigt bei bezahlter Mitgliedschaft die digitale Karte im Stil des Angebots", () => {
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne(),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [souscription({ statut: "payee" })] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    expect(screen.queryByText("hero.titre")).not.toBeInTheDocument();
    expect(document.querySelector("[data-kartenstil]")).not.toBeNull();
  });

  // Release 2026.11 (Variante B) : "Nächster Schritt", drehbare Karte, Vorteile-Kacheln, Bereiche.
  it("Variante B: ohne Mitgliedschaft lädt der Nächste Schritt zu den Angeboten ein", () => {
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne(),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    expect(document.querySelector("[data-schritt='beitreten']")).not.toBeNull();
    expect(document.getElementById("mitgliedschaft-angebote")).not.toBeNull();
  });

  it("Variante B: unbezahlt zeigt Schritt Zahlung, Angebote und geöffneten Beitragsbereich", () => {
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne(),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [souscription()] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    expect(document.querySelector("[data-schritt='zahlung']")).not.toBeNull();
    expect(document.getElementById("mitgliedschaft-angebote")).not.toBeNull();
  });

  it("Variante B: bezahlt zeigt Karte mit Vorteilen auf der Rückseite, keine Angebote mehr", () => {
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne(),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [souscription({ statut: "payee" })] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    expect(document.querySelector("[data-schritt]")).not.toBeNull();
    expect(document.getElementById("mitgliedschaft-angebote")).toBeNull();
    // Vorteil aus dem Schnappschuss der Mitgliedschaft : auf der Kartenrückseite und als Kachel.
    expect(screen.getAllByText("Accès complet").length).toBeGreaterThanOrEqual(2);
    const knopf = screen.getByRole("button", { name: "karte.umdrehen" });
    fireEvent.click(knopf);
    expect(screen.getByRole("button", { name: "karte.umdrehen_zurueck" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("Variante B: bei leerem Schnappschuss erscheinen die aktuellen Vorteile des Angebots", () => {
    const mitVorteilen = campagne({
      offres: [
        offre({
          avantages: [
            { ordre: 1, texte_fr: "Mitgliederpreis", texte_de: "", texte_ar: "", ziel: "shop" },
          ],
        }),
      ],
    });
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: mitVorteilen,
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useCampagnes).mockReturnValue({
      data: { next: null, previous: null, results: [mitVorteilen] },
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagnes>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: {
        next: null,
        previous: null,
        results: [souscription({ statut: "payee", snapshot_avantages: [] })],
      },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    expect(screen.getAllByText("Mitgliederpreis").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByRole("button", { name: "karte.umdrehen" })).toBeInTheDocument();
  });

  it("Karte: zeigt den QR auf der Rückseite und den Knopf zum Speichern als Bild", () => {
    vi.mocked(useAdhesionsHooks.useMeineKarte).mockReturnValue({
      data: { code: "abc", qr: "data:image/png;base64,AAAA" },
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMeineKarte>);
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne(),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [souscription({ statut: "payee" })] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    expect(document.querySelector("[data-rueckseite] img[data-qr]")).not.toBeNull();
    expect(screen.getByRole("button", { name: "karte.speichern" })).toBeInTheDocument();
  });

  it("Karte: ohne geladenen QR kein Speichern-Knopf", () => {
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne(),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [souscription({ statut: "payee" })] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    expect(screen.queryByRole("button", { name: "karte.speichern" })).toBeNull();
  });

  it("Angebote A: eine stornierte Mitgliedschaft erscheint als neutrale „letzte Mitgliedschaft“", () => {
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne(),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [souscription({ statut: "annulee" })] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    const { unmount } = renderWithProviders(<MonAdhesionPage />);

    expect(screen.getByText("angebote.letzte_mitgliedschaft")).toBeInTheDocument();
    expect(screen.queryByText("hero.titre")).toBeNull();
    // Die Angebote bleiben wählbar, der Beitragsbereich klappt für Nicht-Mitglieder nicht auf.
    expect(document.querySelector('[data-angebot="o1"]')).not.toBeNull();
    const beitrag = screen.getByText("bereich.beitrag").closest("details");
    expect(beitrag).not.toHaveAttribute("open");

    // Mit ?paiement= (Zahlungshinweis, „Bestätigen und bezahlen“) ist er dagegen offen.
    unmount();
    renderWithProviders(<MonAdhesionPage />, { route: "/?paiement=c1" });
    expect(screen.getByText("bereich.beitrag").closest("details")).toHaveAttribute("open");
  });

  it("zeigt den übersetzten Angebotsnamen auch in Statuskachel und Verlauf", () => {
    const uebersetzt = offre({
      uebersetzungen: { nom: { fr: "Standard", de: "Standard", ar: "Standard" } },
    });
    vi.mocked(useAdhesionsHooks.useCampagneActive).mockReturnValue({
      data: campagne({ offres: [uebersetzt] }),
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCampagneActive>);
    vi.mocked(useAdhesionsHooks.useMesSouscriptions).mockReturnValue({
      data: { next: null, previous: null, results: [souscription()] },
      isLoading: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useMesSouscriptions>);
    vi.mocked(useAdhesionsHooks.useSouscrire).mockReturnValue({
      mutate: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSouscrire>);

    renderWithProviders(<MonAdhesionPage />);

    // Hero, Kachel (Karte und Titel) und Verlauf zeigen die Übersetzung, nie das Original.
    expect(screen.queryByText("Basic")).toBeNull();
    expect(screen.getAllByText("Standard").length).toBe(4);
  });
});
