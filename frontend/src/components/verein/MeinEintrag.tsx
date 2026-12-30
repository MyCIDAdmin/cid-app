/**
 * Die Person entscheidet selbst, wer Name und Bild im Organigramm sieht. Offen, solange nichts
 * entschieden ist, danach zugeklappt ; ändern und widerrufen geht jederzeit.
 */
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import { useEntscheiden, useMeinEintrag, useMeinFoto } from "../../hooks/useVerein";
import type { MeinEintrag as Eintrag, Sichtbarkeit } from "../../types/verein";
import { extractApiErrorMessage } from "../../utils/apiError";
import { titelVon } from "../../utils/organigramm";
import PersonBild from "./PersonBild";

const WAHL = ["oeffentlich", "intern", "keine"] as const;

function Formular({ eintrag }: { eintrag: Eintrag }) {
  const { t, i18n } = useTranslation("verein");
  const speichern = useEntscheiden();
  const foto = useMeinFoto();
  const datei = useRef<HTMLInputElement>(null);
  const [wahl, setWahl] = useState<Sichtbarkeit>(eintrag.sichtbarkeit);
  const [mitBild, setMitBild] = useState(eintrag.mit_bild);
  // Ersetzt oder entfernt jemand das Bild, gilt die alte Auswahl nicht mehr.
  useEffect(() => setMitBild(eintrag.mit_bild), [eintrag.mit_bild]);

  const aemter = eintrag.aemter.map((a) => titelVon(a, i18n.language)).join(", ");
  const fehler = speichern.error ?? foto.error;

  return (
    <div className="space-y-4 pt-3">
      <p className="text-sm text-text-secondary">{t("mein.einleitung", { aemter })}</p>
      <div className="flex flex-wrap items-center gap-3">
        <PersonBild name={eintrag.name} foto={eintrag.foto} gross />
        <div className="flex flex-wrap gap-2">
          <input
            ref={datei}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            aria-label={t("mein.bild_waehlen")}
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) foto.mutate(f);
              e.target.value = "";
            }}
          />
          <button
            type="button"
            disabled={foto.isPending}
            onClick={() => datei.current?.click()}
            className="rounded-cid border border-ca px-3 py-1.5 text-sm font-medium text-ca hover:bg-cal disabled:opacity-50"
          >
            {t(eintrag.foto ? "mein.bild_ersetzen" : "mein.bild_hochladen")}
          </button>
          {eintrag.foto && (
            <button
              type="button"
              disabled={foto.isPending}
              onClick={() => foto.mutate(null)}
              className="rounded-cid px-3 py-1.5 text-sm text-text-secondary hover:text-ca"
            >
              {t("mein.bild_entfernen")}
            </button>
          )}
        </div>
      </div>
      <fieldset className="space-y-2">
        <legend className="mb-1 text-sm font-semibold text-text-primary">{t("mein.frage")}</legend>
        {WAHL.map((w) => (
          <label key={w} className="flex items-start gap-2 text-sm text-text-primary">
            <input
              type="radio"
              name="orga-sichtbarkeit"
              checked={wahl === w}
              onChange={() => setWahl(w)}
              className="mt-0.5 accent-ca"
            />
            <span>{t(`mein.wahl.${w}`)}</span>
          </label>
        ))}
      </fieldset>
      {eintrag.foto && wahl !== "keine" && wahl !== "offen" && (
        <label className="flex items-start gap-2 text-sm text-text-primary">
          <input
            type="checkbox"
            checked={mitBild}
            onChange={(e) => setMitBild(e.target.checked)}
            className="mt-0.5 accent-ca"
          />
          <span>{t("mein.mit_bild")}</span>
        </label>
      )}
      <p className="text-xs text-text-tertiary">{t("mein.widerruf")}</p>
      {fehler && (
        <p role="alert" className="text-sm text-status-dangerText">
          {extractApiErrorMessage(fehler, t("fehler"))}
        </p>
      )}
      {speichern.isSuccess && (
        <p role="status" className="text-sm text-status-successText">
          {t("mein.gespeichert")}
        </p>
      )}
      <button
        type="button"
        disabled={wahl === "offen" || speichern.isPending}
        onClick={() => speichern.mutate({ sichtbarkeit: wahl, mit_bild: mitBild })}
        className="rounded-cid bg-ca px-3 py-2 text-sm font-medium text-white hover:bg-cad disabled:opacity-50"
      >
        {t("mein.speichern")}
      </button>
    </div>
  );
}

export default function MeinEintrag() {
  const { data: eintrag } = useMeinEintrag();
  return eintrag ? <Bereich eintrag={eintrag} /> : null;
}

function Bereich({ eintrag }: { eintrag: Eintrag }) {
  const { t } = useTranslation("verein");
  const offen = eintrag.sichtbarkeit === "offen";
  // Nach dem Speichern offen lassen, sonst verschwindet die Bestätigung.
  const [aufgeklappt, setAufgeklappt] = useState(offen);
  return (
    <details
      open={aufgeklappt}
      onToggle={(e) => setAufgeklappt(e.currentTarget.open)}
      className={`mb-5 rounded-cid-lg border bg-bg-primary p-4 shadow-sm ${offen ? "border-ca" : "border-text-tertiary/20"}`}
    >
      <summary className="cursor-pointer text-sm font-bold text-text-primary">
        {t(offen ? "mein.titel_offen" : "mein.titel")}
      </summary>
      <Formular eintrag={eintrag} />
    </details>
  );
}
