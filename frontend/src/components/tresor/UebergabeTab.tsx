import { useState } from "react";
import { useTranslation } from "react-i18next";

import * as api from "../../api/tresor";
import { useEintraege } from "../../hooks/useTresor";
import { lokaleSprache } from "../../utils/datum";
import { declencherTelechargement } from "../../utils/telechargement";
import { uebergabeOffen } from "../../utils/tresorPasswort";
import { Fehler, HAUPT, KARTE } from "./ui";

export default function UebergabeTab() {
  const { t, i18n } = useTranslation("tresor");
  const { data = [] } = useEintraege();
  const [fehler, setFehler] = useState(false);
  const aktive = data.filter((e) => !e.geloescht_am);
  const mitStand = aktive
    .map((e) => ({ e, offen: uebergabeOffen(e) }))
    .sort((a, b) => b.offen.length - a.offen.length);
  const bereit = mitStand.filter((x) => x.offen.length === 0).length;
  const uebergeben = aktive.filter((e) => e.uebergeben_am).length;
  return (
    <section className={`${KARTE} space-y-4`}>
      <p className="text-sm text-text-secondary">{t("uebergabe.intro")}</p>
      <ol className="list-decimal space-y-1 pl-5 text-sm text-text-secondary">
        {(t("uebergabe.schritte", { returnObjects: true }) as string[]).map((s) => (
          <li key={s}>{s}</li>
        ))}
      </ol>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm font-semibold text-text-primary">
          {t("uebergabe.stand", { bereit, uebergeben, anzahl: aktive.length })}
        </p>
        <button
          type="button"
          className={HAUPT}
          disabled={aktive.length === 0}
          onClick={async () => {
            setFehler(false);
            try {
              const sprache = i18n.language.startsWith("fr") ? "fr" : "de";
              declencherTelechargement(
                await api.getUebergabeliste(sprache),
                "MyCID-Uebergabeliste.pdf",
              );
            } catch {
              setFehler(true);
            }
          }}
        >
          {t("uebergabe.pdf")}
        </button>
      </div>
      <Fehler text={fehler ? t("fehler.allgemein") : null} />
      <ul className="divide-y divide-text-tertiary/10">
        {mitStand.map(({ e, offen }) => (
          <li key={e.id} className="flex flex-wrap justify-between gap-x-4 gap-y-1 py-2 text-sm">
            <span className="min-w-0 break-words font-medium text-text-primary">
              {e.titel}
              {e.uebergeben_am && (
                <span className="block text-xs font-normal text-text-tertiary">
                  {t("uebergabe.am", {
                    datum: new Date(e.uebergeben_am).toLocaleDateString(lokaleSprache()),
                  })}
                </span>
              )}
            </span>
            <span
              className={`text-xs ${offen.length ? "text-status-dangerText" : "text-status-successText"}`}
            >
              {offen.length
                ? offen.map((o) => t(`offen.${o}`)).join(" · ")
                : t("liste.vollstaendig")}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
