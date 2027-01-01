import { useState } from "react";
import { useTranslation } from "react-i18next";

import * as api from "../../api/tresor";
import { useEintraege, useTresorAktion } from "../../hooks/useTresor";
import { lokaleSprache } from "../../utils/datum";
import { eintragVerschluesseln } from "../../utils/tresorKrypto";
import { uebergabeOffen } from "../../utils/tresorPasswort";
import EintragAnsicht from "./EintragAnsicht";
import EintragFormular from "./EintragFormular";
import { FELD, Fehler, HAUPT, KARTE, NEBEN } from "./ui";
import type { Offen } from "./Zugangstor";

/** Typische Konten des Vereins als leere Einträge ; Namen sind in beiden Sprachen gleich. */
const VORLAGE: [string, api.Kategorie][] = [
  ["Gmail MyCID", "email"],
  ["Railway PROD", "hosting"],
  ["GitHub MyCIDAdmin", "hosting"],
  ["Domain mycid.org", "domain"],
  ["Domain my-cid.de (INWX)", "domain"],
  ["IONOS", "email"],
  ["Brevo", "dienst"],
  ["DeepL", "dienst"],
  ["Telegram-Bot", "dienst"],
  ["PayPal", "zahlung"],
  ["Facebook", "social"],
  ["Instagram", "social"],
  ["MyCID App-Administrator", "app"],
  ["SECRET_FIELD_KEY (PROD)", "schluessel"],
];

const TAG = 86_400_000;

export default function EintraegeTab({ offen }: { offen: Offen }) {
  const { t } = useTranslation("tresor");
  const { data = [], isLoading, isError } = useEintraege();
  const [suche, setSuche] = useState("");
  const [kategorie, setKategorie] = useState("");
  const [papierkorb, setPapierkorb] = useState(false);
  const [geoeffnet, setGeoeffnet] = useState<string | null>(null);
  const [neu, setNeu] = useState(false);
  const zurueck = useTresorAktion(api.eintragZurueck);
  const vorlage = useTresorAktion(async () => {
    for (const [titel, k] of VORLAGE) {
      const id = crypto.randomUUID();
      await api.eintragSpeichern({
        id,
        titel,
        kategorie: k,
        inhalt: await eintragVerschluesseln(offen.schluessel, id, {}),
        version: offen.version,
        passwort_neu: false,
        ablauf_am: null,
        verantwortlich: "",
        vertretung: "",
        zweiter_faktor: "unklar",
        uebergeben_am: null,
      });
    }
  });

  const aktive = data.filter((e) => !e.geloescht_am);
  const geloeschte = data.length - aktive.length;
  const q = suche.trim().toLowerCase();
  const liste = data.filter(
    (e) =>
      !!e.geloescht_am === papierkorb &&
      (!kategorie || e.kategorie === kategorie) &&
      (!q || `${e.titel} ${e.verantwortlich} ${e.vertretung}`.toLowerCase().includes(q)),
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-2">
        <input
          type="search"
          aria-label={t("liste.suche")}
          placeholder={t("liste.suche")}
          value={suche}
          onChange={(e) => setSuche(e.target.value)}
          className={`${FELD} !mt-0 min-w-0 flex-1 basis-40`}
        />
        <select
          aria-label={t("feld.kategorie")}
          value={kategorie}
          onChange={(e) => setKategorie(e.target.value)}
          className={`${FELD} !mt-0 !w-auto`}
        >
          <option value="">{t("liste.alle_kategorien")}</option>
          {api.KATEGORIEN.map((k) => (
            <option key={k} value={k}>
              {t(`kategorie.${k}`)}
            </option>
          ))}
        </select>
        {(geloeschte > 0 || papierkorb) && (
          <button
            type="button"
            className={NEBEN}
            aria-pressed={papierkorb}
            onClick={() => setPapierkorb(!papierkorb)}
          >
            {papierkorb ? t("liste.zurueck") : t("liste.papierkorb", { anzahl: geloeschte })}
          </button>
        )}
        <button type="button" className={HAUPT} onClick={() => setNeu(true)}>
          {t("formular.neu")}
        </button>
      </div>
      <Fehler text={isError || zurueck.isError || vorlage.isError ? t("fehler.allgemein") : null} />
      {papierkorb && <p className="text-sm text-text-secondary">{t("liste.papierkorb_hinweis")}</p>}

      {!isLoading && !isError && data.length === 0 && (
        <div className={`${KARTE} space-y-3`}>
          <p className="text-sm text-text-secondary">{t("liste.leer")}</p>
          <button
            type="button"
            className={NEBEN}
            disabled={vorlage.isPending}
            onClick={() => vorlage.mutate(undefined)}
          >
            {vorlage.isPending ? t("laeuft") : t("liste.vorlage", { anzahl: VORLAGE.length })}
          </button>
        </div>
      )}
      {data.length > 0 && liste.length === 0 && (
        <p className="text-sm text-text-secondary">{t("liste.keine_treffer")}</p>
      )}
      <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {liste.map((e) => {
          const punkte = uebergabeOffen(e).length;
          const tage = e.ablauf_am ? Math.ceil((Date.parse(e.ablauf_am) - Date.now()) / TAG) : null;
          return (
            <li key={e.id} className={`${KARTE} flex min-w-0 flex-col gap-2`}>
              <p className="text-xs text-text-tertiary">{t(`kategorie.${e.kategorie}`)}</p>
              <p className="break-words text-sm font-semibold text-text-primary">{e.titel}</p>
              <p className="text-xs text-text-secondary">
                {e.verantwortlich || t("offen.verantwortlich")}
              </p>
              {tage !== null && tage <= 30 && (
                <p className="text-xs font-medium text-status-dangerText">
                  {t(tage < 0 ? "liste.abgelaufen" : "liste.laeuft_ab", {
                    datum: new Date(e.ablauf_am!).toLocaleDateString(lokaleSprache()),
                  })}
                </p>
              )}
              <div className="mt-auto flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs text-text-tertiary">
                  {punkte ? t("liste.punkte", { count: punkte }) : t("liste.vollstaendig")}
                </span>
                <button
                  type="button"
                  className={NEBEN}
                  aria-label={`${t(papierkorb ? "zurueckholen" : "liste.oeffnen")}: ${e.titel}`}
                  onClick={() => (papierkorb ? zurueck.mutate(e.id) : setGeoeffnet(e.id))}
                >
                  {t(papierkorb ? "zurueckholen" : "liste.oeffnen")}
                </button>
              </div>
            </li>
          );
        })}
      </ul>
      {neu && (
        <EintragFormular
          offen={offen}
          onClose={() => setNeu(false)}
          onGespeichert={() => setNeu(false)}
        />
      )}
      {geoeffnet && (
        <EintragAnsicht id={geoeffnet} offen={offen} onClose={() => setGeoeffnet(null)} />
      )}
    </div>
  );
}
