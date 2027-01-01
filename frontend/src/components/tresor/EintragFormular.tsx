import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import * as api from "../../api/tresor";
import { useTresorAktion } from "../../hooks/useTresor";
import { extractApiErrorMessage } from "../../utils/apiError";
import { eintragVerschluesseln } from "../../utils/tresorKrypto";
import { generieren, istSchwach } from "../../utils/tresorPasswort";
import { Dialog, FELD, Fehler, HAUPT, LABEL, NEBEN } from "./ui";
import type { Offen } from "./Zugangstor";

interface Props {
  offen: Offen;
  /** Zum Ändern : Eintrag mit verschlüsseltem und entschlüsseltem Inhalt. */
  vorhanden?: { eintrag: api.EintragMitInhalt; inhalt: api.Inhalt };
  onClose: () => void;
  onGespeichert: () => void;
}

const LEER: api.Uebergabe = {
  titel: "",
  kategorie: "dienst",
  ablauf_am: null,
  verantwortlich: "",
  vertretung: "",
  zweiter_faktor: "unklar",
  uebergeben_am: null,
};

export default function EintragFormular({ offen, vorhanden, onClose, onGespeichert }: Props) {
  const { t } = useTranslation("tresor");
  const [id] = useState(() => vorhanden?.eintrag.id ?? crypto.randomUUID());
  const [d, setD] = useState<api.Uebergabe>(() => {
    if (!vorhanden) return LEER;
    const e = vorhanden.eintrag;
    return Object.fromEntries(
      Object.keys(LEER).map((k) => [k, e[k as keyof api.Uebergabe]]),
    ) as unknown as api.Uebergabe;
  });
  const [i, setI] = useState<api.Inhalt>(vorhanden?.inhalt ?? {});
  const [sichtbar, setSichtbar] = useState(!vorhanden);
  const [laenge, setLaenge] = useState(20);
  const [sonder, setSonder] = useState(true);

  const speichern = useTresorAktion(async () => {
    const alt = vorhanden?.inhalt ?? {};
    const inhalt = Object.fromEntries(
      Object.entries(i).filter(([, v]) => v && v.trim()),
    ) as api.Inhalt;
    const gleich = (["benutzername", "passwort", "adresse", "codes", "notizen"] as const).every(
      (k) => (alt[k] ?? "") === (inhalt[k] ?? ""),
    );
    await api.eintragSpeichern({
      ...d,
      titel: d.titel.trim(),
      id,
      // Unveränderter Inhalt bleibt, wie er ist : sonst entstünde eine neue Fassung im Verlauf.
      inhalt:
        vorhanden && gleich
          ? vorhanden.eintrag.inhalt
          : await eintragVerschluesseln(offen.schluessel, id, inhalt),
      version: offen.version,
      passwort_neu: !!inhalt.passwort && inhalt.passwort !== alt.passwort,
      ...(vorhanden ? { revision: vorhanden.eintrag.revision } : {}),
    });
  });

  const text = (k: "verantwortlich" | "vertretung") => (
    <label className={LABEL}>
      {t(`feld.${k}`)}
      <input
        value={d[k]}
        maxLength={100}
        onChange={(e) => setD({ ...d, [k]: e.target.value })}
        className={FELD}
      />
    </label>
  );
  const datum = (k: "ablauf_am" | "uebergeben_am") => (
    <label className={LABEL}>
      {t(`feld.${k}`)}
      <input
        type="date"
        value={d[k] ?? ""}
        onChange={(e) => setD({ ...d, [k]: e.target.value || null })}
        className={FELD}
      />
    </label>
  );
  const geheim = (k: keyof api.Inhalt, lang = false) => {
    const Feld = lang ? "textarea" : "input";
    return (
      <label className={LABEL}>
        {t(`feld.${k}`)}
        <Feld
          value={i[k] ?? ""}
          autoComplete="off"
          maxLength={lang ? 8000 : 500}
          {...(lang ? { rows: 3 } : {})}
          onChange={(e) => setI({ ...i, [k]: e.target.value })}
          className={FELD}
        />
      </label>
    );
  };

  return (
    <Dialog titel={t(vorhanden ? "formular.aendern" : "formular.neu")} onClose={onClose}>
      <form
        className="space-y-4"
        autoComplete="off"
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          speichern.mutate(undefined, { onSuccess: onGespeichert });
        }}
      >
        <div className="grid gap-3 sm:grid-cols-2">
          <label className={LABEL}>
            {t("feld.titel")}
            <input
              required
              maxLength={120}
              value={d.titel}
              onChange={(e) => setD({ ...d, titel: e.target.value })}
              className={FELD}
            />
          </label>
          <label className={LABEL}>
            {t("feld.kategorie")}
            <select
              value={d.kategorie}
              onChange={(e) => setD({ ...d, kategorie: e.target.value as api.Kategorie })}
              className={FELD}
            >
              {api.KATEGORIEN.map((k) => (
                <option key={k} value={k}>
                  {t(`kategorie.${k}`)}
                </option>
              ))}
            </select>
          </label>
        </div>
        <p className="text-xs text-text-tertiary">{t("formular.titel_hinweis")}</p>

        <fieldset className="space-y-3 rounded-cid border border-text-tertiary/20 p-3">
          <legend className="px-1 text-xs font-semibold text-text-secondary">
            {t("formular.verschluesselt")}
          </legend>
          {geheim("benutzername")}
          <div>
            <label className={LABEL}>
              {t("feld.passwort")}
              <input
                type={sichtbar ? "text" : "password"}
                autoComplete="new-password"
                spellCheck={false}
                maxLength={4000}
                value={i.passwort ?? ""}
                onChange={(e) => setI({ ...i, passwort: e.target.value })}
                className={`${FELD} font-mono`}
              />
            </label>
            {i.passwort && istSchwach(i.passwort) && (
              <p className="mt-1 text-xs text-status-dangerText">{t("mangel.schwach")}</p>
            )}
            <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-text-secondary">
              <button
                type="button"
                className={NEBEN}
                onClick={() => {
                  setI({ ...i, passwort: generieren(laenge, sonder) });
                  setSichtbar(true);
                }}
              >
                {t("generator.knopf")}
              </button>
              <label className="flex items-center gap-1">
                {t("generator.laenge")}
                <input
                  type="number"
                  min={12}
                  max={64}
                  value={laenge}
                  onChange={(e) =>
                    setLaenge(Math.min(64, Math.max(12, Number(e.target.value) || 20)))
                  }
                  className="w-16 rounded-cid border border-text-tertiary/30 bg-bg-primary px-2 py-1"
                />
              </label>
              <label className="flex items-center gap-1">
                <input
                  type="checkbox"
                  checked={sonder}
                  onChange={(e) => setSonder(e.target.checked)}
                />
                {t("generator.sonderzeichen")}
              </label>
              <label className="flex items-center gap-1">
                <input
                  type="checkbox"
                  checked={sichtbar}
                  onChange={(e) => setSichtbar(e.target.checked)}
                />
                {t("anzeigen")}
              </label>
            </div>
          </div>
          {geheim("adresse")}
          {geheim("codes", true)}
          {geheim("notizen", true)}
        </fieldset>

        <fieldset className="grid gap-3 rounded-cid border border-text-tertiary/20 p-3 sm:grid-cols-2">
          <legend className="px-1 text-xs font-semibold text-text-secondary">
            {t("formular.uebergabe")}
          </legend>
          {text("verantwortlich")}
          {text("vertretung")}
          <label className={LABEL}>
            {t("feld.zweiter_faktor")}
            <select
              value={d.zweiter_faktor}
              onChange={(e) =>
                setD({ ...d, zweiter_faktor: e.target.value as api.Uebergabe["zweiter_faktor"] })
              }
              className={FELD}
            >
              {api.FAKTOREN.map((f) => (
                <option key={f} value={f}>
                  {t(`faktor.${f}`)}
                </option>
              ))}
            </select>
          </label>
          {datum("ablauf_am")}
          {datum("uebergeben_am")}
        </fieldset>
        <Fehler
          text={
            speichern.error ? extractApiErrorMessage(speichern.error, t("fehler.allgemein")) : null
          }
        />
        <div className="flex justify-end gap-2">
          <button type="button" className={NEBEN} onClick={onClose}>
            {t("abbrechen")}
          </button>
          <button type="submit" disabled={speichern.isPending} className={HAUPT}>
            {t("speichern")}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
