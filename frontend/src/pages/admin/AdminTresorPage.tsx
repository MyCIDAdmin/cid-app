/**
 * Tresor (Verwaltung › System) : Zugänge des Vereins, nur für freigeschaltete App-Administratoren.
 * Der Tresorschlüssel lebt nur im Speicher dieser Seite : Verlassen, Neuladen oder fünf Minuten
 * ohne Eingabe sperren den Tresor.
 */
import { IconLock } from "@tabler/icons-react";
import { useCallback, useState } from "react";
import { useTranslation } from "react-i18next";

import EintraegeTab from "../../components/tresor/EintraegeTab";
import NotfallTab from "../../components/tresor/NotfallTab";
import PruefungTab from "../../components/tresor/PruefungTab";
import UebergabeTab from "../../components/tresor/UebergabeTab";
import { Fehler, KARTE, NEBEN } from "../../components/tresor/ui";
import Zugangstor, { type Offen } from "../../components/tresor/Zugangstor";
import ZugriffTab from "../../components/tresor/ZugriffTab";
import TabLeiste from "../../components/ui/TabLeiste";
import { SPERRE_MINUTEN, useAutoSperre, useTresorStatus } from "../../hooks/useTresor";

const TABS = ["eintraege", "pruefung", "uebergabe", "zugriff", "notfall"] as const;

export default function AdminTresorPage() {
  const { t } = useTranslation("tresor");
  const status = useTresorStatus();
  const [offen, setOffen] = useState<Offen | null>(null);
  const [tab, setTab] = useState<string>("eintraege");
  const sperren = useCallback(() => setOffen(null), []);
  useAutoSperre(offen !== null, sperren);

  const s = status.data;
  // Hat jemand anderes den Schlüssel gewechselt oder den Zugriff entzogen, gilt der alte nicht mehr.
  const gueltig =
    offen !== null && !!s?.zugang?.freigeschaltet && !!s.notfall && offen.version >= s.version;
  return (
    <div>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-xl font-bold text-text-primary">{t("titel")}</h1>
          <p className="mt-1 max-w-3xl text-sm text-text-secondary">{t("intro")}</p>
        </div>
        {gueltig && (
          <button
            type="button"
            className={`${NEBEN} inline-flex items-center gap-1`}
            onClick={sperren}
            title={t("sperre_hinweis", { minuten: SPERRE_MINUTEN })}
          >
            <IconLock size={16} /> {t("sperren")}
          </button>
        )}
      </div>
      {status.isError && <Fehler text={t("fehler.allgemein")} />}
      {s && !gueltig && <Zugangstor status={s} onOffen={setOffen} />}
      {s && gueltig && (
        <>
          {(s.notfall!.kopie_veraltet || !s.notfall!.kopie_am) && tab !== "notfall" && (
            <p className={`${KARTE} mb-4 text-sm text-text-secondary`}>
              {t("notfall.banner")}{" "}
              <button
                type="button"
                className="font-medium text-ca underline"
                onClick={() => setTab("notfall")}
              >
                {t("tab.notfall")}
              </button>
            </p>
          )}
          <TabLeiste
            tabs={TABS.map((id) => ({ id, label: t(`tab.${id}`) }))}
            aktiv={tab}
            onChange={setTab}
            ariaLabel={t("titel")}
          />
          {tab === "eintraege" && <EintraegeTab offen={offen} />}
          {tab === "pruefung" && <PruefungTab offen={offen} />}
          {tab === "uebergabe" && <UebergabeTab />}
          {tab === "zugriff" && <ZugriffTab offen={offen} status={s} onNeu={setOffen} />}
          {tab === "notfall" && <NotfallTab offen={offen} status={s} onNeu={setOffen} />}
        </>
      )}
    </div>
  );
}
