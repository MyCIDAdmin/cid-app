/**
 * Knöpfe je Zahlung im Modul „Zahlungen“ : „Teilzahlung erfassen“ (offen), „Zahlung korrigieren“
 * (bestätigt) oder „Korrektur wartet“ (Antrag ansehen und zurückziehen).
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useKorrekturen } from "../../hooks/useZahlungskorrekturen";
import type { Teilzahlung, ZahlungsZiel } from "../../types/zahlungskorrektur";
import { euro, offenerRest } from "../../utils/zahlungsteile";
import KorrekturDialog from "./KorrekturDialog";
import KorrekturKarte from "./KorrekturKarte";
import TeilzahlungDialog from "./TeilzahlungDialog";
import ZahlungsFenster from "./ZahlungsFenster";

const KNOPF =
  "whitespace-nowrap rounded-cid border border-ca px-2 py-1 text-xs font-medium text-ca hover:bg-cal";

interface Props extends ZahlungsZiel {
  bezeichnung: string;
  betrag: string;
  teilBezahlt?: string;
  korrekturOffen?: boolean;
  /** Selbst vor weniger als 24 Stunden bestätigt. */
  sofort?: boolean;
  zustand: "offen" | "bezahlt";
  modes: { wert: string; label: string }[];
  modeStart: string;
  betragAenderbar?: boolean;
}

/** „60,00 € von 120,00 € bezahlt“ unter dem Betrag einer offenen Zahlung. */
export function TeilStand({ betrag, teilBezahlt }: { betrag: string; teilBezahlt?: string }) {
  const { t } = useTranslation("cotisations");
  if (!Number(teilBezahlt ?? 0)) return null;
  return (
    <div className="text-xs font-normal text-status-warningText">
      {t("teilzahlung.fortschritt", {
        bezahlt: euro(teilBezahlt ?? 0),
        rest: euro(offenerRest(betrag, teilBezahlt)),
      })}
    </div>
  );
}

function StandFenster({
  ziel,
  bezeichnung,
  onClose,
}: {
  ziel: ZahlungsZiel;
  bezeichnung: string;
  onClose: () => void;
}) {
  const { t } = useTranslation("cotisations");
  const liste = useKorrekturen(ziel);
  return (
    <ZahlungsFenster titel={t("korrektur.wartet")} bezeichnung={bezeichnung} onClose={onClose}>
      <div className="mt-3 space-y-3">
        {liste.data?.map((k) => (
          <KorrekturKarte key={k.id} korrektur={k} />
        ))}
        {liste.isError && (
          <p className="text-sm text-status-dangerText">{t("korrektur.fehler_laden")}</p>
        )}
      </div>
      <div className="mt-4 text-right">
        <button
          type="button"
          onClick={onClose}
          className="rounded-cid border border-text-tertiary/30 px-3 py-2 text-sm text-text-secondary hover:bg-bg-tertiary"
        >
          {t("zahlungshinweis.schliessen")}
        </button>
      </div>
    </ZahlungsFenster>
  );
}

export default function ZahlungsTeile({
  quelle,
  objekt,
  bezeichnung,
  betrag,
  teilBezahlt,
  korrekturOffen,
  sofort,
  zustand,
  modes,
  modeStart,
  betragAenderbar,
}: Props) {
  const { t } = useTranslation("cotisations");
  const [fenster, setFenster] = useState<"teil" | "korrektur" | "stand" | null>(null);
  const [teil, setTeil] = useState<Teilzahlung | null>(null);
  const ziel = { quelle, objekt };
  const zu = () => {
    setFenster(null);
    setTeil(null);
  };

  return (
    <>
      {korrekturOffen && (
        <button
          type="button"
          onClick={() => setFenster("stand")}
          className="whitespace-nowrap rounded-full bg-status-warningBg px-2 py-1 text-xs font-medium text-status-warningText underline"
        >
          {t("korrektur.wartet")}
        </button>
      )}
      {zustand === "offen" && (
        <button type="button" onClick={() => setFenster("teil")} className={KNOPF}>
          {t("teilzahlung.knopf")}
        </button>
      )}
      {zustand === "bezahlt" && !korrekturOffen && (
        <button type="button" onClick={() => setFenster("korrektur")} className={KNOPF}>
          {t(sofort ? "korrektur.knopf_sofort" : "korrektur.knopf")}
        </button>
      )}
      {fenster === "teil" && (
        <TeilzahlungDialog
          ziel={ziel}
          bezeichnung={bezeichnung}
          betrag={betrag}
          rest={offenerRest(betrag, teilBezahlt)}
          modes={modes}
          modeStart={modeStart}
          onZuruecknehmen={
            korrekturOffen
              ? undefined
              : (gewaehlt) => {
                  setTeil(gewaehlt);
                  setFenster("korrektur");
                }
          }
          onClose={zu}
        />
      )}
      {fenster === "korrektur" && (
        <KorrekturDialog
          ziel={ziel}
          bezeichnung={bezeichnung}
          betrag={betrag}
          modes={modes}
          betragAenderbar={betragAenderbar}
          teil={teil ?? undefined}
          sofort={sofort}
          onClose={zu}
        />
      )}
      {fenster === "stand" && <StandFenster ziel={ziel} bezeichnung={bezeichnung} onClose={zu} />}
    </>
  );
}
