/**
 * Gestion des campagnes d'adhésion — vue Bureau Admin+ (mockup
 * #pg-admin-adhesion, FDD §6.1, AHM-21).
 *
 * Périmètre initial acté avec l'utilisateur ("Member-Seite + einfache
 * Admin-Verwaltung") : créer une campagne, la publier, la clôturer — SANS
 * l'assistant de création en 4 étapes du mockup (#m-newcamp, paramètres/
 * offres/rabais/publication) ; la gestion des offres/rabais renvoyait alors
 * vers Django Admin (AHM-19).
 *
 * Étendu le 2026-09-16 (demande utilisateur, "tool" analogue à la zone
 * Adhésion de Django Admin) : chaque campagne peut désormais être dépliée
 * pour gérer ses offres, et chaque offre pour gérer ses rabais — voir
 * OffresManager/RabaisManager. Toujours pas l'assistant en 4 étapes du
 * mockup (panneaux dépliables persistants, modifiables à tout moment,
 * plutôt qu'un flux de création unique) : le CRUD backend (AHM-19) le
 * permettait déjà, seule l'UI manquait.
 *
 * Éditeur de description converti en éditeur riche type Word le 2026-09-25 (demande
 * utilisateur : "Beschreibungs-Editor zu word-like editor umwandeln") — même composant
 * RichTextEditor (TipTap) que le module Projets & Actions, voir sa docstring. Le champ
 * `description` stocke désormais du HTML ; l'email d'annonce de campagne
 * (apps.adhesions.tasks.envoyer_annonce_campagne), qui reste du texte brut, en supprime les
 * balises côté serveur avant envoi.
 */
