/**
 * Texte der Seite „Über uns“ (öffentlich und unter „Unser Verein“) auf Deutsch und Französisch.
 * Gespeichert wird nur, was vom mitgelieferten Text abweicht.
 */
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import UeberUnsTab from "../../components/public/UeberUnsTab";
import TabLeiste from "../../components/ui/TabLeiste";
import { usePageAccess } from "../../hooks/useRbac";
import { useUeberUnsSpeichern, useUeberUnsTexte, useUeberUnsVorgabe } from "../../hooks/useVerein";
import type { UeberUnsTexte } from "../../types/verein";
import { extractApiErrorMessage } from "../../utils/apiError";

type Texte = Record<string, { de: string; fr: string }>;

const GRUPPEN: { id: string; felder: string[] }[] = [
  { id: "einleitung", felder: ["titre", "intro"] },
  { id: "geschichte", felder: ["geschichte_titre", "geschichte_text"] },
  {
    id: "club",
    felder: [
      "club_titre",
      "club_text",
      "kennzahl_meistertitel_valeur",
      "kennzahl_meistertitel_label",
      "kennzahl_pokalsiege_valeur",
      "kennzahl_pokalsiege_label",
      "kennzahl_caf_valeur",
      "kennzahl_caf_label",
    ],
  },
  {
    id: "werte",
    felder: [
      "werte_titre",
      ...["leidenschaft", "gemeinschaft", "kultur", "exzellenz"].flatMap((w) => [
        `wert_${w}_titre`,
        `wert_${w}_text`,
      ]),
    ],
  },
  { id: "kontakt", felder: ["kontakt_titre", "kontakt_text"] },
];
const ALLE = GRUPPEN.flatMap((g) => g.felder);
const SPRACHEN = ["de", "fr"] as const;
const FELD =
  "w-full rounded-cid border border-text-tertiary/30 bg-bg-primary px-2 py-1.5 text-sm disabled:opacity-70";

/** „wert_kultur_text“ → „text“ : Beschriftung nach der Art des Feldes. */
const artVon = (feld: string) => feld.slice(feld.lastIndexOf("_") + 1);

function Formular({
  vorgabe,
  geaendert,
  darfAendern,
}: {
  vorgabe: Texte;
  geaendert: UeberUnsTexte;
  darfAendern: boolean;
}) {
  const { t } = useTranslation("verein");
  const speichern = useUeberUnsSpeichern();
  const start = (): Texte =>
    Object.fromEntries(ALLE.map((f) => [f, { ...(geaendert[f] ?? vorgabe[f]) }]));
  const [werte, setWerte] = useState<Texte>(start);
  const gleich = (a: Texte[string], b: Texte[string]) =>
    a.de.trim() === b.de.trim() && a.fr.trim() === b.fr.trim();
  const offen = ALLE.filter((f) => !gleich(werte[f], geaendert[f] ?? vorgabe[f]));
  const leer = offen.some((f) => !werte[f].de.trim() || !werte[f].fr.trim());

  function absenden(e: FormEvent) {
    e.preventDefault();
    speichern.mutate(
      Object.fromEntries(offen.map((f) => [f, gleich(werte[f], vorgabe[f]) ? null : werte[f]])),
    );
  }

  return (
    <form onSubmit={absenden} className="space-y-6">
      {GRUPPEN.map((g) => (
        <fieldset
          key={g.id}
          disabled={!darfAendern}
          className="min-w-0 space-y-4 rounded-cid-lg bg-bg-primary p-4 shadow-sm"
        >
          <legend className="float-left mb-2 w-full text-base font-bold text-text-primary">
            {t(`texte.gruppe.${g.id}`)}
          </legend>
          {g.felder.map((f) => {
            const lang = artVon(f) === "text" || f === "intro";
            const Feld = lang ? "textarea" : "input";
            const eigener = !gleich(werte[f], vorgabe[f]);
            return (
              <div key={f} className="clear-both">
                <div className="grid gap-3 sm:grid-cols-2">
                  {SPRACHEN.map((s) => (
                    <label key={s} className="block text-xs font-medium text-text-secondary">
                      {t(`texte.art.${artVon(f)}`)} ({t(`texte.sprache.${s}`)})
                      <Feld
                        value={werte[f][s]}
                        onChange={(e) =>
                          setWerte((w) => ({ ...w, [f]: { ...w[f], [s]: e.target.value } }))
                        }
                        maxLength={lang ? 3000 : 120}
                        {...(lang ? { rows: 4 } : {})}
                        className={`mt-1 ${FELD}`}
                      />
                    </label>
                  ))}
                </div>
                {eigener && darfAendern && (
                  <button
                    type="button"
                    onClick={() => setWerte((w) => ({ ...w, [f]: { ...vorgabe[f] } }))}
                    className="mt-1 text-xs font-medium text-ca underline"
                  >
                    {t("texte.zuruecksetzen")}
                  </button>
                )}
              </div>
            );
          })}
        </fieldset>
      ))}
      {darfAendern && (
        <div className="sticky bottom-0 flex flex-wrap items-center gap-3 border-t border-text-tertiary/20 bg-bg-primary p-3">
          <button
            type="submit"
            disabled={offen.length === 0 || leer || speichern.isPending}
            className="rounded-cid bg-ca px-4 py-2 text-sm font-medium text-white hover:bg-cad disabled:opacity-50"
          >
            {t("texte.speichern")}
          </button>
          <p
            role={speichern.isError || leer ? "alert" : "status"}
            className={`text-sm ${speichern.isError || leer ? "text-status-dangerText" : "text-text-secondary"}`}
          >
            {speichern.isError
              ? extractApiErrorMessage(speichern.error, t("fehler"))
              : leer
                ? t("texte.beide_sprachen")
                : offen.length > 0
                  ? t("texte.offen", { count: offen.length })
                  : speichern.isSuccess
                    ? t("texte.gespeichert")
                    : ""}
          </p>
        </div>
      )}
    </form>
  );
}

export default function AdminUeberUnsPage() {
  const { t } = useTranslation("verein");
  const { data: geaendert, isError } = useUeberUnsTexte();
  const { modifiable } = usePageAccess("page_ueber_uns");
  const [reiter, setReiter] = useState("texte");
  const { data: vorgabe, isError: vorgabeFehlt } = useUeberUnsVorgabe(ALLE);

  return (
    <div>
      <h1 className="text-xl font-bold text-text-primary">{t("texte.titel")}</h1>
      <p className="mb-4 mt-1 text-sm text-text-secondary">{t("texte.untertitel")}</p>
      {!modifiable && <p className="mb-3 text-sm text-text-secondary">{t("admin.nur_lesen")}</p>}
      <TabLeiste
        ariaLabel={t("texte.titel")}
        tabs={[
          { id: "texte", label: t("texte.reiter_texte") },
          { id: "vorschau", label: t("texte.reiter_ansicht") },
        ]}
        aktiv={reiter}
        onChange={setReiter}
      />
      {/* Das Formular bleibt bestehen, damit beim Wechsel zur Ansicht nichts verloren geht. */}
      <div hidden={reiter !== "texte"}>
        {vorgabe && geaendert ? (
          <Formular vorgabe={vorgabe} geaendert={geaendert} darfAendern={modifiable} />
        ) : (
          <p className="text-sm text-text-secondary">
            {t(isError || vorgabeFehlt ? "fehler" : "laedt")}
          </p>
        )}
      </div>
      {reiter === "vorschau" && <UeberUnsTab ohneOrganigramm />}
    </div>
  );
}
