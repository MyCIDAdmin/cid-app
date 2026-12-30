/**
 * Inhalt der Seite „Aktivität“ (Release 20–24, seit Release 36 eigene Seite unter „System“) :
 * Cockpit, Auffälligkeiten, Nutzung, Berichte, Rechteprüfung, Journal und Datenpflege.
 * Kacheln und IP-Adressen des Cockpits öffnen das Journal mit passendem Filter.
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useDarfHandeln } from "../../hooks/useAufsicht";
import { ANSICHTEN, type Ansicht, type JournalFilter } from "../../types/aktivitaet";
import AuffaelligkeitenPanel from "./AuffaelligkeitenPanel";
import BerichtePanel from "./BerichtePanel";
import JournalPanel from "./JournalPanel";
import NutzungPanel from "./NutzungPanel";
import PflegePanel from "./PflegePanel";
import ReviewPanel from "./ReviewPanel";
import UebersichtPanel from "./UebersichtPanel";

export default function AktivitaetTab({ startAnsicht = "uebersicht" }: { startAnsicht?: Ansicht }) {
  const { t } = useTranslation("aktivitaet");
  const darfHandeln = useDarfHandeln();
  const [ansicht, setAnsicht] = useState<Ansicht>(startAnsicht);
  const [filter, setFilter] = useState<JournalFilter>({ seite: 1 });

  function imJournalOeffnen(neu: JournalFilter) {
    setFilter({ ...neu, seite: 1 });
    setAnsicht("journal");
  }

  return (
    <div>
      <p className="mb-3 text-xs text-text-tertiary">{t("hinweis")}</p>
      <div className="mb-3 flex flex-wrap gap-2">
        {ANSICHTEN.filter((a) => darfHandeln || a !== "pflege").map((a) => (
          <button
            key={a}
            type="button"
            aria-pressed={ansicht === a}
            onClick={() => setAnsicht(a)}
            className={`rounded-cid-lg px-3 py-1 text-xs font-medium ${
              ansicht === a ? "bg-ca text-white" : "bg-bg-tertiary text-text-secondary"
            }`}
          >
            {t(`ansicht.${a}`)}
          </button>
        ))}
      </div>
      {ansicht === "uebersicht" && (
        <UebersichtPanel imJournalOeffnen={imJournalOeffnen} ansichtOeffnen={setAnsicht} />
      )}
      {ansicht === "auffaelligkeiten" && (
        <AuffaelligkeitenPanel imJournalOeffnen={imJournalOeffnen} />
      )}
      {ansicht === "nutzung" && <NutzungPanel />}
      {ansicht === "berichte" && <BerichtePanel />}
      {ansicht === "review" && <ReviewPanel />}
      {darfHandeln && ansicht === "pflege" && <PflegePanel />}
      {ansicht === "journal" && <JournalPanel filter={filter} setFilter={setFilter} />}
    </div>
  );
}
