/** Notfallkopie (öffnet sich ohne MyCID) und Aufbewahrung des Wiederherstellungscodes. */
import { useState } from "react";
import { useTranslation } from "react-i18next";

import * as api from "../../api/tresor";
import { useTresorAktion } from "../../hooks/useTresor";
import { extractApiErrorMessage } from "../../utils/apiError";
import { lokaleSprache } from "../../utils/datum";
import { declencherTelechargement } from "../../utils/telechargement";
import { notfallkopie } from "../../utils/tresorNotfallkopie";
import { FELD, Fehler, HAUPT, KARTE, LABEL, NEBEN } from "./ui";
import type { Offen } from "./Zugangstor";
import { RotationDialog } from "./ZugriffTab";

const datum = (iso: string) => new Date(iso).toLocaleDateString(lokaleSprache());

interface Props {
  offen: Offen;
  status: api.Status;
  onNeu: (offen: Offen) => void;
}

export default function NotfallTab({ offen, status, onNeu }: Props) {
  const { t } = useTranslation("tresor");
  const n = status.notfall!;
  const [ort, setOrt] = useState(n.code_ort);
  const [erneuern, setErneuern] = useState(false);
  const kopie = useTresorAktion(async () => {
    const alles = await api.getAlles("notfallkopie");
    declencherTelechargement(
      new Blob([notfallkopie(alles)], { type: "text/html" }),
      `MyCID-Notfallkopie-${alles.stand.slice(0, 10)}.html`,
    );
    await api.kopieGespeichert(alles.version, alles.stand);
  });
  const ortSpeichern = useTresorAktion(api.codeOrtSpeichern);
  const text = (e: unknown) => (e ? extractApiErrorMessage(e, t("fehler.allgemein")) : null);
  return (
    <div className="grid items-start gap-4 lg:grid-cols-2">
      <section className={`${KARTE} space-y-3`}>
        <h2 className="text-sm font-semibold text-text-primary">{t("notfall.kopie_titel")}</h2>
        <p className="text-sm text-text-secondary">{t("notfall.kopie_intro")}</p>
        <p
          className={`text-sm font-medium ${n.kopie_veraltet ? "text-status-dangerText" : "text-status-successText"}`}
        >
          {!n.kopie_am
            ? t("notfall.keine_kopie")
            : t(n.kopie_veraltet ? "notfall.kopie_alt" : "notfall.kopie_aktuell", {
                datum: datum(n.kopie_am),
              })}
        </p>
        <Fehler text={text(kopie.error)} />
        <button
          type="button"
          className={HAUPT}
          disabled={kopie.isPending}
          onClick={() => kopie.mutate(undefined)}
        >
          {t("notfall.kopie_laden")}
        </button>
      </section>
      <section className={`${KARTE} space-y-3`}>
        <h2 className="text-sm font-semibold text-text-primary">{t("notfall.code_titel")}</h2>
        <p className="text-sm text-text-secondary">{t("notfall.code_intro")}</p>
        <ul className="list-disc space-y-1 pl-5 text-sm text-text-secondary">
          {(t("notfall.orte", { returnObjects: true }) as string[]).map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ul>
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            ortSpeichern.mutate(ort.trim());
          }}
        >
          <label className={LABEL}>
            {t("code.ort")}
            <input
              required
              maxLength={200}
              value={ort}
              onChange={(e) => setOrt(e.target.value)}
              className={FELD}
            />
          </label>
          <p className="text-xs text-text-tertiary">
            {t("notfall.geprueft", { datum: datum(n.code_geprueft_am) })}
          </p>
          <Fehler text={text(ortSpeichern.error)} />
          <div className="flex flex-wrap gap-2">
            <button type="submit" className={NEBEN} disabled={ortSpeichern.isPending}>
              {t("notfall.ort_geprueft")}
            </button>
            <button type="button" className={NEBEN} onClick={() => setErneuern(true)}>
              {t("notfall.erneuern")}
            </button>
          </div>
        </form>
      </section>
      {erneuern && (
        <RotationDialog
          offen={offen}
          ort={n.code_ort}
          person={null}
          onNeu={onNeu}
          onClose={() => setErneuern(false)}
        />
      )}
    </div>
  );
}
