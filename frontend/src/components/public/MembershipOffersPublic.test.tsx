import { screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { renderWithProviders } from "../../test/renderWithProviders";
import type { CampagneAdhesion, OffreAdhesion } from "../../types/adhesion";
import MembershipOffersPublic from "./MembershipOffersPublic";

function offre(overrides: Partial<OffreAdhesion> = {}): OffreAdhesion {
  return {
    id: "o1",
    campagne: "c1",
    nom: "CID Basic",
    prix_plein: "30.00",
    description: "Formule de base",
    avantages: [{ ordre: 1, texte_fr: "Newsletter" }],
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
    ...overrides,
  };
}

function campagne(offres: OffreAdhesion[]): CampagneAdhesion {
  return {
    id: "c1",
    nom: "Campagne 2026",
    annee: 2026,
    date_debut: "2026-01-01",
    date_fin: "2026-12-31",
    description: "",
    statut: "publiee",

    date_limite_renouvellement: null,
    familie_max_alter_kind: 17,

    bascule_non_renouveles_le: null,
    created_by: "m1",
    created_at: "2026-01-01T00:00:00Z",
    offres,
  };
}

describe("MembershipOffersPublic", () => {
  it("n'affiche que les offres visibles, triées par prix", () => {
    renderWithProviders(
      <MembershipOffersPublic
        campagne={campagne([
          offre({ id: "o2", nom: "CID Plus", prix_plein: "120.00", ordre: 0 }),
          offre({ id: "o3", nom: "Masquée", visible: false }),
          offre({ id: "o1", nom: "CID Basic", prix_plein: "80.00", ordre: 1 }),
        ])}
      />,
    );

    expect(screen.queryByText("Masquée")).not.toBeInTheDocument();
    const noms = screen.getAllByText(/CID (Basic|Plus)/).map((el) => el.textContent);
    expect(noms).toEqual(["CID Basic", "CID Plus"]);
  });

  it("affiche le prix et les avantages de chaque offre", () => {
    renderWithProviders(<MembershipOffersPublic campagne={campagne([offre()])} />);
    expect(screen.getByText("30,00 €")).toBeInTheDocument();
    expect(screen.getByText("Newsletter")).toBeInTheDocument();
  });

  it("chaque carte renvoie vers /mon-adhesion", () => {
    renderWithProviders(<MembershipOffersPublic campagne={campagne([offre()])} />);
    expect(screen.getByText("membership.choisir").closest("a")).toHaveAttribute(
      "href",
      "/mon-adhesion",
    );
  });

  it("marque l'offre du milieu comme populaire à partir de 3 offres visibles", () => {
    renderWithProviders(
      <MembershipOffersPublic
        campagne={campagne([
          offre({ id: "o1", nom: "CID Basic", ordre: 0 }),
          offre({ id: "o2", nom: "CID Plus", ordre: 1 }),
          offre({ id: "o3", nom: "CID Gold", ordre: 2 }),
        ])}
      />,
    );
    expect(screen.getByText("membership.badge_populaire")).toBeInTheDocument();
  });

  it("sortiert vom günstigsten zum teuersten, „Beliebt“ folgt der Markierung", () => {
    renderWithProviders(
      <MembershipOffersPublic
        campagne={campagne([
          offre({ id: "o1", nom: "CID Basic", prix_plein: "80.00" }),
          offre({ id: "o2", nom: "CID Gold", prix_plein: "1000.00" }),
          offre({ id: "o3", nom: "CID Junior", prix_plein: "20.00" }),
          offre({ id: "o4", nom: "CID Plus", prix_plein: "120.00", populaire: true }),
        ])}
      />,
    );
    expect(screen.getAllByText(/^CID /).map((el) => el.textContent)).toEqual([
      "CID Junior",
      "CID Basic",
      "CID Plus",
      "CID Gold",
    ]);
    const kachel = screen.getByText("membership.badge_populaire").parentElement;
    expect(kachel).toHaveTextContent("CID Plus");
  });

  it("zeigt den Studierendenrabatt, einen Familienrabatt aber nicht", () => {
    const rabais = {
      id: "r1",
      offre: "o1",
      type_rabais: "etudiant" as const,
      label_fr: "Studierende",
      label_de: "",
      label_ar: "",
      montant_reduction: "30.00",
      pct_reduction: null,
      justificatif_requis: true,
      instructions_fr: "",
      instructions_de: "",
      instructions_ar: "",
    };
    renderWithProviders(
      <MembershipOffersPublic
        campagne={campagne([
          offre({
            prix_plein: "80.00",
            rabais: [rabais, { ...rabais, id: "r2", type_rabais: "famille" }],
          }),
        ])}
      />,
    );
    expect(screen.getAllByText("membership.rabatt_nachweis")).toHaveLength(1);
  });

  it("ne rend rien quand aucune offre n'est visible", () => {
    const { container } = renderWithProviders(
      <MembershipOffersPublic campagne={campagne([offre({ visible: false })])} />,
    );
    expect(container.textContent).toBe("");
  });
});
