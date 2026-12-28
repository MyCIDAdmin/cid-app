/**
 * Zahlungshinweis an ein oder mehrere Mitglieder senden (Wunsch Ghazi, 2026-12-28). Der Server
 * schreibt Betrag, Fälligkeit, Verwendungszweck und Bankdaten selbst ; hier kommt nur eine
 * persönliche Nachricht dazu. Je Zahlung höchstens ein Hinweis pro Stunde.
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { hintergrundKlick } from "../../hooks/useEscapeSchliessen";
import { useSendeZahlungshinweise, useZahlungshinweise } from "../../hooks/useZahlungshinweise";
import type { HinweisErgebnis, HinweisQuelle } from "../../types/zahlungshinweis";
import { extractApiErrorMessage } from "../../utils/apiError";
import { lokaleSprache } from "../../utils/datum";
import { EscapeSchliessen } from "../ui/EscapeSchliessen";

const ERGEBNISSE: HinweisErgebnis[] = ["gesendet", "gesperrt", "kein_kontakt", "nicht_offen"];

interface Props {
  quelle: HinweisQuelle;
  objekte: string[];
  /** Name und Zahlung, wenn nur eine gewählt ist. */
  bezeichnung?: string;
  onClose: () => void;
}

export default function ZahlungshinweisDialog({ quelle, objekte, bezeichnung, onClose }: Props) {
  const { t } = useTranslation("cotisations");
  const [nachricht, setNachricht] = useState("");
  const senden = useSendeZahlungshinweise();
  const einzeln = objekte.length === 1;
  const verlauf = useZahlungshinweise(quelle, objekte, einzeln);

  const zaehler = senden.data
    ? ERGEBNISSE.map(
        (e) => [e, Object.values(senden.data).filter((w) => w === e).length] as const,
      ).filter(([, n]) => n > 0)
    : [];

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="zahlungshinweis-titel"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      {...hintergrundKlick(onClose)}
    >
      <EscapeSchliessen onClose={onClose} />
      <div className="max-h-[90vh] w-full max-w-md overflow-y-auto rounded-cid-lg bg-bg-primary p-5 text-left shadow-xl">
        <h2 id="zahlungshinweis-titel" className="text-base font-semibold text-text-primary">
          {t("zahlungshinweis.titel")}
        </h2>
        <p className="mt-1 text-sm font-medium text-text-primary">
          {einzeln ? bezeichnung : t("zahlungshinweis.mehrere", { count: objekte.length })}
        </p>

        {senden.data ? (
          <ul role="status" className="mt-3 space-y-1 text-sm text-text-primary">
            {zaehler.map(([ergebnis, count]) => (
              <li key={ergebnis}>{t(`zahlungshinweis.ergebnis.${ergebnis}`, { count })}</li>
            ))}
          </ul>
        ) : (
          <>
            <p className="mt-2 text-sm text-text-secondary">{t("zahlungshinweis.erklaerung")}</p>
            <label
              htmlFor="zahlungshinweis-nachricht"
              className="mt-3 block text-xs font-semibold text-text-secondary"
            >
              {t("zahlungshinweis.nachricht")}
            </label>
            <textarea
              id="zahlungshinweis-nachricht"
              rows={4}
              maxLength={1000}
              value={nachricht}
              onChange={(e) => setNachricht(e.target.value)}
              placeholder={t("zahlungshinweis.nachricht_beispiel") ?? ""}
              className="mt-1 w-full rounded-cid border border-text-tertiary/30 bg-bg-primary px-2 py-1.5 text-sm"
            />
            {einzeln && (verlauf.data?.length ?? 0) > 0 && (
              <div className="mt-3 text-xs text-text-secondary">
                <div className="font-semibold">{t("zahlungshinweis.verlauf")}</div>
                <ul className="mt-1 space-y-0.5">
                  {verlauf.data?.slice(0, 5).map((h) => (
                    <li key={h.id}>
                      {new Date(h.gesendet_am).toLocaleString(lokaleSprache(), {
                        dateStyle: "short",
                        timeStyle: "short",
                      })}{" "}
                      ·{" "}
                      {h.automatisch
                        ? t("zahlungshinweis.automatisch")
                        : h.gesendet_von_name || t("zahlungshinweis.von_hand")}{" "}
                      · {t(`zahlungshinweis.mail.${h.mail_status}`)}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {senden.isError && (
              <p className="mt-2 text-sm text-status-dangerText">
                {extractApiErrorMessage(senden.error, t("zahlungshinweis.fehler"))}
              </p>
            )}
          </>
        )}

        <div className="mt-4 flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-cid border border-text-tertiary/30 px-3 py-2 text-sm text-text-secondary hover:bg-bg-tertiary"
          >
            {t(senden.data ? "zahlungshinweis.schliessen" : "zahlungshinweis.abbrechen")}
          </button>
          {!senden.data && (
            <button
              type="button"
              disabled={senden.isPending}
              onClick={() => senden.mutate({ quelle, objekte, nachricht: nachricht.trim() })}
              className="rounded-cid bg-ca px-3 py-2 text-sm font-medium text-white hover:bg-cad disabled:opacity-50"
            >
              {senden.isPending ? t("zahlungshinweis.sendet") : t("zahlungshinweis.senden")}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