import { Fragment, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import FamilienpaketeBuero from "../../components/adhesions/FamilienpaketeBuero";
import OffresManager from "../../components/adhesions/OffresManager";
import ConfirmDialog from "../../components/ui/ConfirmDialog";
import RichTextEditor from "../../components/ui/RichTextEditor";
import {
  useCampagnes,
  useCloturerCampagne,
  useCreerCampagne,
  useModifierAlterKind,
  useModifierFristCampagne,
  usePublierCampagne,
} from "../../hooks/useAdhesions";
import { usePageAccess } from "../../hooks/useRbac";
import type { CampagneAdhesion, CampagneCreatePayload, StatutCampagne } from "../../types/adhesion";
import { extractApiErrorMessage } from "../../utils/apiError";
import { lokaleSprache } from "../../utils/datum";

const STATUT_STYLES: Record<StatutCampagne, string> = {
  brouillon: "bg-bg-tertiary text-text-secondary",
  publiee: "bg-status-successBg text-status-successText",
  cloturee: "bg-bg-tertiary text-text-secondary",
};

function formulaireInitial(): CampagneCreatePayload {
  return {
    nom: "",
    annee: new Date().getFullYear(),
    date_debut: "",
    date_fin: "",
    date_limite_renouvellement: null,
    familie_max_alter_kind: 17,
    description: "",
  };
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(lokaleSprache());
}

export default function AdminCampagnesPage() {
  const { t } = useTranslation(["adhesions", "common"]);
  // Task #216 (2026-09-24) : "page_campagnes_adhesion" distingue désormais lecture/
  // lecture_ecriture — désactive créer/publier/clôturer ci-dessous, et se propage à
  // OffresManager/RabaisManager (CRUD offres/rabais fait partie de la même gestion).
  const { accessible, modifiable } = usePageAccess("page_campagnes_adhesion");

  const [form, setForm] = useState<CampagneCreatePayload>(formulaireInitial);
  const [campagneACloturer, setCampagneACloturer] = useState<CampagneAdhesion | null>(null);
  const [campagneDepliee, setCampagneDepliee] = useState<string | null>(null);

  const campagnes = useCampagnes();
  const creerMutation = useCreerCampagne();
  const publierMutation = usePublierCampagne();
  const fristMutation = useModifierFristCampagne();
  const alterMutation = useModifierAlterKind();
  const cloturerMutation = useCloturerCampagne();

  function handleCreer(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    creerMutation.mutate(form, { onSuccess: () => setForm(formulaireInitial()) });
  }

  function confirmerCloturer() {
    if (!campagneACloturer) return;
    cloturerMutation.mutate(campagneACloturer.id, {
      onSuccess: () => setCampagneACloturer(null),
    });
  }

  return (
    <div>
      <h1 className="mb-4 text-xl font-bold text-text-primary">{t("admin.titre")}</h1>

      {accessible && !modifiable && (
        <div className="mb-4 rounded-cid border border-status-warningText/30 bg-status-warningBg px-3 py-2 text-sm text-status-warningText">
          {t("common:acces.lecture_seule_banniere")}
        </div>
      )}

      <div className="mb-5 rounded-cid-lg bg-bg-primary p-4 shadow-sm">
        <h2 className="mb-3 text-xs font-bold text-text-primary">{t("admin.nouvelle_campagne")}</h2>
        <form onSubmit={handleCreer} className="grid gap-3 md:grid-cols-2">
          <div>
            <label
              htmlFor="camp-nom"
              className="mb-1 block text-xs font-medium text-text-secondary"
            >
              {t("admin.nom_label")}
            </label>
            <input
              id="camp-nom"
              type="text"
              required
              value={form.nom}
              onChange={(e) => setForm({ ...form, nom: e.target.value })}
              className="w-full rounded-cid border border-text-tertiary/30 px-2 py-1.5 text-sm"
            />
          </div>
          <div>
            <label
              htmlFor="camp-annee"
              className="mb-1 block text-xs font-medium text-text-secondary"
            >
              {t("admin.annee_label")}
            </label>
            <input
              id="camp-annee"
              type="number"
              required
              value={form.annee}
              onChange={(e) => setForm({ ...form, annee: Number(e.target.value) })}
              className="w-full rounded-cid border border-text-tertiary/30 px-2 py-1.5 text-sm"
            />
          </div>
          <div>
            <label
              htmlFor="camp-debut"
              className="mb-1 block text-xs font-medium text-text-secondary"
            >
              {t("admin.date_debut_label")}
            </label>
            <input
              id="camp-debut"
              type="date"
              required
              value={form.date_debut}
              onChange={(e) => setForm({ ...form, date_debut: e.target.value })}
              className="w-full rounded-cid border border-text-tertiary/30 px-2 py-1.5 text-sm"
            />
          </div>
          <div>
            <label
              htmlFor="camp-fin"
              className="mb-1 block text-xs font-medium text-text-secondary"
            >
              {t("admin.date_fin_label")}
            </label>
            <input
              id="camp-fin"
              type="date"
              required
              value={form.date_fin}
              onChange={(e) => setForm({ ...form, date_fin: e.target.value })}
              className="w-full rounded-cid border border-text-tertiary/30 px-2 py-1.5 text-sm"
            />
          </div>
          <div>
            <label
              htmlFor="camp-frist"
              className="mb-1 block text-xs font-medium text-text-secondary"
            >
              {t("admin.frist_label")}
            </label>
            <input
              id="camp-frist"
              type="date"
              value={form.date_limite_renouvellement ?? ""}
              onChange={(e) =>
                setForm({ ...form, date_limite_renouvellement: e.target.value || null })
              }
              className="w-full rounded-cid border border-text-tertiary/30 px-2 py-1.5 text-sm"
            />
            <p className="mt-1 text-[11px] text-text-tertiary">{t("admin.frist_aide")}</p>
          </div>
          <div>
            <label
              htmlFor="camp-alter-kind"
              className="mb-1 block text-xs font-medium text-text-secondary"
            >
              {t("admin.alter_kind_label")}
            </label>
            <input
              id="camp-alter-kind"
              type="number"
              min={0}
              max={30}
              value={form.familie_max_alter_kind ?? 17}
              onChange={(e) => setForm({ ...form, familie_max_alter_kind: Number(e.target.value) })}
              className="w-full rounded-cid border border-text-tertiary/30 px-2 py-1.5 text-sm"
            />
            <p className="mt-1 text-[11px] text-text-tertiary">{t("admin.alter_kind_aide")}</p>
          </div>
          <div className="md:col-span-2">
            <label className="mb-1 block text-xs font-medium text-text-secondary">
              {t("admin.description_label")}
            </label>
            <RichTextEditor
              value={form.description ?? ""}
              onChange={(html) => setForm({ ...form, description: html })}
              ariaLabel={t("admin.description_label") ?? ""}
            />
          </div>

          {creerMutation.isError && (
            <p className="text-xs text-status-dangerText md:col-span-2">
              {extractApiErrorMessage(creerMutation.error, t("admin.erreur_creation"))}
            </p>
          )}

          <div className="md:col-span-2">
            <button
              type="submit"
              disabled={creerMutation.isPending || !modifiable}
              title={!modifiable ? (t("common:acces.lecture_seule_tooltip") ?? "") : ""}
              className="rounded-cid bg-ca px-3 py-1.5 text-sm font-medium text-white hover:bg-cad disabled:opacity-40"
            >
              {t("admin.creer")}
            </button>
          </div>
        </form>
      </div>

      <div className="overflow-x-auto rounded-cid-lg bg-bg-primary shadow-sm">
        <h2 className="px-4 pt-4 text-xs font-bold text-text-primary">{t("admin.liste_titre")}</h2>
        <table className="cid-karten w-full text-sm">
          <thead>
            <tr className="border-b border-text-tertiary/20 text-left text-xs font-semibold uppercase text-text-tertiary">
              <th className="px-4 py-2">{t("admin.col_nom")}</th>
              <th className="px-4 py-2">{t("admin.col_annee")}</th>
              <th className="px-4 py-2">{t("admin.col_statut")}</th>
              <th className="px-4 py-2">{t("admin.col_periode")}</th>
              <th className="px-4 py-2">{t("admin.col_actions")}</th>
            </tr>
          </thead>
          <tbody>
            {campagnes.isLoading && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-text-tertiary">
                  {t("admin.chargement")}
                </td>
              </tr>
            )}
            {campagnes.isError && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-status-dangerText">
                  {t("admin.erreur_chargement")}
                </td>
              </tr>
            )}
            {campagnes.data && campagnes.data.results.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-text-tertiary">
                  {t("admin.aucune_campagne")}
                </td>
              </tr>
            )}
            {campagnes.data?.results.map((c) => (
              <Fragment key={c.id}>
                <tr className="border-b border-text-tertiary/10 last:border-0">
                  <td data-kopf className="px-4 py-2 font-medium text-text-primary">
                    {c.nom}
                  </td>
                  <td data-label={t("admin.col_annee")} className="px-4 py-2 text-text-secondary">
                    {c.annee}
                  </td>
                  <td data-label={t("admin.col_statut")} className="px-4 py-2">
                    <span
                      className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-medium ${STATUT_STYLES[c.statut]}`}
                    >
                      {t(`statut_campagne.${c.statut}`)}
                    </span>
                  </td>
                  <td data-label={t("admin.col_periode")} className="px-4 py-2 text-text-secondary">
                    {formatDate(c.date_debut)} – {formatDate(c.date_fin)}
                    <label className="mt-1 flex items-center gap-1 text-[11px]">
                      {t("admin.frist_court")}
                      <input
                        type="date"
                        aria-label={t("admin.frist_label")}
                        defaultValue={c.date_limite_renouvellement ?? ""}
                        disabled={!modifiable || Boolean(c.bascule_non_renouveles_le)}
                        onBlur={(e) => {
                          const valeur = e.target.value || null;
                          if (valeur !== c.date_limite_renouvellement) {
                            fristMutation.mutate({ id: c.id, date: valeur });
                          }
                        }}
                        className="rounded-cid border border-text-tertiary/30 px-1 py-0.5"
                      />
                    </label>
                    <label className="mt-1 flex items-center gap-1 text-[11px]">
                      {t("admin.alter_kind_court")}
                      <input
                        type="number"
                        min={0}
                        max={30}
                        aria-label={t("admin.alter_kind_label")}
                        defaultValue={c.familie_max_alter_kind}
                        disabled={!modifiable}
                        onBlur={(e) => {
                          const wert = Number(e.target.value);
                          if (e.target.value !== "" && wert !== c.familie_max_alter_kind) {
                            alterMutation.mutate({ id: c.id, alter: wert });
                          }
                        }}
                        className="w-14 rounded-cid border border-text-tertiary/30 px-1 py-0.5"
                      />
                    </label>
                    {c.bascule_non_renouveles_le && (
                      <span className="text-[11px] text-text-tertiary">
                        {t("admin.frist_traitee", {
                          date: formatDate(c.bascule_non_renouveles_le),
                        })}
                      </span>
                    )}
                  </td>
                  <td data-aktionen className="px-4 py-2">
                    <div className="flex flex-wrap gap-1">
                      {c.statut === "brouillon" && (
                        <button
                          type="button"
                          onClick={() => publierMutation.mutate(c.id)}
                          disabled={publierMutation.isPending || !modifiable}
                          title={!modifiable ? (t("common:acces.lecture_seule_tooltip") ?? "") : ""}
                          className="rounded-cid bg-ca px-2 py-1 text-xs font-medium text-white hover:bg-cad disabled:opacity-40"
                        >
                          {t("admin.publier")}
                        </button>
                      )}
                      {c.statut === "publiee" && (
                        <button
                          type="button"
                          onClick={() => setCampagneACloturer(c)}
                          disabled={!modifiable}
                          title={!modifiable ? (t("common:acces.lecture_seule_tooltip") ?? "") : ""}
                          className="rounded-cid px-2 py-1 text-xs text-status-dangerText hover:bg-status-dangerBg disabled:opacity-40"
                        >
                          {t("admin.cloturer")}
                        </button>
                      )}
                      {/* Retour utilisateur (2026-09-24, task #216) : ce bouton n'est volontairement
                          jamais désactivé par `modifiable` — c'est un simple dépli/repli d'affichage,
                          pas une action d'écriture (les contrôles dans OffresManager le sont, eux,
                          correctement désactivés). Il restait cependant intitulé "Gérer" même en
                          lecture seule, ce qui laissait croire à tort à une capacité d'édition. */}
                      <button
                        type="button"
                        onClick={() => setCampagneDepliee((cur) => (cur === c.id ? null : c.id))}
                        className="rounded-cid border border-text-tertiary/30 px-2 py-1 text-xs text-text-secondary hover:bg-bg-tertiary"
                      >
                        {campagneDepliee === c.id
                          ? t("admin.masquer_offres")
                          : modifiable
                            ? t("admin.gerer_offres")
                            : t("admin.voir_offres")}
                      </button>
                    </div>
                  </td>
                </tr>
                {campagneDepliee === c.id && (
                  <tr className="border-b border-text-tertiary/10 last:border-0">
                    <td colSpan={5} className="bg-bg-tertiary/20 px-4 py-3">
                      <OffresManager campagne={c} modifiable={modifiable} />
                    </td>
                  </tr>
                )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>

      {(() => {
        const mitFamilie = (campagnes.data?.results ?? []).filter((c) =>
          c.offres.some((o) => o.ist_familienpaket || o.fuer_weitere_personen),
        );
        return mitFamilie.length > 0 ? (
          <FamilienpaketeBuero campagnen={mitFamilie} modifiable={modifiable} />
        ) : null;
      })()}

      {(publierMutation.isError || cloturerMutation.isError) && (
        <p className="mt-2 text-xs text-status-dangerText">
          {extractApiErrorMessage(
            publierMutation.error ?? cloturerMutation.error,
            t("admin.erreur_action"),
          )}
        </p>
      )}

      <ConfirmDialog
        open={campagneACloturer !== null}
        title={t("admin.confirmer_cloturer_titre")}
        message={t("admin.confirmer_cloturer_message", { nom: campagneACloturer?.nom })}
        danger
        onConfirm={confirmerCloturer}
        onCancel={() => setCampagneACloturer(null)}
      />
    </div>
  );
}
