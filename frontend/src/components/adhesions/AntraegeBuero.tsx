/** Büro : Upgrades und weitere Personen, die vor der Zahlung eine Zustimmung brauchen. */
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useAntraegeBuero, useAntragEntscheiden } from "../../hooks/useAdhesions";
import type { AntragBuero } from "../../types/adhesion";
import { extractApiErrorMessage } from "../../utils/apiError";
import { lokaleSprache } from "../../utils/datum";
import { formatEuro } from "./familienpreis";

function Zeile({ antrag, modifiable }: { antrag: AntragBuero; modifiable: boolean }) {
  const { t } = useTranslation(["adhesions", "common"]);
  const entscheiden = useAntragEntscheiden();
  const [ablehnen, setAblehnen] = useState(false);
  const [grund, setGrund] = useState("");
  const gesperrt = !modifiable || entscheiden.isPending;
  const tooltip = !modifiable ? (t("common:acces.lecture_seule_tooltip") ?? "") : "";

  return (
    <li className="p-4 text-sm">
      <div className="flex flex-wrap items-start gap-x-4 gap-y-2">
        <div className="min-w-0 flex-1 basis-64">
          <p className="font-semibold text-text-primary">
            {antrag.mitglied}{" "}
            <span className="font-normal text-text-tertiary">({antrag.numero_membre})</span>
          </p>
          <p className="text-text-secondary">
            {antrag.art === "upgrade"
              ? t("erweitern.zeile_upgrade", { von: antrag.von_angebot, nach: antrag.angebot })
              : t("erweitern.zeile_person", {
                  name: `${antrag.vorname} ${antrag.nachname}`,
                  angebot: antrag.angebot,
                })}{" "}
            · {formatEuro(antrag.betrag)}
          </p>
          <p className="text-xs text-text-tertiary">
            {new Date(antrag.created_at).toLocaleDateString(lokaleSprache())}
          </p>
          {antrag.voraussetzung && (
            <p className="mt-1 max-w-prose text-xs text-text-secondary">{antrag.voraussetzung}</p>
          )}
        </div>
        <div className="flex gap-2">
          <button
            type="button"
            disabled={gesperrt}
            title={tooltip}
            onClick={() => entscheiden.mutate({ id: antrag.id, zustimmen: true })}
            className="rounded-cid bg-ca px-3 py-1.5 text-xs font-semibold text-white hover:bg-cad disabled:opacity-40"
          >
            {t("antraege_buero.genehmigen")}
          </button>
          <button
            type="button"
            disabled={gesperrt}
            title={tooltip}
            aria-expanded={ablehnen}
            onClick={() => setAblehnen(!ablehnen)}
            className="rounded-cid border border-text-tertiary/30 px-3 py-1.5 text-xs text-status-dangerText hover:bg-status-dangerBg disabled:opacity-40"
          >
            {t("antraege_buero.ablehnen")}
          </button>
        </div>
      </div>
      {ablehnen && (
        <div className="mt-3 flex max-w-lg flex-wrap items-end gap-2">
          <label className="min-w-0 flex-1 basis-56 text-xs text-text-secondary">
            {t("antraege_buero.grund")}
            <input
              value={grund}
              maxLength={500}
              onChange={(e) => setGrund(e.target.value)}
              className="mt-1 w-full rounded-cid border border-text-tertiary/30 px-2 py-1.5 text-sm"
            />
          </label>
          <button
            type="button"
            disabled={gesperrt || !grund.trim()}
            onClick={() =>
              entscheiden.mutate({ id: antrag.id, zustimmen: false, grund: grund.trim() })
            }
            className="rounded-cid bg-ca px-3 py-1.5 text-xs font-semibold text-white hover:bg-cad disabled:opacity-40"
          >
            {t("antraege_buero.ablehnung_senden")}
          </button>
        </div>
      )}
      {entscheiden.isError && (
        <p role="alert" className="mt-2 text-xs text-status-dangerText">
          {extractApiErrorMessage(entscheiden.error, t("erweitern.fehler"))}
        </p>
      )}
    </li>
  );
}

export default function AntraegeBuero({ modifiable }: { modifiable: boolean }) {
  const { t } = useTranslation("adhesions");
  const antraege = useAntraegeBuero();

  return (
    <section className="mb-6">
      <h2 className="text-sm font-bold text-text-primary">{t("antraege_buero.titel")}</h2>
      <p className="mb-2 max-w-prose text-sm text-text-secondary">{t("antraege_buero.text")}</p>
      <div className="rounded-cid-lg bg-bg-primary shadow-sm">
        {antraege.isError && (
          <p className="p-4 text-sm text-status-dangerText">{t("erweitern.fehler")}</p>
        )}
        {antraege.data?.length === 0 && (
          <p className="p-4 text-sm text-text-tertiary">{t("antraege_buero.leer")}</p>
        )}
        <ul className="divide-y divide-text-tertiary/10">
          {(antraege.data ?? []).map((a) => (
            <Zeile key={a.id} antrag={a} modifiable={modifiable} />
          ))}
        </ul>
      </div>
    </section>
  );
}
