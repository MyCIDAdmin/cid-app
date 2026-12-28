import { fireEvent, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import * as useAdhesionsHooks from "../../hooks/useAdhesions";
import type { CampagneAdhesion, OffreAdhesion } from "../../types/adhesion";
import OffresManager from "./OffresManager";

vi.mock("../../hooks/useAdhesions", async () => {
  const actual = await vi.importActual<typeof useAdhesionsHooks>("../../hooks/useAdhesions");
  return {
    ...actual,
    useCreerOffre: vi.fn(),
    useModifierOffre: vi.fn(),
    useSupprimerOffre: vi.fn(),
    useTeleverserIconeOffre: vi.fn(),
    useCreerRabais: vi.fn(),
    useModifierRabais: vi.fn(),
    useSupprimerRabais: vi.fn(),
  };
});

function offre(overrides: Partial<OffreAdhesion> = {}): OffreAdhesion {
  return {
    id: "o1",
    campagne: "c1",
    nom: "Basic",
    prix_plein: "120.00",
    description: "",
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
    rabais: [],
    ...overrides,
  };
}

function campagne(overrides: Partial<CampagneAdhesion> = {}): CampagneAdhesion {
  return {
    id: "c1",
    nom: "Test 2026",
    annee: 2026,
    date_debut: "2026-01-01",
    date_fin: "2026-12-31",
    description: "",
    statut: "brouillon",

    date_limite_renouvellement: null,
    familie_max_alter_kind: 17,

    bascule_non_renouveles_le: null,
    created_by: "m-admin",
    created_at: "2026-01-01T00:00:00Z",
    offres: [offre()],
    ...overrides,
  };
}

function mutationMock<T>(): T {
  return { mutate: vi.fn(), isPending: false, isError: false } as unknown as T;
}

describe("OffresManager", () => {
  beforeEach(() => {
    vi.mocked(useAdhesionsHooks.useCreerOffre).mockReturnValue(
      mutationMock<ReturnType<typeof useAdhesionsHooks.useCreerOffre>>(),
    );
    vi.mocked(useAdhesionsHooks.useModifierOffre).mockReturnValue(
      mutationMock<ReturnType<typeof useAdhesionsHooks.useModifierOffre>>(),
    );
    vi.mocked(useAdhesionsHooks.useSupprimerOffre).mockReturnValue(
      mutationMock<ReturnType<typeof useAdhesionsHooks.useSupprimerOffre>>(),
    );
    vi.mocked(useAdhesionsHooks.useTeleverserIconeOffre).mockReturnValue(
      mutationMock<ReturnType<typeof useAdhesionsHooks.useTeleverserIconeOffre>>(),
    );
    vi.mocked(useAdhesionsHooks.useCreerRabais).mockReturnValue(
      mutationMock<ReturnType<typeof useAdhesionsHooks.useCreerRabais>>(),
    );
    vi.mocked(useAdhesionsHooks.useModifierRabais).mockReturnValue(
      mutationMock<ReturnType<typeof useAdhesionsHooks.useModifierRabais>>(),
    );
    vi.mocked(useAdhesionsHooks.useSupprimerRabais).mockReturnValue(
      mutationMock<ReturnType<typeof useAdhesionsHooks.useSupprimerRabais>>(),
    );
  });

  it("affiche les offres existantes de la campagne", () => {
    renderWithProviders(<OffresManager campagne={campagne()} />);

    expect(screen.getByText("Basic", { selector: "span" })).toBeInTheDocument();
  });

  it("Familienpaket: speichert Zuweisungen, Rabatt und Obergrenzen in einem Schritt", () => {
    const modifierMutate = vi.fn();
    vi.mocked(useAdhesionsHooks.useModifierOffre).mockReturnValue({
      mutate: modifierMutate,
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useModifierOffre>);
    const plus = offre({ id: "o2", nom: "PLUS", prix_plein: "50.00" });
    const junior = offre({ id: "o3", nom: "JUNIOR", prix_plein: "10.00" });
    renderWithProviders(<OffresManager campagne={campagne({ offres: [offre(), plus, junior] })} />);

    fireEvent.click(screen.getAllByLabelText("admin_offres.familie_label — Basic")[0]);
    fireEvent.change(screen.getByLabelText("admin_offres.familie_angebot_erwachsene — Basic"), {
      target: { value: "o2" },
    });
    fireEvent.change(screen.getByLabelText("admin_offres.familie_angebot_kinder — Basic"), {
      target: { value: "o3" },
    });
    fireEvent.change(screen.getByLabelText("admin_offres.familie_rabatt — Basic"), {
      target: { value: "10" },
    });
    fireEvent.change(screen.getByLabelText("admin_offres.familie_max_kinder — Basic"), {
      target: { value: "5" },
    });
    fireEvent.click(screen.getAllByText("admin_offres.familie_speichern")[0]);

    expect(modifierMutate).toHaveBeenCalledWith({
      id: "o1",
      payload: {
        ist_familienpaket: true,
        familie_rabatt_pct: "10",
        max_erwachsene: 0,
        max_kinder: 5,
        familie_angebot_hauptperson: null,
        familie_angebot_erwachsene: "o2",
        familie_angebot_kinder: "o3",
      },
    });
  });

  it("Familienpaket: andere Familienpakete sind nicht zuweisbar", () => {
    const paket = offre({ id: "o4", nom: "Familie", ist_familienpaket: true });
    renderWithProviders(<OffresManager campagne={campagne({ offres: [offre(), paket] })} />);
    const wahl = screen.getByLabelText("admin_offres.familie_angebot_erwachsene — Familie");
    expect(wahl).toHaveTextContent("Basic");
    expect(wahl).not.toHaveTextContent("Familie");
  });

  it("crée une nouvelle offre avec avantages, symbole et cible", () => {
    const creerMutate = vi.fn();
    vi.mocked(useAdhesionsHooks.useCreerOffre).mockReturnValue({
      mutate: creerMutate,
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useCreerOffre>);

    renderWithProviders(<OffresManager campagne={campagne({ offres: [] })} />);

    fireEvent.change(screen.getByLabelText("admin_offres.nom_label"), {
      target: { value: "CID Junior" },
    });
    fireEvent.change(screen.getByLabelText("admin_offres.prix_label"), {
      target: { value: "35.00" },
    });
    fireEvent.click(screen.getByText("vorteile.hinzufuegen"));
    fireEvent.change(screen.getByLabelText("vorteile.text_label 1"), {
      target: { value: "Cadeau de bienvenue" },
    });
    fireEvent.change(screen.getByLabelText("vorteile.symbol_label 1"), {
      target: { value: "gift" },
    });
    fireEvent.change(screen.getByLabelText("vorteile.ziel_label 1"), {
      target: { value: "shop" },
    });
    fireEvent.click(screen.getByText("vorteile.hinzufuegen"));
    fireEvent.change(screen.getByLabelText("vorteile.text_label 2"), {
      target: { value: "Adhésion jeune supporter" },
    });
    // Eine leere dritte Zeile wird beim Speichern verworfen.
    fireEvent.click(screen.getByText("vorteile.hinzufuegen"));
    fireEvent.click(screen.getByText("admin_offres.ajouter"));

    expect(creerMutate).toHaveBeenCalledTimes(1);
    const payload = creerMutate.mock.calls[0][0];
    expect(payload).toMatchObject({ campagne: "c1", nom: "CID Junior", prix_plein: "35.00" });
    expect(payload.avantages).toEqual([
      { ordre: 1, texte_fr: "Cadeau de bienvenue", icone: "gift", ziel: "shop" },
      { ordre: 2, texte_fr: "Adhésion jeune supporter", icone: "", ziel: "" },
    ]);
  });

  it("modifie et enregistre les avantages d'une offre existante", () => {
    const modifierMutate = vi.fn();
    vi.mocked(useAdhesionsHooks.useModifierOffre).mockReturnValue({
      mutate: modifierMutate,
      reset: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useModifierOffre>);
    const mitVorteilen = offre({
      avantages: [
        { ordre: 2, texte_fr: "Stimmrecht", texte_de: "", texte_ar: "" },
        { ordre: 1, texte_fr: "Mitgliederpreis", texte_de: "", texte_ar: "", icone: "bag" },
      ],
    });
    renderWithProviders(<OffresManager campagne={campagne({ offres: [mitVorteilen] })} />);

    fireEvent.click(screen.getByText("admin_offres.vorteile_bearbeiten"));
    // Reihenfolge nach `ordre` : erst „Mitgliederpreis“.
    expect(screen.getByLabelText("vorteile.text_label 1")).toHaveValue("Mitgliederpreis");
    expect(screen.getByLabelText("vorteile.text_label 2")).toHaveValue("Stimmrecht");

    fireEvent.change(screen.getByLabelText("vorteile.ziel_label 1"), {
      target: { value: "shop" },
    });
    fireEvent.click(screen.getByLabelText("vorteile.runter 1"));
    fireEvent.click(screen.getByText("admin_offres.vorteile_speichern"));

    expect(modifierMutate).toHaveBeenCalledTimes(1);
    expect(modifierMutate.mock.calls[0][0]).toEqual({
      id: "o1",
      payload: {
        avantages: [
          { ordre: 1, texte_fr: "Stimmrecht", texte_de: "", texte_ar: "", icone: "", ziel: "" },
          {
            ordre: 2,
            texte_fr: "Mitgliederpreis",
            texte_de: "",
            texte_ar: "",
            icone: "bag",
            ziel: "shop",
          },
        ],
        basiert_auf: null,
      },
    });
  });

  it("Erben: Basisangebot wählen, übernommene Vorteile sehen, zusammen speichern", () => {
    const modifierMutate = vi.fn();
    vi.mocked(useAdhesionsHooks.useModifierOffre).mockReturnValue({
      mutate: modifierMutate,
      reset: vi.fn(),
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useModifierOffre>);
    const basic = offre({
      prix_plein: "80.00",
      avantages: [{ ordre: 1, texte_fr: "Tickets", texte_de: "", texte_ar: "" }],
    });
    const plus = offre({ id: "o2", nom: "Plus", prix_plein: "120.00", avantages: [] });
    renderWithProviders(<OffresManager campagne={campagne({ offres: [basic, plus] })} />);

    fireEvent.click(screen.getAllByText("admin_offres.vorteile_bearbeiten")[1]);
    fireEvent.change(screen.getAllByLabelText("admin_offres.basis_label")[0], {
      target: { value: "o1" },
    });
    expect(screen.getByText("✓ Tickets")).toBeInTheDocument();
    fireEvent.click(screen.getByText("admin_offres.vorteile_speichern"));

    expect(modifierMutate.mock.calls[0][0]).toEqual({
      id: "o2",
      payload: { avantages: [], basiert_auf: "o1" },
    });
  });

  it("supprime une offre", () => {
    const supprimerMutate = vi.fn();
    vi.mocked(useAdhesionsHooks.useSupprimerOffre).mockReturnValue({
      mutate: supprimerMutate,
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useSupprimerOffre>);

    renderWithProviders(<OffresManager campagne={campagne()} />);

    fireEvent.click(screen.getByLabelText("admin_offres.supprimer — Basic"));

    expect(supprimerMutate).toHaveBeenCalledWith("o1");
  });

  // Retour utilisateur du 2026-09-29 ("Verwaltung der Mitgliedschaftskampagnen" : "1. Icons für
  // jede Angebotskachel hochladen 2. Färblich highlighten 3. Tags hinzufügen... 'Popular'").
  it("televerse l'icône choisie pour une offre", () => {
    const iconeMutate = vi.fn();
    vi.mocked(useAdhesionsHooks.useTeleverserIconeOffre).mockReturnValue({
      mutate: iconeMutate,
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useTeleverserIconeOffre>);

    renderWithProviders(<OffresManager campagne={campagne()} />);

    const fichier = new File(["contenu"], "icone.png", { type: "image/png" });
    const input = screen.getByLabelText("admin_offres.icone_ajouter — Basic");
    fireEvent.change(input, { target: { files: [fichier] } });

    expect(iconeMutate).toHaveBeenCalledWith({ id: "o1", fichier });
  });

  it("modifie la couleur d'une offre", () => {
    const modifierMutate = vi.fn();
    vi.mocked(useAdhesionsHooks.useModifierOffre).mockReturnValue({
      mutate: modifierMutate,
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useModifierOffre>);

    renderWithProviders(<OffresManager campagne={campagne()} />);

    fireEvent.change(screen.getByLabelText("admin_offres.couleur_label — Basic"), {
      target: { value: "cat_2" },
    });

    expect(modifierMutate).toHaveBeenCalledWith({ id: "o1", payload: { couleur: "cat_2" } });
  });

  it("bascule le tag 'Populaire' d'une offre", () => {
    const modifierMutate = vi.fn();
    vi.mocked(useAdhesionsHooks.useModifierOffre).mockReturnValue({
      mutate: modifierMutate,
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useAdhesionsHooks.useModifierOffre>);

    renderWithProviders(<OffresManager campagne={campagne()} />);

    fireEvent.click(screen.getByLabelText("admin_offres.populaire_label"));

    expect(modifierMutate).toHaveBeenCalledWith({ id: "o1", payload: { populaire: true } });
  });

  it("affiche l'icône existante d'une offre", () => {
    renderWithProviders(
      <OffresManager
        campagne={campagne({ offres: [offre({ icone: "https://cdn.example/icone.png" })] })}
      />,
    );

    expect(screen.getByAltText("admin_offres.icone_alt")).toHaveAttribute(
      "src",
      "https://cdn.example/icone.png",
    );
  });

  it("déplie la gestion des rabais d'une offre", () => {
    renderWithProviders(<OffresManager campagne={campagne()} />);

    expect(screen.queryByText("admin_rabais.titre")).not.toBeInTheDocument();
    fireEvent.click(screen.getByText("admin_offres.gerer_rabais"));

    expect(screen.getByText("admin_rabais.titre")).toBeInTheDocument();
  });

  // Bug remonté par l'utilisateur (2026-09-24) : en accès lecture seule sur
  // "page_campagnes_adhesion", le bouton "Neue Kampagne" était bien désactivé, mais les offres
  // d'une campagne EXISTANTE restaient modifiables — ce test couvre exactement ce chemin
  // (jamais exercé jusqu'ici : OffresManager.test.tsx ne testait que modifiable=true par défaut).
  describe("accès lecture seule (modifiable=false)", () => {
    it("désactive le prix, la visibilité et la suppression d'une offre existante", () => {
      renderWithProviders(<OffresManager campagne={campagne()} modifiable={false} />);

      expect(screen.getByLabelText("admin_offres.prix_label — Basic")).toBeDisabled();
      expect(screen.getByLabelText("admin_offres.visible_label")).toBeDisabled();
      expect(screen.getByLabelText("admin_offres.supprimer — Basic")).toBeDisabled();
    });

    it("désactive l'upload d'icône, la couleur et le tag 'Populaire' d'une offre existante", () => {
      renderWithProviders(<OffresManager campagne={campagne()} modifiable={false} />);

      expect(screen.getByLabelText("admin_offres.icone_ajouter — Basic")).toBeDisabled();
      expect(screen.getByLabelText("admin_offres.couleur_label — Basic")).toBeDisabled();
      expect(screen.getByLabelText("admin_offres.populaire_label")).toBeDisabled();
    });

    it("n'appelle jamais modifierMutation même si on force un changement sur le prix désactivé", () => {
      const modifierMutate = vi.fn();
      vi.mocked(useAdhesionsHooks.useModifierOffre).mockReturnValue({
        mutate: modifierMutate,
        isPending: false,
        isError: false,
      } as unknown as ReturnType<typeof useAdhesionsHooks.useModifierOffre>);

      renderWithProviders(<OffresManager campagne={campagne()} modifiable={false} />);

      const prixInput = screen.getByLabelText("admin_offres.prix_label — Basic");
      fireEvent.change(prixInput, { target: { value: "999.00" } });
      fireEvent.blur(prixInput);

      expect(modifierMutate).not.toHaveBeenCalled();
    });

    it("désactive le formulaire d'ajout d'une nouvelle offre", () => {
      renderWithProviders(<OffresManager campagne={campagne()} modifiable={false} />);

      expect(screen.getByText("admin_offres.ajouter")).toBeDisabled();
    });

    it("laisse tout actif par défaut (modifiable non fourni = true, rétrocompatible)", () => {
      renderWithProviders(<OffresManager campagne={campagne()} />);

      expect(screen.getByLabelText("admin_offres.prix_label — Basic")).not.toBeDisabled();
      expect(screen.getByText("admin_offres.ajouter")).not.toBeDisabled();
    });

    // Suite au retour utilisateur sur le bouton équivalent "Angebote verwalten"
    // (AdminCampagnesPage.test.tsx) : même correctif de libellé ici pour "Gérer les rabais",
    // qui est du même type (dépli d'affichage non désactivé, mais libellé trompeur).
    it("libellé 'voir les rabais' (pas 'gérer') quand modifiable=false, bouton toujours cliquable", () => {
      renderWithProviders(<OffresManager campagne={campagne()} modifiable={false} />);

      expect(screen.queryByText("admin_offres.gerer_rabais")).not.toBeInTheDocument();
      const bouton = screen.getByText("admin_offres.voir_rabais");
      expect(bouton).not.toBeDisabled();

      fireEvent.click(bouton);
      expect(screen.getByText("admin_rabais.titre")).toBeInTheDocument();
    });
  });
});
