/**
 * Gestion des offres d'une campagne — panneau dépliable d'AdminCampagnesPage (demande
 * utilisateur du 2026-09-16, analogue à OffreAdhesionInline de Django Admin — voir
 * apps/adhesions/admin.py). Remplace le renvoi vers Django Admin acté dans une itération
 * précédente (voir historique du docstring d'AdminCampagnesPage).
 *
 * Vorteile (Release 2026.11) : statt des Textfelds „ein Vorteil pro Zeile“ gibt es den
 * VorteileEditor (Text, Symbol, Ziel-Link, Reihenfolge, Vorschau). Er dient beim Anlegen eines
 * Angebots und – neu – auch beim Bearbeiten eines bestehenden Angebots (vorher ging das nur über
 * Django Admin). Wie bisher wird nur der Text in `texte_fr` eingetragen (texte_de/ar bleiben
 * über Django Admin editierbar, cf. RabaisManager).
 *
 * Lecture seule (task #216, 2026-09-24) : `modifiable` (optionnel, défaut `true`, voir
 * AdminCampagnesPage) désactive l'ajout/modification/suppression d'offres et se propage à
 * RabaisManager.
 */
import UebersetzungenButton from "../ui/UebersetzungenButton";
import { useState, type ChangeEvent, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import {
  useCreerOffre,
  useModifierOffre,
  useSupprimerOffre,
  useTeleverserIconeOffre,
} from "../../hooks/useAdhesions";
import type {
  AvantageOffre,
  CampagneAdhesion,
  CouleurOffre,
  KartenStil,
  OffreAdhesion,
  OffreCreatePayload,
} from "../../types/adhesion";
import { extractApiErrorMessage } from "../../utils/apiError";
import { KARTEN_STILE } from "./kartenstile";
import BasisAuswahl from "./BasisAuswahl";
import FamilieKonfig from "./FamilieKonfig";
import RabaisManager from "./RabaisManager";
import {
  basisName,
  moeglicheBasis,
  nachPreis,
  preisNachRabatt,
  rabaisBezeichnung,
  rabattWert,
} from "./angebotsLogik";
import { formatEuro } from "./familienpreis";
import VorteileEditor from "./VorteileEditor";
import { vorteileFuerSpeichern } from "./vorteile";

// Retour utilisateur du 2026-09-29 ("Verwaltung der Mitgliedschaftskampagnen" : "2. Färblich
// highlighten") — reprend les 3 mêmes emplacements que ACCENTS_OFFRE côté MonAdhesionPage.tsx,
// jamais un sélecteur de couleur libre (voir le docstring backend de CouleurOffre).
const OPTIONS_COULEUR: CouleurOffre[] = ["", "cat_1", "cat_2", "cat_3"];

// Look der digitalen Mitgliedskarte (2026-10-06) — leer = Rubin (CID-Rot).
const OPTIONS_KARTENSTIL: KartenStil[] = [...KARTEN_STILE];

// Änderungen während der Kampagne (28.12.2026), je Angebot einstellbar.
const SCHALTER = ["upgrade_moeglich", "fuer_weitere_personen", "buero_zustimmung"] as const;

function formulaireInitial(
  campagneId: string,
): OffreCreatePayload & { avantages: AvantageOffre[] } {
  return {
    campagne: campagneId,
    nom: "",
    prix_plein: "0.00",
    description: "",
    condition_age_min: null,
    condition_age_max: null,
    visible: true,
    ordre: 0,
    avantages: [],
    basiert_auf: null,
  };
}

export default function OffresManager({
  campagne,
  modifiable = true,
}: {
  campagne: CampagneAdhesion;
  modifiable?: boolean;
}) {
  const { t, i18n } = useTranslation(["adhesions", "common"]);
  const creerMutation = useCreerOffre();
  const modifierMutation = useModifierOffre();
  const supprimerMutation = useSupprimerOffre();
  const iconeMutation = useTeleverserIconeOffre();

  const [form, setForm] = useState(() => formulaireInitial(campagne.id));
  const [offreDepliee, setOffreDepliee] = useState<string | null>(null);
  // Vorteile bestehender Angebote : je ein Entwurf, gespeichert erst per Knopf.
  const [vorteileOffen, setVorteileOffen] = useState<string | null>(null);
  const [basisEntwurf, setBasisEntwurf] = useState<string | null>(null);
  const [vorteileEntwurf, setVorteileEntwurf] = useState<AvantageOffre[]>([]);

  function vorteileOeffnen(offre: OffreAdhesion) {
    if (vorteileOffen === offre.id) {
      setVorteileOffen(null);
      return;
    }
    modifierMutation.reset();
    setBasisEntwurf(offre.basiert_auf ?? null);
    setVorteileEntwurf(
      offre.avantages
        .slice()
        .sort((a, b) => a.ordre - b.ordre)
        .map((v) => ({ ...v, icone: v.icone ?? "", ziel: v.ziel ?? "" })),
    );
    setVorteileOffen(offre.id);
  }

  function vorteileSpeichern(offreId: string) {
    if (!modifiable) return;
    modifierMutation.mutate(
      {
        id: offreId,
        payload: { avantages: vorteileFuerSpeichern(vorteileEntwurf), basiert_auf: basisEntwurf },
      },
      { onSuccess: () => setVorteileOffen(null) },
    );
  }

  function handleAjouter(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    creerMutation.mutate(
      { ...form, avantages: vorteileFuerSpeichern(form.avantages) },
      { onSuccess: () => setForm(formulaireInitial(campagne.id)) },
    );
  }

  // Garde de défense en profondeur (2026-09-24, retour utilisateur task #216) : le `disabled`
  // sur les champs correspondants bloque déjà l'interaction utilisateur normale (un input/
  // checkbox disabled ne peut recevoir ni focus ni clic réel) — mais ces deux handlers sont
  // déclenchés par onBlur/onChange, pas par un <button disabled>, donc rien n'empêche un appel
  // programmatique de les invoquer quand même. Le backend reste la seule source de vérité
  // (rejette de toute façon en 403), mais ce garde évite un appel réseau inutile/trompeur.
  function toggleVisible(offreId: string, visible: boolean) {
    if (!modifiable) return;
    modifierMutation.mutate({ id: offreId, payload: { visible } });
  }

  function modifierPrix(offreId: string, valeur: string) {
    if (!modifiable) return;
    modifierMutation.mutate({ id: offreId, payload: { prix_plein: valeur } });
  }

  function modifierCouleur(offreId: string, couleur: CouleurOffre) {
    if (!modifiable) return;
    modifierMutation.mutate({ id: offreId, payload: { couleur } });
  }

  function modifierKartenstil(offreId: string, kartenstil: KartenStil | "") {
    if (!modifiable) return;
    modifierMutation.mutate({ id: offreId, payload: { kartenstil } });
  }

  function togglePopulaire(offreId: string, populaire: boolean) {
    if (!modifiable) return;
    modifierMutation.mutate({ id: offreId, payload: { populaire } });
  }

  function schalterAendern(
    offreId: string,
    feld: (typeof SCHALTER)[number] | "familie_waehlbar",
    an: boolean,
  ) {
    if (!modifiable) return;
    modifierMutation.mutate({ id: offreId, payload: { [feld]: an } });
  }

  function handleIconeChange(offreId: string, e: ChangeEvent<HTMLInputElement>) {
    if (!modifiable) return;
    const fichier = e.target.files?.[0];
    if (!fichier) return;
    iconeMutation.mutate({ id: offreId, fichier });
    e.target.value = "";
  }

  return (
    <div className="mt-2 rounded-cid border border-text-tertiary/20 bg-bg-tertiary/30 p-3">
      <h3 className="mb-2 text-xs font-bold text-text-primary">{t("admin_offres.titre")}</h3>

      <div className="space-y-2">
        {nachPreis(campagne.offres).map((offre) => (
          <div
            key={offre.id}
            className="rounded-cid border border-text-tertiary/20 bg-bg-primary p-2"
          >
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="flex flex-1 flex-wrap items-center gap-2 font-semibold text-text-primary">
                {offre.nom}
                {offre.basiert_auf && (
                  <span className="rounded-full bg-bg-tertiary px-2 py-0.5 text-[11px] font-medium text-text-secondary">
                    {t("admin_offres.basis_chip", { name: basisName(offre, campagne.offres) })}
                  </span>
                )}
                {/* Rabatte ohne Aufklappen sichtbar, mit dem Preis danach. */}
                {offre.rabais.map((r) => (
                  <span
                    key={r.id}
                    className="rounded-full bg-status-successBg px-2 py-0.5 text-[11px] font-medium text-status-successText"
                  >
                    {rabaisBezeichnung(r, i18n.language ?? "de")} {rabattWert(r)} →{" "}
                    {formatEuro(preisNachRabatt(Number(offre.prix_plein), r))}
                  </span>
                ))}
              </span>
              <label className="flex items-center gap-1 text-[10px] text-text-secondary">
                {t("admin_offres.prix_label")}
                <input
                  type="number"
                  min="0"
                  step="0.01"
                  aria-label={`${t("admin_offres.prix_label")} — ${offre.nom}`}
                  defaultValue={offre.prix_plein}
                  onBlur={(e) => modifierPrix(offre.id, e.target.value)}
                  disabled={!modifiable}
                  title={!modifiable ? (t("common:acces.lecture_seule_tooltip") ?? "") : ""}
                  className="w-16 rounded-cid border border-text-tertiary/30 px-1 py-0.5 text-xs disabled:opacity-40"
                />
              </label>
              <label className="flex items-center gap-1 text-[10px] text-text-secondary">
                <input
                  type="checkbox"
                  checked={offre.visible}
                  onChange={(e) => toggleVisible(offre.id, e.target.checked)}
                  disabled={!modifiable}
                  title={!modifiable ? (t("common:acces.lecture_seule_tooltip") ?? "") : ""}
                />
                {t("admin_offres.visible_label")}
              </label>
              {/* Retour utilisateur (2026-09-24, task #216) : même principe que le bouton
                  "gérer les offres" de AdminCampagnesPage — c'est un dépli/repli d'affichage,
                  pas une action d'écriture, mais le libellé en lecture seule doit refléter
                  qu'aucune modification n'est possible derrière. */}
              {modifiable && (
                <UebersetzungenButton
                  modell="adhesions.offreadhesion"
                  objektId={offre.id}
                  className="rounded-cid border border-text-tertiary/30 px-2 py-1 text-xs text-text-secondary hover:bg-bg-tertiary"
                />
              )}
              <button
                type="button"
                onClick={() => setOffreDepliee((cur) => (cur === offre.id ? null : offre.id))}
                className="rounded-cid border border-text-tertiary/30 px-2 py-1 text-xs text-text-secondary hover:bg-bg-tertiary"
              >
                {offreDepliee === offre.id
                  ? t("admin_offres.masquer_rabais")
                  : modifiable
                    ? t("admin_offres.gerer_rabais")
                    : t("admin_offres.voir_rabais")}
              </button>
              <button
                type="button"
                onClick={() => vorteileOeffnen(offre)}
                aria-expanded={vorteileOffen === offre.id}
                className="rounded-cid border border-text-tertiary/30 px-2 py-1 text-xs text-text-secondary hover:bg-bg-tertiary"
              >
                {vorteileOffen === offre.id
                  ? t("admin_offres.vorteile_ausblenden")
                  : modifiable
                    ? t("admin_offres.vorteile_bearbeiten")
                    : t("admin_offres.vorteile_ansehen")}
              </button>
              <button
                type="button"
                onClick={() => supprimerMutation.mutate(offre.id)}
                disabled={!modifiable}
                title={!modifiable ? (t("common:acces.lecture_seule_tooltip") ?? "") : ""}
                className="text-text-tertiary hover:text-status-dangerText disabled:opacity-40"
                aria-label={`${t("admin_offres.supprimer")} — ${offre.nom}`}
              >
                ✕
              </button>
            </div>
            {/* Retour utilisateur du 2026-09-29 ("Verwaltung der Mitgliedschaftskampagnen" :
                "1. Icons für jede Angebotskachel hochladen 2. Färblich highlighten 3. Tags
                hinzufügen wie... der Tag 'Popular'") — appliqué en PATCH immédiat, même
                principe que toggleVisible/modifierPrix ci-dessus. */}
            <div className="mt-2 flex flex-wrap items-center gap-2 border-t border-text-tertiary/10 pt-2 text-xs">
              {offre.icone ? (
                <img
                  src={offre.icone}
                  alt={t("admin_offres.icone_alt", { nom: offre.nom })}
                  className="h-8 w-8 rounded-cid object-cover"
                />
              ) : (
                <span className="flex h-8 w-8 items-center justify-center rounded-cid border border-dashed border-text-tertiary/30 text-[10px] text-text-tertiary">
                  {t("admin_offres.icone_label")}
                </span>
              )}
              <input
                type="file"
                accept="image/*"
                aria-label={`${offre.icone ? t("admin_offres.icone_changer") : t("admin_offres.icone_ajouter")} — ${offre.nom}`}
                onChange={(e) => handleIconeChange(offre.id, e)}
                disabled={!modifiable}
                title={!modifiable ? (t("common:acces.lecture_seule_tooltip") ?? "") : ""}
                className="w-32 text-[10px] text-text-secondary disabled:opacity-40"
              />
              <label className="flex items-center gap-1 text-[10px] text-text-secondary">
                {t("admin_offres.couleur_label")}
                <select
                  aria-label={`${t("admin_offres.couleur_label")} — ${offre.nom}`}
                  value={offre.couleur}
                  onChange={(e) => modifierCouleur(offre.id, e.target.value as CouleurOffre)}
                  disabled={!modifiable}
                  title={!modifiable ? (t("common:acces.lecture_seule_tooltip") ?? "") : ""}
                  className="rounded-cid border border-text-tertiary/30 px-1 py-0.5 text-xs disabled:opacity-40"
                >
                  {OPTIONS_COULEUR.map((valeur) => (
                    <option key={valeur || "auto"} value={valeur}>
                      {valeur === ""
                        ? t("admin_offres.couleur_auto")
                        : t(`admin_offres.couleur_${valeur}`)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex items-center gap-1 text-[10px] text-text-secondary">
                {t("admin_offres.kartenstil_label")}
                <select
                  aria-label={`${t("admin_offres.kartenstil_label")} — ${offre.nom}`}
                  value={offre.kartenstil ?? ""}
                  onChange={(e) => modifierKartenstil(offre.id, e.target.value as KartenStil | "")}
                  disabled={!modifiable}
                  title={!modifiable ? (t("common:acces.lecture_seule_tooltip") ?? "") : ""}
                  className="rounded-cid border border-text-tertiary/30 px-1 py-0.5 text-xs disabled:opacity-40"
                >
                  <option value="">{t("admin_offres.kartenstil_standard")}</option>
                  {OPTIONS_KARTENSTIL.map((wert) => (
                    <option key={wert} value={wert}>
                      {t(`admin_offres.kartenstil_${wert}`)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex items-center gap-1 text-[10px] text-text-secondary">
                <input
                  type="checkbox"
                  checked={offre.populaire}
                  onChange={(e) => togglePopulaire(offre.id, e.target.checked)}
                  disabled={!modifiable}
                  title={!modifiable ? (t("common:acces.lecture_seule_tooltip") ?? "") : ""}
                />
                {t("admin_offres.populaire_label")}
              </label>
              {!offre.ist_familienpaket && campagne.offres.some((o) => o.ist_familienpaket) && (
                <label className="flex items-center gap-1 text-[10px] text-text-secondary">
                  <input
                    type="checkbox"
                    checked={offre.familie_waehlbar ?? true}
                    onChange={(e) =>
                      schalterAendern(offre.id, "familie_waehlbar", e.target.checked)
                    }
                    disabled={!modifiable}
                    aria-label={`${t("admin_offres.familie_waehlbar")} — ${offre.nom}`}
                    title={!modifiable ? (t("common:acces.lecture_seule_tooltip") ?? "") : ""}
                  />
                  {t("admin_offres.familie_waehlbar")}
                </label>
              )}
              {!offre.ist_familienpaket && (
                <fieldset className="flex w-full flex-wrap items-center gap-x-4 gap-y-1 rounded-cid bg-bg-tertiary/40 p-2">
                  <legend className="sr-only">
                    {t("admin_offres.waehrend_kampagne")} — {offre.nom}
                  </legend>
                  <span aria-hidden="true" className="text-[10px] font-semibold text-text-primary">
                    {t("admin_offres.waehrend_kampagne")}
                  </span>
                  {SCHALTER.map((feld) => (
                    <label
                      key={feld}
                      className="flex items-center gap-1 text-[10px] text-text-secondary"
                    >
                      <input
                        type="checkbox"
                        checked={offre[feld] ?? false}
                        onChange={(e) => schalterAendern(offre.id, feld, e.target.checked)}
                        disabled={
                          !modifiable ||
                          (feld === "buero_zustimmung" &&
                            !offre.upgrade_moeglich &&
                            !offre.fuer_weitere_personen)
                        }
                        title={!modifiable ? (t("common:acces.lecture_seule_tooltip") ?? "") : ""}
                      />
                      {t(`admin_offres.${feld}`)}
                    </label>
                  ))}
                </fieldset>
              )}
              <FamilieKonfig
                key={`${offre.id}-${offre.ist_familienpaket}`}
                offre={offre}
                angebote={campagne.offres}
                modifiable={modifiable}
              />
              {iconeMutation.isError && (
                <p className="w-full text-[10px] text-status-dangerText">
                  {extractApiErrorMessage(iconeMutation.error, t("admin_offres.erreur_icone"))}
                </p>
              )}
            </div>
            {vorteileOffen === offre.id && (
              <div className="mt-2 border-t border-text-tertiary/10 pt-2">
                {!offre.ist_familienpaket && (
                  <BasisAuswahl
                    id={`basis-${offre.id}`}
                    wert={basisEntwurf}
                    moeglich={moeglicheBasis(campagne.offres, offre)}
                    onChange={setBasisEntwurf}
                    disabled={!modifiable}
                  />
                )}
                <h4 className="mb-1 text-[11px] font-bold text-text-primary">
                  {t(
                    basisEntwurf
                      ? "admin_offres.vorteile_zusaetzlich"
                      : "admin_offres.avantages_label",
                  )}
                </h4>
                <VorteileEditor
                  werte={vorteileEntwurf}
                  onChange={setVorteileEntwurf}
                  disabled={!modifiable}
                />
                {modifierMutation.isError && (
                  <p className="mt-1 text-xs text-status-dangerText">
                    {extractApiErrorMessage(modifierMutation.error, t("admin_offres.erreur"))}
                  </p>
                )}
                {modifiable && (
                  <div className="mt-2 flex gap-2">
                    <button
                      type="button"
                      onClick={() => vorteileSpeichern(offre.id)}
                      disabled={modifierMutation.isPending}
                      className="rounded-cid bg-ca px-3 py-1 text-xs font-medium text-white hover:bg-cad disabled:opacity-40"
                    >
                      {t("admin_offres.vorteile_speichern")}
                    </button>
                    <button
                      type="button"
                      onClick={() => setVorteileOffen(null)}
                      className="rounded-cid border border-text-tertiary/30 px-3 py-1 text-xs text-text-secondary hover:bg-bg-tertiary"
                    >
                      {t("offres.annuler_selection")}
                    </button>
                  </div>
                )}
              </div>
            )}
            {offreDepliee === offre.id && <RabaisManager offre={offre} modifiable={modifiable} />}
          </div>
        ))}
        {supprimerMutation.isError && (
          <p role="alert" className="text-xs text-status-dangerText">
            {extractApiErrorMessage(supprimerMutation.error, t("admin_offres.erreur"))}
          </p>
        )}
        {campagne.offres.length === 0 && (
          <p className="text-xs text-text-tertiary">{t("admin_offres.aucune")}</p>
        )}
      </div>

      <form
        onSubmit={handleAjouter}
        className="mt-3 grid gap-2 border-t border-text-tertiary/10 pt-3 md:grid-cols-2"
      >
        <div>
          <label
            htmlFor={`offre-nom-${campagne.id}`}
            className="mb-1 block text-[10px] text-text-tertiary"
          >
            {t("admin_offres.nom_label")}
          </label>
          <input
            id={`offre-nom-${campagne.id}`}
            required
            value={form.nom}
            onChange={(e) => setForm({ ...form, nom: e.target.value })}
            className="w-full rounded-cid border border-text-tertiary/30 px-2 py-1 text-xs"
          />
        </div>
        <div>
          <label
            htmlFor={`offre-prix-${campagne.id}`}
            className="mb-1 block text-[10px] text-text-tertiary"
          >
            {t("admin_offres.prix_label")}
          </label>
          <input
            id={`offre-prix-${campagne.id}`}
            type="number"
            min="0"
            step="0.01"
            required
            value={form.prix_plein}
            onChange={(e) => setForm({ ...form, prix_plein: e.target.value })}
            className="w-full rounded-cid border border-text-tertiary/30 px-2 py-1 text-xs"
          />
        </div>
        <div className="md:col-span-2">
          <label
            htmlFor={`offre-desc-${campagne.id}`}
            className="mb-1 block text-[10px] text-text-tertiary"
          >
            {t("admin_offres.description_label")}
          </label>
          <input
            id={`offre-desc-${campagne.id}`}
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
            className="w-full rounded-cid border border-text-tertiary/30 px-2 py-1 text-xs"
          />
        </div>
        <div className="md:col-span-2">
          <BasisAuswahl
            id={`basis-neu-${campagne.id}`}
            wert={form.basiert_auf ?? null}
            moeglich={moeglicheBasis(campagne.offres)}
            onChange={(basiert_auf) => setForm({ ...form, basiert_auf })}
            disabled={!modifiable}
          />
          <div className="mb-1 block text-[10px] text-text-tertiary">
            {t(
              form.basiert_auf
                ? "admin_offres.vorteile_zusaetzlich"
                : "admin_offres.avantages_label",
            )}
          </div>
          <VorteileEditor
            werte={form.avantages}
            onChange={(avantages) => setForm({ ...form, avantages })}
            disabled={!modifiable}
          />
        </div>
        <div>
          <label
            htmlFor={`offre-age-min-${campagne.id}`}
            className="mb-1 block text-[10px] text-text-tertiary"
          >
            {t("admin_offres.age_min_label")}
          </label>
          <input
            id={`offre-age-min-${campagne.id}`}
            type="number"
            min="0"
            value={form.condition_age_min ?? ""}
            onChange={(e) =>
              setForm({
                ...form,
                condition_age_min: e.target.value === "" ? null : Number(e.target.value),
              })
            }
            className="w-full rounded-cid border border-text-tertiary/30 px-2 py-1 text-xs"
          />
        </div>
        <div>
          <label
            htmlFor={`offre-age-max-${campagne.id}`}
            className="mb-1 block text-[10px] text-text-tertiary"
          >
            {t("admin_offres.age_max_label")}
          </label>
          <input
            id={`offre-age-max-${campagne.id}`}
            type="number"
            min="0"
            value={form.condition_age_max ?? ""}
            onChange={(e) =>
              setForm({
                ...form,
                condition_age_max: e.target.value === "" ? null : Number(e.target.value),
              })
            }
            className="w-full rounded-cid border border-text-tertiary/30 px-2 py-1 text-xs"
          />
        </div>

        {creerMutation.isError && (
          <p className="text-xs text-status-dangerText md:col-span-2">
            {extractApiErrorMessage(creerMutation.error, t("admin_offres.erreur"))}
          </p>
        )}

        <div className="md:col-span-2">
          <button
            type="submit"
            disabled={creerMutation.isPending || !modifiable}
            title={!modifiable ? (t("common:acces.lecture_seule_tooltip") ?? "") : ""}
            className="rounded-cid bg-ca px-3 py-1.5 text-xs font-medium text-white hover:bg-cad disabled:opacity-40"
          >
            {t("admin_offres.ajouter")}
          </button>
        </div>
      </form>
    </div>
  );
}
