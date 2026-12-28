/**
 * Erinnerungen je Zahlungsart (Wunsch Ghazi, 2026-12-28) : fällig X Tage nach dem Auftrag,
 * Erinnerungen X Tage vor und nach der Fälligkeit. Der Jahresbeitrag hat darunter seine eigene
 * Fälligkeit je Jahr (ConfigurationRelancePage).
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useAendereErinnerungsregel, useErinnerungsregeln } from "../../hooks/useZahlungshinweise";
import type { ErinnerungsArt, ErinnerungsRegel } from "../../types/zahlungshinweis";
import { extractApiErrorMessage } from "../../utils/apiError";

const REIHENFOLGE: ErinnerungsArt[] = [
  "adhesion",
  "evenement",
  "boutique",
  "projet",
  "autre",
  "don",
  "tippspiel",
  "autre_libre",
];

/** „3, 7“ → [3, 7] ; `null` bei ungültiger Eingabe. */
function leseTage(text: string, min: number): number[] | null {
  const teile = text.split(/[\s,;]+/).filter(Boolean);
  const zahlen = teile.map(Number);
  return zahlen.length <= 6 && zahlen.every((z) => Number.isInteger(z) && z >= min && z <= 365)
    ? zahlen
    : null;
}

function RegelZeile({ regel, modifiable }: { regel: ErinnerungsRegel; modifiable: boolean }) {
  const { t } = useTranslation("cotisations");
  const aendern = useAendereErinnerungsregel();
  const [aktiv, setAktiv] = useState(regel.aktiv);
  const [faellig, setFaellig] = useState(String(regel.faellig_tage));
  const [vor, setVor] = useState(regel.tage_vor.join(", "));
  const [nach, setNach] = useState(regel.tage_nach.join(", "));

  const vorTage = leseTage(vor, 0);
  const nachTage = leseTage(nach, 1);
  const faelligTage = leseTage(faellig, 0);
  const gueltig = vorTage !== null && nachTage !== null && faelligTage?.length === 1;
  const geaendert =
    aktiv !== regel.aktiv ||
    faellig !== String(regel.faellig_tage) ||
    vor !== regel.tage_vor.join(", ") ||
    nach !== regel.tage_nach.join(", ");
  const name = t(`erinnerungsregeln.art.${regel.art}`);

  function speichern() {
    if (!gueltig) return;
    aendern.mutate(
      {
        art: regel.art,
        payload: { aktiv, faellig_tage: faelligTage[0], tage_vor: vorTage, tage_nach: nachTage },
      },
      {
        onSuccess: (neu) => {
          setVor(neu.tage_vor.join(", "));
          setNach(neu.tage_nach.join(", "));
        },
      },
    );
  }

  const feld = (
    schluessel: "faellig" | "vor" | "nach",
    wert: string,
    setzen: (w: string) => void,
    ok: boolean,
  ) => (
    <td className="px-4 py-2" data-label={t(`erinnerungsregeln.${schluessel}`)}>
      <input
        aria-label={`${name}: ${t(`erinnerungsregeln.${schluessel}`)}`}
        aria-invalid={!ok}
        inputMode={schluessel === "faellig" ? "numeric" : "text"}
        value={wert}
        disabled={!modifiable}
        onChange={(e) => setzen(e.target.value)}
        className={`w-24 rounded-cid border bg-bg-primary px-2 py-1 text-sm disabled:opacity-50 ${
          ok ? "border-text-tertiary/30" : "border-status-dangerText"
        }`}
      />
    </td>
  );

  return (
    <tr className="border-b border-text-tertiary/10 align-top last:border-0">
      <td className="px-4 py-2" data-kopf>
        <label className="flex items-center gap-2 font-medium text-text-primary">
          <input
            type="checkbox"
            checked={aktiv}
            disabled={!modifiable}
            onChange={(e) => setAktiv(e.target.checked)}
          />
          {name}
        </label>
        <p className="mt-0.5 text-xs text-text-tertiary">
          {regel.art === "evenement"
            ? t("erinnerungsregeln.hinweis_evenement")
            : regel.art === "boutique"
              ? t("erinnerungsregeln.hinweis_boutique")
              : null}
        </p>
      </td>
      {feld("faellig", faellig, setFaellig, faelligTage?.length === 1)}
      {feld("vor", vor, setVor, vorTage !== null)}
      {feld("nach", nach, setNach, nachTage !== null)}
      <td className="px-4 py-2" data-aktionen>
        <button
          type="button"
          onClick={speichern}
          disabled={!geaendert || !gueltig || aendern.isPending || !modifiable}
          aria-label={`${name}: ${t("erinnerungsregeln.speichern")}`}
          className="rounded-cid bg-ca px-2.5 py-1 text-xs font-medium text-white hover:bg-cad disabled:opacity-40"
        >
          {t("erinnerungsregeln.speichern")}
        </button>
        {!gueltig && (
          <p className="mt-1 text-xs text-status-dangerText">{t("erinnerungsregeln.ungueltig")}</p>
        )}
        {aendern.isError && (
          <p className="mt-1 text-xs text-status-dangerText">
            {extractApiErrorMessage(aendern.error, t("erinnerungsregeln.fehler"))}
          </p>
        )}
        {aendern.isSuccess && !geaendert && (
          <p role="status" className="mt-1 text-xs text-status-successText">
            {t("erinnerungsregeln.gespeichert")}
          </p>
        )}
      </td>
    </tr>
  );
}

export default function ErinnerungsRegeln({ modifiable }: { modifiable: boolean }) {
  const { t } = useTranslation("cotisations");
  const regeln = useErinnerungsregeln();
  const sortiert = [...(regeln.data ?? [])].sort(
    (a, b) => REIHENFOLGE.indexOf(a.art) - REIHENFOLGE.indexOf(b.art),
  );

  return (
    <section className="mb-8">
      <h2 className="text-base font-bold text-text-primary">{t("erinnerungsregeln.titel")}</h2>
      <p className="mb-3 text-sm text-text-tertiary">{t("erinnerungsregeln.untertitel")}</p>
      {regeln.isLoading && (
        <p className="text-sm text-text-tertiary">{t("erinnerungsregeln.laedt")}</p>
      )}
      {regeln.isError && (
        <p className="text-sm text-status-dangerText">{t("erinnerungsregeln.fehler_laden")}</p>
      )}
      {sortiert.length > 0 && (
        <div className="overflow-x-auto rounded-cid-lg bg-bg-primary shadow-sm">
          <table className="cid-karten w-full text-sm">
            <thead>
              <tr className="border-b border-text-tertiary/20 text-left text-xs font-semibold text-text-tertiary">
                <th className="px-4 py-2">{t("erinnerungsregeln.zahlungsart")}</th>
                <th className="px-4 py-2">{t("erinnerungsregeln.faellig")}</th>
                <th className="px-4 py-2">{t("erinnerungsregeln.vor")}</th>
                <th className="px-4 py-2">{t("erinnerungsregeln.nach")}</th>
                <th className="px-4 py-2" />
              </tr>
            </thead>
            <tbody>
              {sortiert.map((r) => (
                <RegelZeile key={r.art} regel={r} modifiable={modifiable} />
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="mt-2 text-xs text-text-tertiary">{t("erinnerungsregeln.beispiel")}</p>
    </section>
  );
}
