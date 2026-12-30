/** Konten ohne Zugang, weil sie unter 18 sind ; der App-Administrator berichtigt Tippfehler. */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { useDarfHandeln } from "../../hooks/useAufsicht";
import { berichtigeGeburtsdatum, type GesperrtesKonto, listGesperrteKonten } from "../../api/alter";
import { extractApiErrorMessage } from "../../utils/apiError";
import { heuteIso, lokaleSprache } from "../../utils/datum";
import ZahlungsFenster, { BESCHRIFTUNG, FELD } from "../cotisations/ZahlungsFenster";

const KEY = ["alter-gesperrt"];
const tag = (iso: string) => new Date(iso).toLocaleDateString(lokaleSprache());

export default function AlterListe() {
  const { t } = useTranslation("aktivitaet");
  const darfHandeln = useDarfHandeln();
  const { data } = useQuery({ queryKey: KEY, queryFn: listGesperrteKonten, retry: false });
  const [auswahl, setAuswahl] = useState<GesperrtesKonto | null>(null);
  if (!data) return null;
  return (
    <section className="rounded-cid-lg bg-bg-primary p-4 shadow-sm" aria-labelledby="alter-titel">
      <h3 id="alter-titel" className="text-sm font-semibold text-text-primary">
        {t("alter.titel")} ({data.length})
      </h3>
      <p className="mt-1 text-xs text-text-tertiary">
        {t(data.length ? "alter.hinweis" : "alter.leer")}
      </p>
      <ul className="mt-2 divide-y divide-text-tertiary/10">
        {data.map((k) => (
          <li key={k.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
            <div className="min-w-0 text-sm text-text-primary">
              <span className="font-medium">{k.name}</span>
              <span className="block text-xs text-text-tertiary [overflow-wrap:anywhere]">
                {k.email} · {t(k.mitglied ? "alter.mitglied" : "alter.fan")} ·{" "}
                {t("alter.geboren", { datum: tag(k.geburtsdatum), frei: tag(k.frei_ab) })}
              </span>
            </div>
            {darfHandeln && (
              <button
                type="button"
                className="rounded-cid border border-ca px-3 py-1 text-xs font-medium text-ca"
                onClick={() => setAuswahl(k)}
              >
                {t("alter.berichtigen")}
              </button>
            )}
          </li>
        ))}
      </ul>
      {auswahl && <Berichtigen konto={auswahl} onClose={() => setAuswahl(null)} />}
    </section>
  );
}

function Berichtigen({ konto, onClose }: { konto: GesperrtesKonto; onClose: () => void }) {
  const { t } = useTranslation("aktivitaet");
  const queryClient = useQueryClient();
  const [datum, setDatum] = useState(konto.geburtsdatum);
  const [grund, setGrund] = useState("");
  const senden = useMutation({
    mutationFn: berichtigeGeburtsdatum,
    onSuccess: () => {
      onClose();
      return queryClient.invalidateQueries({ queryKey: KEY });
    },
  });
  const gueltig = datum && datum !== konto.geburtsdatum && grund.trim().length >= 5;
  return (
    <ZahlungsFenster titel={t("alter.berichtigen")} bezeichnung={konto.name} onClose={onClose}>
      <p className="mt-2 text-sm text-text-secondary">{t("alter.berichtigen_text")}</p>
      <label htmlFor="berichtigen-datum" className={`mt-3 ${BESCHRIFTUNG}`}>
        {t("alter.datum")}
      </label>
      <input
        id="berichtigen-datum"
        type="date"
        max={heuteIso()}
        value={datum}
        onChange={(e) => setDatum(e.target.value)}
        className={FELD}
      />
      <label htmlFor="berichtigen-grund" className={`mt-3 ${BESCHRIFTUNG}`}>
        {t("alter.grund")}
      </label>
      <input
        id="berichtigen-grund"
        maxLength={300}
        value={grund}
        onChange={(e) => setGrund(e.target.value)}
        className={FELD}
      />
      {senden.isError && (
        <p role="alert" className="mt-2 text-sm text-status-dangerText">
          {extractApiErrorMessage(senden.error, t("alter.fehler"))}
        </p>
      )}
      <div className="mt-4 flex justify-end gap-2">
        <button
          type="button"
          onClick={onClose}
          className="rounded-cid border border-text-tertiary/30 px-3 py-2 text-sm text-text-secondary"
        >
          {t("alter.abbrechen")}
        </button>
        <button
          type="button"
          disabled={!gueltig || senden.isPending}
          onClick={() =>
            senden.mutate({ id: konto.id, geburtsdatum: datum, begruendung: grund.trim() })
          }
          className="rounded-cid bg-ca px-3 py-2 text-sm font-medium text-white hover:bg-cad disabled:opacity-50"
        >
          {t("alter.speichern")}
        </button>
      </div>
    </ZahlungsFenster>
  );
}
