/**
 * Cartes d'offres d'adhésion façon https://www.mycid.org/membership (demande utilisateur du
 * 2026-09-26, plan "Öffentliche mycid.org-Startseite" section C.2) — affichées à un visiteur/
 * membre non-actif tant qu'il n'a pas d'adhésion payée pour la campagne active (voir
 * MembershipSection.tsx, qui bascule vers le récapitulatif "déjà membre" sinon).
 *
 * Reprend les mêmes données que MonAdhesionPage.tsx (mêmes hooks, mêmes champs OffreAdhesion)
 * mais dans un layout de cartes tarifaires côte à côte plutôt qu'une liste dépliable — le
 * choix effectif d'une offre (rabais, souscription) reste réservé à /mon-adhesion, jamais
 * dupliqué ici (chaque carte ne fait que renvoyer vers cette page, décision utilisateur :
 * "Button 'Mitglieder Werden' ... Mit Absprung auf 'Meine Mitgliedshaft'").
 */
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import type { CampagneAdhesion, OffreAdhesion } from "../../types/adhesion";
import {
  basisName,
  eigeneVorteile,
  nachPreis,
  preisNachRabatt,
  rabaisBezeichnung,
  rabattWert,
  startpreis,
  wahlRabatte,
} from "../adhesions/angebotsLogik";
import { formatEuro } from "../adhesions/familienpreis";
import { uebersetzt } from "../../utils/uebersetzung";
import { vorteilText } from "../adhesions/vorteile";

const ACCENTS = ["border-t-cat-1", "border-t-cat-2", "border-t-cat-3"] as const;
const ACCENT_NEUTRE = "border-t-text-tertiary/30";

function accentOffre(index: number): string {
  return ACCENTS[index] ?? ACCENT_NEUTRE;
}

interface MembershipOffersPublicProps {
  campagne: CampagneAdhesion;
}

export default function MembershipOffersPublic({ campagne }: MembershipOffersPublicProps) {
  const { t, i18n } = useTranslation("public");
  const offres: OffreAdhesion[] = nachPreis(
    campagne.offres.filter((o) => o.visible),
    campagne.offres,
  );

  if (offres.length === 0) return null;

  // „Beliebt“ : das in der Verwaltung markierte Angebot ; ohne Markierung wie bisher das mittlere
  // ab drei Angeboten (gleiche Regel wie in „Meine Mitgliedschaft“).
  const markiert = offres.some((o) => o.populaire);
  const indexMitte = offres.length >= 3 ? Math.floor(offres.length / 2) : -1;

  return (
    <div>
      <h2 className="font-display text-2xl font-bold text-text-primary">
        {t("membership.titre", { annee: campagne.annee })}
      </h2>
      <p className="mt-1 text-sm text-text-secondary">{t("membership.sous_titre")}</p>

      <div className="mt-6 flex flex-wrap justify-center gap-4">
        {offres.map((offre, index) => {
          const avantages = eigeneVorteile(offre);
          const basis = basisName(offre, campagne.offres);
          const populaire = markiert ? offre.populaire : index === indexMitte;
          const preis = startpreis(offre, campagne.offres);
          const rabatte = wahlRabatte(offre).filter((r) => rabattWert(r));

          return (
            <div
              key={offre.id}
              className={`relative flex flex-col rounded-cid-lg border-t-4 bg-bg-primary p-5 shadow-sm w-full sm:w-[calc(50%_-_0.5rem)] ${
                offres.length === 4
                  ? "lg:w-[calc(25%_-_0.75rem)]"
                  : "lg:w-[calc(33.333%_-_0.667rem)]"
              } ${accentOffre(index)} ${populaire ? "ring-2 ring-ca" : ""}`}
            >
              {populaire && (
                <span className="absolute -top-3 left-1/2 -translate-x-1/2 rounded-full bg-ca px-3 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-white">
                  {t("membership.badge_populaire")}
                </span>
              )}
              <div className="text-center text-sm font-semibold uppercase tracking-wide text-text-tertiary">
                {uebersetzt(offre, "nom")}
              </div>
              <div className="mt-2 text-center font-display text-3xl font-bold text-text-primary">
                {formatEuro(preis)}
              </div>
              {rabatte.map((r) => (
                <div
                  key={r.id}
                  className="mt-1.5 self-center rounded-full bg-status-successBg px-2.5 py-0.5 text-center text-xs font-semibold text-status-successText"
                >
                  {t(r.justificatif_requis ? "membership.rabatt_nachweis" : "membership.rabatt", {
                    name: rabaisBezeichnung(r, i18n.language ?? "de"),
                    preis: formatEuro(preisNachRabatt(preis, r)),
                  })}
                </div>
              ))}
              {/* Mitte füllt den freien Platz, damit der Button in jeder Kachel unten sitzt. */}
              <div className="flex flex-1 flex-col">
                {offre.description && (
                  <p className="mt-2 text-center text-sm text-text-secondary">
                    {uebersetzt(offre, "description")}
                  </p>
                )}

                {basis && (
                  <p className="mt-4 text-sm font-semibold text-text-primary">
                    {t(avantages.length > 0 ? "membership.basis_plus" : "membership.basis_alle", {
                      name: basis,
                    })}
                  </p>
                )}
                {avantages.length > 0 && (
                  <ul className="mt-4 space-y-1.5">
                    {avantages.map((av) => (
                      <li
                        key={av.ordre}
                        className="flex items-start gap-1.5 text-sm text-text-secondary"
                      >
                        <span className="shrink-0 font-bold text-ca" aria-hidden="true">
                          ✓
                        </span>
                        {vorteilText(av)}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <Link
                to="/mon-adhesion"
                className="mt-5 w-full rounded-cid bg-ca px-4 py-2 text-center text-sm font-semibold text-white transition hover:bg-cad"
              >
                {t("membership.choisir")}
              </Link>
            </div>
          );
        })}
      </div>
    </div>
  );
}
