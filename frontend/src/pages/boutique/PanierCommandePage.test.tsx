import { fireEvent, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import * as useBoutiqueHooks from "../../hooks/useBoutique";
import * as useMembresHooks from "../../hooks/useMembres";
import { useAuthStore } from "../../store/authStore";
import { usePanierStore, type ArticlePanier } from "../../store/panierStore";
import type { Commande } from "../../types/boutique";
import PanierCommandePage from "./PanierCommandePage";

vi.mock("../../hooks/useZahlungshinweise", () => ({
  useZahlungsdaten: () => ({
    data: {
      kontoinhaber: "Clubistes in Deutschland e.V.",
      iban: "DE38 1009 0000 2891 4900 06",
      bic: "",
      bank: "",
      paypal_email: "info@clubistesindeutschland.org",
      paypal_hinweis_de: "",
      paypal_hinweis_fr: "",
    },
    isLoading: false,
    isError: false,
  }),
}));

vi.mock("../../hooks/useBoutique", async () => {
  const actual = await vi.importActual<typeof useBoutiqueHooks>("../../hooks/useBoutique");
  return {
    ...actual,
    usePasserCommande: vi.fn(),
    useVariantesParIds: vi.fn(),
    useInitierPaiementEnLigneCommande: vi.fn(),
    useVerifierBonAchat: vi.fn(),
  };
});

// Die Lieferadresse wird aus der eigenen Mitgliedsfiche vorbelegt (useMembreMoi).
vi.mock("../../hooks/useMembres", async () => {
  const actual = await vi.importActual<typeof useMembresHooks>("../../hooks/useMembres");
  return { ...actual, useMembreMoi: vi.fn() };
});

function articleTest(overrides: Partial<ArticlePanier> = {}): ArticlePanier {
  return {
    varianteId: "v1",
    produitId: "p1",
    nom: "Maillot CA",
    taille: "M",
    couleur: "",
    prixUnitaire: "45.00",
    stockDisponible: 5,
    quantite: 1,
    ...overrides,
  };
}

function commandeResultat(overrides: Partial<Commande> = {}): Commande {
  return {
    id: "c1",
    numero_commande: "CMD-A1B2C3D4",
    membre: "m1",
    nom_destinataire: "Riadh Bchini",
    adresse_livraison: "Musterstr. 1",
    code_postal_livraison: "10115",
    ville_livraison: "Berlin",
    pays_livraison: "Allemagne",
    telephone_livraison: "",
    montant_total: "45.00",
    bon_achat: null,
    montant_bon_achat: "0.00",
    montant_du: "45.00",
    statut: "confirmee",
    mode_paiement: "",
    date_paiement_confirme: null,
    paiement_confirme_par: null,
    reference_paiement: "",
    numero_suivi: "",
    transporteur: "",
    date_expedition: null,
    lignes: [],
    retours: [],
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  };
}

describe("PanierCommandePage", () => {
  let passerCommandeMock: ReturnType<typeof vi.fn>;
  let initierPaiementMock: ReturnType<typeof vi.fn>;
  let verifierBonAchatMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    sessionStorage.clear();
    localStorage.clear();
    usePanierStore.setState({ articles: [] });
    useAuthStore.setState({
      user: { id: "u1", email: "riadh@example.de", role: "membre", langue_preferee: "fr" },
      isAuthenticated: true,
      accessToken: "t",
      refreshToken: "r",
    });

    // Standard: keine Mitgliedsfiche (z. B. Konto ohne Profil) -> Formular bleibt leer.
    vi.mocked(useMembresHooks.useMembreMoi).mockReturnValue({
      data: undefined,
      isLoading: false,
    } as unknown as ReturnType<typeof useMembresHooks.useMembreMoi>);

    passerCommandeMock = vi.fn();
    vi.mocked(useBoutiqueHooks.usePasserCommande).mockReturnValue({
      mutate: passerCommandeMock,
      isPending: false,
      isError: false,
    } as unknown as ReturnType<typeof useBoutiqueHooks.usePasserCommande>);
    // Par défaut : le stock live confirme le stock du panier (5 dispo pour "v1"), pas de
    // changement — les tests dédiés à la revalidation ("ausverkauft") le redéfinissent.
    vi.mocked(useBoutiqueHooks.useVariantesParIds).mockReturnValue({
      data: [{ id: "v1", produit: "p1", taille: "M", couleur: "", stock: 5 }],
      isLoading: false,
    } as unknown as ReturnType<typeof useBoutiqueHooks.useVariantesParIds>);

    initierPaiementMock = vi.fn();
    vi.mocked(useBoutiqueHooks.useInitierPaiementEnLigneCommande).mockReturnValue({
      mutate: initierPaiementMock,
      isPending: false,
    } as unknown as ReturnType<typeof useBoutiqueHooks.useInitierPaiementEnLigneCommande>);

    verifierBonAchatMock = vi.fn();
    vi.mocked(useBoutiqueHooks.useVerifierBonAchat).mockReturnValue({
      mutate: verifierBonAchatMock,
      isPending: false,
    } as unknown as ReturnType<typeof useBoutiqueHooks.useVerifierBonAchat>);
  });

  it("affiche un message quand le panier est vide", () => {
    renderWithProviders(<PanierCommandePage />);
    expect(screen.getByText("commande.panier_vide")).toBeInTheDocument();
  });

  it("füllt die Lieferadresse aus dem Profil vor und lässt Ergänzungen zu", () => {
    vi.mocked(useMembresHooks.useMembreMoi).mockReturnValue({
      data: {
        prenom: "Riadh",
        nom: "Bchini",
        pays: "DE",
        adresse_de: "Profilstraße 7",
        code_postal_de: "50667",
        ville_de: "Köln",
        telephone: "+49 170 1112223",
      },
      isLoading: false,
    } as unknown as ReturnType<typeof useMembresHooks.useMembreMoi>);
    usePanierStore.setState({ articles: [articleTest()] });
    renderWithProviders(<PanierCommandePage />);
    fireEvent.click(screen.getByText("commande.continuer_livraison"));

    expect(screen.getByLabelText("commande.adresse_label")).toHaveValue("Profilstraße 7");
    expect(screen.getByLabelText("commande.code_postal_label")).toHaveValue("50667");
    expect(screen.getByLabelText("commande.ville_label")).toHaveValue("Köln");
    expect(screen.getByLabelText("commande.telephone_label")).toHaveValue("+49 170 1112223");

    // Ergänzen (z. B. c/o) bleibt möglich und geht in die Bestellung.
    fireEvent.change(screen.getByLabelText("commande.adresse_label"), {
      target: { value: "Profilstraße 7, c/o Muster" },
    });
    fireEvent.click(screen.getByText("commande.continuer_confirmation"));
    fireEvent.click(screen.getByText("commande.confirmer_commande"));

    expect(passerCommandeMock).toHaveBeenCalledWith(
      expect.objectContaining({
        adresse_livraison: "Profilstraße 7, c/o Muster",
        code_postal_livraison: "50667",
        ville_livraison: "Köln",
      }),
      expect.anything(),
    );
  });

  it("parcourt les 3 étapes puis appelle passerCommande avec les lignes attendues", () => {
    usePanierStore.setState({ articles: [articleTest()] });
    renderWithProviders(<PanierCommandePage />);

    // Étape 1 — panier
    expect(screen.getByText("Maillot CA")).toBeInTheDocument();
    fireEvent.click(screen.getByText("commande.continuer_livraison"));

    // Étape 2 — livraison
    fireEvent.change(screen.getByLabelText("commande.adresse_label"), {
      target: { value: "Musterstr. 1" },
    });
    fireEvent.change(screen.getByLabelText("commande.code_postal_label"), {
      target: { value: "10115" },
    });
    fireEvent.change(screen.getByLabelText("commande.ville_label"), {
      target: { value: "Berlin" },
    });
    fireEvent.click(screen.getByText("commande.continuer_confirmation"));

    // Étape 3 — confirmation
    expect(screen.getByText("commande.recapitulatif")).toBeInTheDocument();
    fireEvent.click(screen.getByText("commande.confirmer_commande"));

    expect(passerCommandeMock).toHaveBeenCalledWith(
      expect.objectContaining({
        lignes: [{ variante: "v1", quantite: 1 }],
        adresse_livraison: "Musterstr. 1",
        code_postal_livraison: "10115",
        ville_livraison: "Berlin",
      }),
      expect.anything(),
    );
  });

  it("verlangt für Reservierungsartikel keine Lieferadresse (Release 6)", () => {
    usePanierStore.setState({
      articles: [articleTest({ abholung: true, zahlungsfristTage: 7 })],
    });
    renderWithProviders(<PanierCommandePage />);
    fireEvent.click(screen.getByText("commande.continuer_livraison"));

    expect(screen.queryByLabelText("commande.adresse_label")).not.toBeInTheDocument();
    expect(screen.getByText(/commande.abholung_hinweis/)).toBeInTheDocument();
    fireEvent.click(screen.getByText("commande.continuer_confirmation"));
    fireEvent.click(screen.getByText("commande.confirmer_commande"));

    const payload = passerCommandeMock.mock.calls[0][0];
    expect(payload.lignes).toEqual([{ variante: "v1", quantite: 1 }]);
    expect(payload.adresse_livraison).toBeUndefined();
  });

  it("inclut le montant choisi pour une ligne bon d'achat et l'affiche sans taille/couleur", () => {
    usePanierStore.setState({
      articles: [
        articleTest({
          ligneId: "lb1",
          varianteId: "vb1",
          nom: "Bon d'achat CID",
          taille: "",
          couleur: "",
          prixUnitaire: "75.00",
          typeProduit: "bon_achat",
          stockDisponible: 999999,
        }),
      ],
    });
    vi.mocked(useBoutiqueHooks.useVariantesParIds).mockReturnValue({
      data: [{ id: "vb1", produit: "pb1", taille: "", couleur: "", stock: 999999 }],
      isLoading: false,
    } as unknown as ReturnType<typeof useBoutiqueHooks.useVariantesParIds>);

    renderWithProviders(<PanierCommandePage />);

    expect(screen.getByText(/commande.article_bon_achat/)).toBeInTheDocument();

    fireEvent.click(screen.getByText("commande.continuer_livraison"));
    fireEvent.change(screen.getByLabelText("commande.adresse_label"), {
      target: { value: "Musterstr. 1" },
    });
    fireEvent.change(screen.getByLabelText("commande.code_postal_label"), {
      target: { value: "10115" },
    });
    fireEvent.change(screen.getByLabelText("commande.ville_label"), {
      target: { value: "Berlin" },
    });
    fireEvent.click(screen.getByText("commande.continuer_confirmation"));
    fireEvent.click(screen.getByText("commande.confirmer_commande"));

    expect(passerCommandeMock).toHaveBeenCalledWith(
      expect.objectContaining({
        lignes: [{ variante: "vb1", quantite: 1, montant: "75.00" }],
      }),
      expect.anything(),
    );
  });

  it("affiche la réduction quantité appliquée et le total net dans le panier", () => {
    usePanierStore.setState({
      articles: [
        articleTest({
          prixUnitaire: "20.00",
          quantite: 5,
          stockDisponible: 10,
          reglesReduction: [
            {
              id: "r1",
              produit: "p1",
              seuil_quantite: 5,
              type_reduction: "article_offert",
              pourcentage: null,
              actif: true,
              created_at: "2026-01-01T00:00:00Z",
              updated_at: "2026-01-01T00:00:00Z",
            },
          ],
        }),
      ],
    });
    renderWithProviders(<PanierCommandePage />);

    expect(screen.getByText(/commande.article_offert_applique/)).toBeInTheDocument();
    // 5 x 20€ = 100€ brut, 1 offert (5 // 5) => 80€ net — affiché sur la ligne ET le total.
    expect(screen.getAllByText("80,00 €")).toHaveLength(2);
  });

  it("marque un article ausverkauft quand le stock live est à 0 et bloque la suite", () => {
    usePanierStore.setState({ articles: [articleTest()] });
    vi.mocked(useBoutiqueHooks.useVariantesParIds).mockReturnValue({
      data: [{ id: "v1", produit: "p1", taille: "M", couleur: "", stock: 0 }],
      isLoading: false,
    } as unknown as ReturnType<typeof useBoutiqueHooks.useVariantesParIds>);

    renderWithProviders(<PanierCommandePage />);

    expect(screen.getByText("commande.article_ausverkauft")).toBeInTheDocument();
    expect(screen.getByText("commande.continuer_livraison")).toBeDisabled();
  });

  it("marque un article ausverkauft quand la variante n'est plus renvoyée par le serveur (produit dépublié)", () => {
    usePanierStore.setState({ articles: [articleTest()] });
    vi.mocked(useBoutiqueHooks.useVariantesParIds).mockReturnValue({
      data: [],
      isLoading: false,
    } as unknown as ReturnType<typeof useBoutiqueHooks.useVariantesParIds>);

    renderWithProviders(<PanierCommandePage />);

    expect(screen.getByText("commande.article_ausverkauft")).toBeInTheDocument();
  });

  it("affiche le numéro de commande et vide le panier après succès", () => {
    usePanierStore.setState({ articles: [articleTest()] });
    passerCommandeMock.mockImplementation((_payload, { onSuccess }) => {
      onSuccess(commandeResultat());
    });

    renderWithProviders(<PanierCommandePage />);
    fireEvent.click(screen.getByText("commande.continuer_livraison"));
    fireEvent.change(screen.getByLabelText("commande.adresse_label"), {
      target: { value: "Musterstr. 1" },
    });
    fireEvent.change(screen.getByLabelText("commande.code_postal_label"), {
      target: { value: "10115" },
    });
    fireEvent.change(screen.getByLabelText("commande.ville_label"), {
      target: { value: "Berlin" },
    });
    fireEvent.click(screen.getByText("commande.continuer_confirmation"));
    fireEvent.click(screen.getByText("commande.confirmer_commande"));

    expect(screen.getByText("commande.confirmee_titre")).toBeInTheDocument();
    expect(usePanierStore.getState().articles).toEqual([]);
  });

  // Paiement en ligne (ajouté le 2026-09-17, même principe que CotisationStepperPage) — la
  // commande fraîchement passée reste "en_attente" tant que le paiement n'a pas été confirmé.
  function passerCommandeEtConfirmer() {
    usePanierStore.setState({ articles: [articleTest()] });
    passerCommandeMock.mockImplementation((_payload, { onSuccess }) => {
      onSuccess(commandeResultat({ statut: "en_attente" }));
    });
    renderWithProviders(<PanierCommandePage />);
    fireEvent.click(screen.getByText("commande.continuer_livraison"));
    fireEvent.change(screen.getByLabelText("commande.adresse_label"), {
      target: { value: "Musterstr. 1" },
    });
    fireEvent.change(screen.getByLabelText("commande.code_postal_label"), {
      target: { value: "10115" },
    });
    fireEvent.change(screen.getByLabelText("commande.ville_label"), {
      target: { value: "Berlin" },
    });
    fireEvent.click(screen.getByText("commande.continuer_confirmation"));
    fireEvent.click(screen.getByText("commande.confirmer_commande"));
  }

  // Paiement en ligne mis en pause côté UI depuis le 2026-09-19 (retour utilisateur, voir
  // PAIEMENT_EN_LIGNE_ACTIF/docstring de module) : les boutons Stripe/PayPal réels ne sont plus
  // affichés, remplacés par les coordonnées bancaires/PayPal de l'association.
  it("affiche les coordonnées de paiement hors ligne quand la commande reste en_attente après passer()", () => {
    passerCommandeEtConfirmer();

    expect(screen.queryByText("commande.payer_stripe")).not.toBeInTheDocument();
    expect(screen.queryByText("commande.payer_paypal")).not.toBeInTheDocument();
    expect(screen.getByText("commande.payer_hors_ligne_titre")).toBeInTheDocument();
    expect(screen.getByText("paiement_instructions.virement_titre")).toBeInTheDocument();
    expect(screen.getByText("DE38 1009 0000 2891 4900 06")).toBeInTheDocument();
    expect(screen.getByText("paiement_instructions.paypal_titre")).toBeInTheDocument();
    expect(screen.getByText("info@clubistesindeutschland.org")).toBeInTheDocument();
    expect(screen.getByText("commande.payer_plus_tard")).toBeInTheDocument();
    expect(initierPaiementMock).not.toHaveBeenCalled();
  });

  it("ne propose pas de payer en ligne quand la commande est déjà confirmée (statut par défaut)", () => {
    usePanierStore.setState({ articles: [articleTest()] });
    passerCommandeMock.mockImplementation((_payload, { onSuccess }) => {
      onSuccess(commandeResultat());
    });
    renderWithProviders(<PanierCommandePage />);
    fireEvent.click(screen.getByText("commande.continuer_livraison"));
    fireEvent.change(screen.getByLabelText("commande.adresse_label"), {
      target: { value: "Musterstr. 1" },
    });
    fireEvent.change(screen.getByLabelText("commande.code_postal_label"), {
      target: { value: "10115" },
    });
    fireEvent.change(screen.getByLabelText("commande.ville_label"), {
      target: { value: "Berlin" },
    });
    fireEvent.click(screen.getByText("commande.continuer_confirmation"));
    fireEvent.click(screen.getByText("commande.confirmer_commande"));

    expect(screen.queryByText("commande.payer_stripe")).not.toBeInTheDocument();
    expect(screen.getByText("commande.retour_catalogue")).toBeInTheDocument();
  });

  // Les 2 tests ci-dessous remplacent les anciens "initie le paiement Stripe et redirige vers
  // l'URL renvoyée" / "affiche une erreur si l'initiation du paiement PayPal échoue", qui
  // exerçaient les boutons Stripe/PayPal réels désormais masqués (PAIEMENT_EN_LIGNE_ACTIF=false,
  // voir docstring de module) — le code de paiement en ligne (useInitierPaiementEnLigneCommande)
  // reste intact mais n'est plus jamais appelé depuis cette page pour le moment.
  it("n'appelle jamais la passerelle réelle depuis l'écran de confirmation (paiement en ligne en pause)", () => {
    Object.defineProperty(window, "location", {
      writable: true,
      value: { ...window.location, href: "" },
    });

    passerCommandeEtConfirmer();

    expect(initierPaiementMock).not.toHaveBeenCalled();
    expect(window.location.href).toBe("");
    expect(screen.queryByText("commande.erreur_paiement")).not.toBeInTheDocument();
  });

  // --- Bon d'achat au checkout (demande utilisateur du 2026-09-23) ---

  function allerEtapeConfirmation() {
    usePanierStore.setState({ articles: [articleTest()] });
    renderWithProviders(<PanierCommandePage />);
    fireEvent.click(screen.getByText("commande.continuer_livraison"));
    fireEvent.change(screen.getByLabelText("commande.adresse_label"), {
      target: { value: "Musterstr. 1" },
    });
    fireEvent.change(screen.getByLabelText("commande.code_postal_label"), {
      target: { value: "10115" },
    });
    fireEvent.change(screen.getByLabelText("commande.ville_label"), {
      target: { value: "Berlin" },
    });
    fireEvent.click(screen.getByText("commande.continuer_confirmation"));
  }

  it("applique un bon d'achat vérifié et déduit son solde du total affiché", () => {
    verifierBonAchatMock.mockImplementation((_payload, { onSuccess }) => {
      onSuccess({
        code: "BON-ABC12345",
        solde: "20.00",
        statut: "actif",
        date_expiration: "2029-01-01T00:00:00Z",
        utilisable: true,
      });
    });
    allerEtapeConfirmation();

    fireEvent.change(screen.getByPlaceholderText("commande.bon_achat_placeholder"), {
      target: { value: "bon-abc12345" },
    });
    fireEvent.click(screen.getByText("commande.bon_achat_verifier"));

    expect(verifierBonAchatMock).toHaveBeenCalledWith({ code: "bon-abc12345" }, expect.anything());
    // 45,00 € (total du panier) - 20,00 € (solde du bon) = 25,00 €.
    expect(screen.getByText("25,00 €")).toBeInTheDocument();

    fireEvent.click(screen.getByText("commande.confirmer_commande"));
    expect(passerCommandeMock).toHaveBeenCalledWith(
      expect.objectContaining({ code_bon_achat: "BON-ABC12345" }),
      expect.anything(),
    );
  });

  it("affiche une erreur si le code de bon d'achat n'est pas utilisable", () => {
    verifierBonAchatMock.mockImplementation((_payload, { onSuccess }) => {
      onSuccess({
        code: "BON-EXPIRE",
        solde: "10.00",
        statut: "actif",
        date_expiration: "2020-01-01T00:00:00Z",
        utilisable: false,
      });
    });
    allerEtapeConfirmation();

    fireEvent.change(screen.getByPlaceholderText("commande.bon_achat_placeholder"), {
      target: { value: "BON-EXPIRE" },
    });
    fireEvent.click(screen.getByText("commande.bon_achat_verifier"));

    expect(screen.getByText("commande.bon_achat_inutilisable")).toBeInTheDocument();
  });

  it("retirer le bon d'achat appliqué revient au total plein", () => {
    verifierBonAchatMock.mockImplementation((_payload, { onSuccess }) => {
      onSuccess({
        code: "BON-ABC12345",
        solde: "20.00",
        statut: "actif",
        date_expiration: "2029-01-01T00:00:00Z",
        utilisable: true,
      });
    });
    allerEtapeConfirmation();

    fireEvent.change(screen.getByPlaceholderText("commande.bon_achat_placeholder"), {
      target: { value: "BON-ABC12345" },
    });
    fireEvent.click(screen.getByText("commande.bon_achat_verifier"));
    fireEvent.click(screen.getByText("commande.bon_achat_retirer"));

    fireEvent.click(screen.getByText("commande.confirmer_commande"));
    expect(passerCommandeMock).toHaveBeenCalledWith(
      expect.not.objectContaining({ code_bon_achat: expect.anything() }),
      expect.anything(),
    );
  });

  it("propose un lien vers le catalogue (catégorie bon d'achat) à l'étape de confirmation", () => {
    // Depuis le 2026-09-23, un bon d'achat s'achète comme un produit du catalogue ordinaire
    // (voir CataloguePage) — il n'y a plus de page d'achat dédiée à lier ici.
    allerEtapeConfirmation();
    expect(screen.getByText("commande.bon_achat_acheter_lien").closest("a")).toHaveAttribute(
      "href",
      "/boutique",
    );
  });
});
