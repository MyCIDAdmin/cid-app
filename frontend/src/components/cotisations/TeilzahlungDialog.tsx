/** Teilzahlung erfassen und die bisherigen Teile einer offenen Zahlung ansehen (30.12.2026). */
import { useState } from "react";
import { useTranslation } from "react-i18next";

import {
  useAllesNeu,
  useErfasseTeilzahlung,
  useTeilzahlungen,
} from "../../hooks/useZahlungskorrekturen";
import type { Teilzahlung, ZahlungsZiel } from "../../types/zahlungskorrektur";
import { extractApiErrorMessage } from "../../utils/apiError";
import { heuteIso, lokaleSprache } from "../../utils/datum";
import { betragLesen, euro } from "../../utils/zahlungsteile";
import ZahlungsFenster, { BESCHRIFTUNG, FELD } from "./ZahlungsFenster";

interface Props {
  ziel: ZahlungsZiel;
  bezeichnung: string;
  betrag: string;
  rest: number;
  modes: { wert: string; label: string }[];
  modeStart: string;
  /** Ein Teil soll zurückgenommen werden (öffnet die Korrektur). */
  onZuruecknehmen?: (teil: Teilzahlung) => void;
  onClose: () => void;
}

export default function TeilzahlungDialog({
  ziel,
  bezeichnung,
  betrag,
  rest,
  modes,
  modeStart,
  onZuruecknehmen,
  onClose,
}: Props) {
  const { t } = useTranslation("cotisations");
  const [eingabe, setEingabe] = useState("");
  const [datum, setDatum] = useState(heuteIso());
  const [mode, setMode] = useState(modeStart);
  const [notiz, setNotiz] = useState("");
  /** Offener Rest nach dem Speichern. */
  const [ergebnis, setErgebnis] = useState<number | null>(null);
  const teile = useTeilzahlungen(ziel);
  const erfassen = useErfasseTeilzahlung();
  const allesNeu = useAllesNeu();

  function schliessen() {
    onClose();
    if (ergebnis !== null) void allesNeu();
  }

  const wert = betragLesen(eingabe);
  const zuViel = wert !== null && Number(wert) > rest;
  const gueltig = wert !== null && Number(wert) > 0 && !zuViel && !!datum;
  const modeName = (m: string) => modes.find((x) => x.wert === m)?.label ?? m;

  function speichern() {
    if (wert === null) return;
    const danach = rest - Number(wert);
    erfassen.mutate(
      { ...ziel, betrag: wert, datum, mode_paiement: mode, notiz: notiz.trim() },
      { onSuccess: () => setErgebnis(danach) },
    );
  }

  return (
    <ZahlungsFenster titel={t("teilzahlung.titel")} bezeichnung={bezeichnung} onClose={schliessen}>
      {ergebnis !== null ? (
        <p role="status" className="mt-3 text-sm text-text-primary">
          {ergebnis > 0.004
            ? t("teilzahlung.gespeichert", { rest: euro(ergebnis) })
            : t("teilzahlung.vollstaendig")}
        </p>
      ) : (
        <>
          <p className="mt-2 text-sm text-text-secondary">
            {t("teilzahlung.stand", { rest: euro(rest), betrag: euro(betrag) })}
          </p>
          {(teile.data?.length ?? 0) > 0 && (
            <ul className="mt-2 divide-y divide-text-tertiary/10 rounded-cid bg-bg-tertiary/40 px-3 text-sm">
              {teile.data?.map((teil) => (
                <li key={teil.id} className="flex items-center justify-between gap-2 py-1.5">
                  <span className={teil.storniert_am ? "text-text-tertiary line-through" : ""}>
                    <strong>{euro(teil.betrag)}</strong> ·{" "}
                    {new Date(teil.datum).toLocaleDateString(lokaleSprache())} ·{" "}
                    {modeName(teil.mode_paiement)}
                    {teil.notiz && ` · ${teil.notiz}`}
                  </span>
                  {!teil.storniert_am && onZuruecknehmen && (
                    <button
                      type="button"
                      onClick={() => onZuruecknehmen(teil)}
                      className="shrink-0 text-xs font-medium text-ca underline"
                    >
                      {t("teilzahlung.zuruecknehmen")}
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
          <div className="mt-3 grid grid-cols-2 gap-3">
            <div>
              <label htmlFor="teil-betrag" className={BESCHRIFTUNG}>
                {t("teilzahlung.betrag")}
              </label>
              <input
                id="teil-betrag"
                inputMode="decimal"
                value={eingabe}
                onChange={(e) => setEingabe(e.target.value)}
                className={FELD}
              />
            </div>
            <div>
              <label htmlFor="teil-datum" className={BESCHRIFTUNG}>
                {t("teilzahlung.datum")}
              </label>
              <input
                id="teil-datum"
                type="date"
                max={heuteIso()}
                value={datum}
                onChange={(e) => setDatum(e.target.value)}
                className={FELD}
              />
            </div>
          </div>
          {zuViel && (
            <p className="mt-1 text-xs text-status-dangerText">
              {t("teilzahlung.zu_viel", { rest: euro(rest) })}
            </p>
          )}
          <label htmlFor="teil-mode" className={`mt-3 ${BESCHRIFTUNG}`}>
            {t("teilzahlung.mode")}
          </label>
          <select
            id="teil-mode"
            value={mode}
            onChange={(e) => setMode(e.target.value)}
            className={FELD}
          >
            {modes.map((m) => (
              <option key={m.wert} value={m.wert}>
                {m.label}
              </option>
            ))}
          </select>
          <label htmlFor="teil-notiz" className={`mt-3 ${BESCHRIFTUNG}`}>
            {t("teilzahlung.notiz")}
          </label>
          <input
            id="teil-notiz"
            maxLength={200}
            value={notiz}
            onChange={(e) => setNotiz(e.target.value)}
            className={FELD}
          />
          <p className="mt-2 text-xs text-text-tertiary">{t("teilzahlung.hinweis")}</p>
          {erfassen.isError && (
            <p role="alert" className="mt-2 text-sm text-status-dangerText">
              {extractApiErrorMessage(erfassen.error, t("teilzahlung.fehler"))}
            </p>
          )}
        </>
      )}
      <div className="mt-4 flex justify-end gap-2">
        <button
          type="button"
          onClick={schliessen}
          className="rounded-cid border border-text-tertiary/30 px-3 py-2 text-sm text-text-secondary hover:bg-bg-tertiary"
        >
          {t(ergebnis !== null ? "zahlungshinweis.schliessen" : "zahlungshinweis.abbrechen")}
        </button>
        {ergebnis === null && (
          <button
            type="button"
            disabled={!gueltig || erfassen.isPending}
            onClick={speichern}
            className="rounded-cid bg-ca px-3 py-2 text-sm font-medium text-white hover:bg-cad disabled:opacity-50"
          >
            {t("teilzahlung.speichern")}
          </button>
        )}
      </div>
    </ZahlungsFenster>
  );
}
