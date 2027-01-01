import { useState } from "react";
import { useTranslation } from "react-i18next";

import * as api from "../../api/tresor";
import { eintragEntschluesseln } from "../../utils/tresorKrypto";
import { pruefen } from "../../utils/tresorPasswort";
import { Fehler, HAUPT, KARTE } from "./ui";
import type { Offen } from "./Zugangstor";

export default function PruefungTab({ offen }: { offen: Offen }) {
  const { t } = useTranslation("tresor");
  const [ergebnis, setErgebnis] = useState<{
    anzahl: number;
    funde: ReturnType<typeof pruefen>;
  } | null>(null);
  const [laeuft, setLaeuft] = useState(false);
  const [fehler, setFehler] = useState(false);

  async function starten() {
    setLaeuft(true);
    setFehler(false);
    try {
      const { eintraege } = await api.getAlles("pruefung");
      const liste = await Promise.all(
        eintraege.map(async (e) => ({
          eintrag: e,
          inhalt: await eintragEntschluesseln<api.Inhalt>(offen.schluessel, e.id, e.inhalt),
        })),
      );
      setErgebnis({
        anzahl: liste.filter((x) => x.inhalt.passwort).length,
        funde: pruefen(liste),
      });
    } catch {
      setFehler(true);
    }
    setLaeuft(false);
  }

  return (
    <section className={`${KARTE} space-y-4`}>
      <p className="text-sm text-text-secondary">{t("pruefung.intro")}</p>
      <button type="button" className={HAUPT} disabled={laeuft} onClick={starten}>
        {laeuft ? t("laeuft") : t("pruefung.starten")}
      </button>
      <Fehler text={fehler ? t("fehler.allgemein") : null} />
      {ergebnis && (
        <div role="status" className="space-y-2">
          <p className="text-sm font-semibold text-text-primary">
            {ergebnis.funde.length
              ? t("pruefung.funde", { funde: ergebnis.funde.length, anzahl: ergebnis.anzahl })
              : t("pruefung.gut", { anzahl: ergebnis.anzahl })}
          </p>
          <ul className="divide-y divide-text-tertiary/10">
            {ergebnis.funde.map(({ eintrag, maengel }) => (
              <li key={eintrag.id} className="py-2 text-sm">
                <span className="font-medium text-text-primary">{eintrag.titel}</span>
                <ul className="text-xs text-status-dangerText">
                  {maengel.map((m) => (
                    <li key={m}>{t(`mangel.${m}`)}</li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
