/** Eine Zahlungskorrektur : was geändert werden soll, warum, mit welchen Folgen, und die Knöpfe. */
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useEntscheideKorrektur } from "../../hooks/useZahlungskorrekturen";
import type { Zahlungskorrektur } from "../../types/zahlungskorrektur";
import { extractApiErrorMessage } from "../../utils/apiError";
import { lokaleSprache } from "../../utils/datum";
import { euro } from "../../utils/zahlungsteile";
import FolgenListe from "./FolgenListe";

const FARBE: Record<Zahlungskorrektur["status"], string> = {
  offen: "bg-status-warningBg text-status-warningText",
  genehmigt: "bg-status-successBg text-status-successText",
  abgelehnt: "bg-status-dangerBg text-status-dangerText",
  zurueckgezogen: "bg-bg-tertiary text-text-secondary",
};

const tag = (iso: string) => new Date(iso).toLocaleDateString(lokaleSprache());

export default function KorrekturKarte({ korrektur: k }: { korrektur: Zahlungskorrektur }) {
  const { t } = useTranslation(["cotisations", "boutique"]);
  const [ablehnen, setAblehnen] = useState(false);
  const [grund, setGrund] = useState("");
  const entscheiden = useEntscheideKorrektur();
  const mode = (m: string) =>
    m &&
    t(k.quelle === "cotisation" ? `en_attente_paiement.mode.${m}` : `boutique:paiement.mode.${m}`);

  const angaben: [string, string][] = [
    ["erhalten", k.aktion === "zuruecksetzen" ? euro(k.erhalten ?? "0") : ""],
    ["neu_betrag", k.neu_betrag ? `${euro(k.vorher.betrag)} → ${euro(k.neu_betrag)}` : ""],
    [
      "neu_datum",
      k.neu_datum ? `${k.vorher.datum ? tag(k.vorher.datum) : "–"} → ${tag(k.neu_datum)}` : "",
    ],
    ["neu_mode", k.neu_mode ? `${mode(k.vorher.mode_paiement) || "–"} → ${mode(k.neu_mode)}` : ""],
    ["teil", k.teilzahlung_betrag ? euro(k.teilzahlung_betrag) : ""],
  ];

  return (
    <article className="rounded-cid-lg bg-bg-primary p-4 text-left shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="text-sm font-bold text-text-primary">{k.membre_name}</h3>
          <p className="text-sm text-text-secondary">
            {k.bezeichnung} · {euro(k.vorher.betrag)}
          </p>
        </div>
        <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${FARBE[k.status]}`}>
          {t(k.sofort ? "korrektur.status.sofort" : `korrektur.status.${k.status}`)}
        </span>
      </div>

      <p className="mt-3 text-sm font-semibold text-text-primary">
        {t(`korrektur.aktion.${k.aktion}`)}
      </p>
      <dl className="mt-1 text-sm text-text-secondary">
        {angaben
          .filter(([, wert]) => wert)
          .map(([name, wert]) => (
            <div key={name} className="flex flex-wrap gap-x-2">
              <dt>{t(`korrektur.${name}`)}:</dt>
              <dd className="font-medium text-text-primary">{wert}</dd>
            </div>
          ))}
      </dl>
      {k.begruendung && (
        <p className="mt-2 whitespace-pre-line rounded-cid bg-bg-tertiary/50 p-2 text-sm text-text-primary">
          {k.begruendung}
        </p>
      )}
      <FolgenListe folgen={k.folgen} erledigt={k.status === "genehmigt"} />

      <p className="mt-3 text-xs text-text-tertiary">
        {t("korrektur.beantragt_von", { name: k.beantragt_von_name, datum: tag(k.created_at) })}
        {k.entschieden_am && (
          <>
            <br />
            {t("korrektur.entschieden_von", {
              name: k.entschieden_von_name,
              datum: tag(k.entschieden_am),
            })}
            {k.entscheidung_grund && `: ${k.entscheidung_grund}`}
          </>
        )}
      </p>

      {k.status === "offen" && k.eigene && (
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <p className="text-sm text-text-secondary">{t("korrektur.andere_person")}</p>
          <button
            type="button"
            disabled={entscheiden.isPending}
            onClick={() => entscheiden.mutate({ id: k.id, wahl: "zurueckziehen" })}
            className="rounded-cid border border-text-tertiary/30 px-3 py-1.5 text-sm text-text-secondary hover:bg-bg-tertiary disabled:opacity-50"
          >
            {t("korrektur.zurueckziehen")}
          </button>
        </div>
      )}
      {k.darf_entscheiden && !ablehnen && (
        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            disabled={entscheiden.isPending}
            onClick={() => entscheiden.mutate({ id: k.id, wahl: "genehmigen" })}
            className="rounded-cid bg-ca px-3 py-1.5 text-sm font-medium text-white hover:bg-cad disabled:opacity-50"
          >
            {t("korrektur.genehmigen")}
          </button>
          <button
            type="button"
            onClick={() => setAblehnen(true)}
            className="rounded-cid border border-text-tertiary/30 px-3 py-1.5 text-sm text-text-secondary hover:bg-bg-tertiary"
          >
            {t("korrektur.ablehnen")}
          </button>
        </div>
      )}
      {k.darf_entscheiden && ablehnen && (
        <div className="mt-3">
          <label
            htmlFor={`grund-${k.id}`}
            className="block text-xs font-semibold text-text-secondary"
          >
            {t("korrektur.grund")}
          </label>
          <textarea
            id={`grund-${k.id}`}
            rows={2}
            maxLength={500}
            value={grund}
            onChange={(e) => setGrund(e.target.value)}
            className="mt-1 w-full rounded-cid border border-text-tertiary/30 bg-bg-primary px-2 py-1.5 text-sm"
          />
          <div className="mt-2 flex flex-wrap gap-2">
            <button
              type="button"
              disabled={!grund.trim() || entscheiden.isPending}
              onClick={() =>
                entscheiden.mutate({ id: k.id, wahl: "ablehnen", grund: grund.trim() })
              }
              className="rounded-cid bg-ca px-3 py-1.5 text-sm font-medium text-white hover:bg-cad disabled:opacity-50"
            >
              {t("korrektur.ablehnen_senden")}
            </button>
            <button
              type="button"
              onClick={() => setAblehnen(false)}
              className="px-3 py-1.5 text-sm text-text-secondary"
            >
              {t("zahlungshinweis.abbrechen")}
            </button>
          </div>
        </div>
      )}
      {entscheiden.isError && (
        <p role="alert" className="mt-2 text-sm text-status-dangerText">
          {extractApiErrorMessage(entscheiden.error, t("korrektur.fehler"))}
        </p>
      )}
    </article>
  );
}
