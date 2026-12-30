/**
 * Korrektur einer bestätigten Zahlung beantragen (Ghazi, 30.12.2026). Geändert wird erst etwas,
 * wenn eine andere Person genehmigt ; das Fenster zeigt vorher, was zurückgenommen wird.
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";

import {
  useAllesNeu,
  useBeantrageKorrektur,
  useKorrekturVorschau,
} from "../../hooks/useZahlungskorrekturen";
import type { KorrekturAktion, ZahlungsZiel } from "../../types/zahlungskorrektur";
import { extractApiErrorMessage } from "../../utils/apiError";
import { heuteIso } from "../../utils/datum";
import { betragLesen, euro } from "../../utils/zahlungsteile";
import FolgenListe from "./FolgenListe";
import ZahlungsFenster, { BESCHRIFTUNG, FELD } from "./ZahlungsFenster";

interface Props {
  ziel: ZahlungsZiel;
  bezeichnung: string;
  betrag: string;
  modes: { wert: string; label: string }[];
  /** Betrag frei änderbar (nicht bei Mitgliedschaft, Veranstaltung und Shop). */
  betragAenderbar?: boolean;
  /** Nur diese eine Teilzahlung zurücknehmen. */
  teil?: { id: string; betrag: string };
  /** Eigene Bestätigung der letzten 24 Stunden : Zurücksetzen gilt sofort. */
  sofort?: boolean;
  onClose: () => void;
}

export default function KorrekturDialog({
  ziel,
  bezeichnung,
  betrag,
  modes,
  betragAenderbar = false,
  teil,
  sofort = false,
  onClose,
}: Props) {
  const { t } = useTranslation("cotisations");
  const aktionen: KorrekturAktion[] = teil
    ? ["teilzahlung"]
    : ziel.quelle === "cotisation"
      ? ["zuruecksetzen", "angaben", "erstattet", "storniert"]
      : ["zuruecksetzen", "angaben"];
  const [aktion, setAktion] = useState<KorrekturAktion>(aktionen[0]);
  const [erhalten, setErhalten] = useState("");
  const [neuBetrag, setNeuBetrag] = useState("");
  const [neuDatum, setNeuDatum] = useState("");
  const [neuMode, setNeuMode] = useState("");
  const [begruendung, setBegruendung] = useState("");
  const beantragen = useBeantrageKorrektur();
  const allesNeu = useAllesNeu();

  function schliessen() {
    onClose();
    if (beantragen.isSuccess) void allesNeu();
  }

  const giltSofort = sofort && aktion === "zuruecksetzen";
  const mitFolgen = aktion !== "angaben" && aktion !== "teilzahlung";
  const vorschau = useKorrekturVorschau(
    { ...ziel, aktion, begruendung: "" },
    mitFolgen && !beantragen.isSuccess,
  );

  const erhaltenWert = erhalten.trim() ? betragLesen(erhalten) : "0";
  const neuBetragWert = neuBetrag.trim() ? betragLesen(neuBetrag) : "";
  const gueltig =
    begruendung.trim().length >= 5 &&
    (aktion !== "zuruecksetzen" ||
      (erhaltenWert !== null && Number(erhaltenWert) < Number(betrag))) &&
    (aktion !== "angaben" || (neuBetragWert !== null && !!(neuBetragWert || neuDatum || neuMode)));

  function senden() {
    beantragen.mutate({
      ...ziel,
      aktion,
      begruendung: begruendung.trim(),
      ...(aktion === "zuruecksetzen" && { erhalten: erhaltenWert }),
      ...(aktion === "angaben" && {
        neu_betrag: neuBetragWert || null,
        neu_datum: neuDatum || null,
        neu_mode: neuMode,
      }),
      ...(teil && { teilzahlung: teil.id }),
    });
  }

  return (
    <ZahlungsFenster titel={t("korrektur.titel")} bezeichnung={bezeichnung} onClose={schliessen}>
      {beantragen.isSuccess ? (
        <p role="status" className="mt-3 text-sm text-text-primary">
          {t(
            beantragen.data.status === "genehmigt"
              ? "korrektur.sofort_fertig"
              : "korrektur.beantragt",
          )}
        </p>
      ) : (
        <>
          <p className="mt-2 text-sm text-text-secondary">
            {t(giltSofort ? "korrektur.erklaerung_sofort" : "korrektur.erklaerung")}
          </p>
          {teil ? (
            <p className="mt-3 text-sm font-semibold text-text-primary">
              {t("korrektur.aktion.teilzahlung")}: {euro(teil.betrag)}
            </p>
          ) : (
            <fieldset className="mt-3 space-y-2">
              <legend className={BESCHRIFTUNG}>{t("korrektur.was")}</legend>
              {aktionen.map((a) => (
                <label key={a} className="flex items-start gap-2 text-sm text-text-primary">
                  <input
                    type="radio"
                    name="korrektur-aktion"
                    checked={aktion === a}
                    onChange={() => setAktion(a)}
                    className="mt-1"
                  />
                  {t(`korrektur.aktion.${a}`)}
                </label>
              ))}
            </fieldset>
          )}

          {aktion === "zuruecksetzen" && (
            <div className="mt-3">
              <label htmlFor="korrektur-erhalten" className={BESCHRIFTUNG}>
                {t("korrektur.erhalten_frage", { betrag: euro(betrag) })}
              </label>
              <input
                id="korrektur-erhalten"
                inputMode="decimal"
                placeholder="0,00"
                value={erhalten}
                onChange={(e) => setErhalten(e.target.value)}
                className={FELD}
              />
            </div>
          )}
          {aktion === "angaben" && (
            <div className="mt-3 space-y-3">
              {betragAenderbar ? (
                <div>
                  <label htmlFor="korrektur-betrag" className={BESCHRIFTUNG}>
                    {t("korrektur.neu_betrag")}
                  </label>
                  <input
                    id="korrektur-betrag"
                    inputMode="decimal"
                    placeholder={Number(betrag).toFixed(2).replace(".", ",")}
                    value={neuBetrag}
                    onChange={(e) => setNeuBetrag(e.target.value)}
                    className={FELD}
                  />
                </div>
              ) : (
                <p className="text-xs text-text-tertiary">{t("korrektur.betrag_fest")}</p>
              )}
              <div>
                <label htmlFor="korrektur-datum" className={BESCHRIFTUNG}>
                  {t("korrektur.neu_datum")}
                </label>
                <input
                  id="korrektur-datum"
                  type="date"
                  max={heuteIso()}
                  value={neuDatum}
                  onChange={(e) => setNeuDatum(e.target.value)}
                  className={FELD}
                />
              </div>
              <div>
                <label htmlFor="korrektur-mode" className={BESCHRIFTUNG}>
                  {t("korrektur.neu_mode")}
                </label>
                <select
                  id="korrektur-mode"
                  value={neuMode}
                  onChange={(e) => setNeuMode(e.target.value)}
                  className={FELD}
                >
                  <option value="">{t("korrektur.unveraendert")}</option>
                  {modes.map((m) => (
                    <option key={m.wert} value={m.wert}>
                      {m.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          )}

          {mitFolgen && vorschau.data && <FolgenListe folgen={vorschau.data} />}
          {mitFolgen && vorschau.isError && (
            <p className="mt-2 text-sm text-status-dangerText">
              {extractApiErrorMessage(vorschau.error, t("korrektur.fehler"))}
            </p>
          )}

          <label htmlFor="korrektur-begruendung" className={`mt-3 ${BESCHRIFTUNG}`}>
            {t("korrektur.begruendung")}
          </label>
          <textarea
            id="korrektur-begruendung"
            rows={3}
            maxLength={1000}
            value={begruendung}
            onChange={(e) => setBegruendung(e.target.value)}
            placeholder={t("korrektur.begruendung_beispiel") ?? ""}
            className={FELD}
          />
          {beantragen.isError && (
            <p role="alert" className="mt-2 text-sm text-status-dangerText">
              {extractApiErrorMessage(beantragen.error, t("korrektur.fehler"))}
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
          {t(beantragen.isSuccess ? "zahlungshinweis.schliessen" : "zahlungshinweis.abbrechen")}
        </button>
        {!beantragen.isSuccess && (
          <button
            type="button"
            disabled={!gueltig || beantragen.isPending}
            onClick={senden}
            className="rounded-cid bg-ca px-3 py-2 text-sm font-medium text-white hover:bg-cad disabled:opacity-50"
          >
            {t(giltSofort ? "korrektur.sofort_senden" : "korrektur.beantragen")}
          </button>
        )}
      </div>
    </ZahlungsFenster>
  );
}
