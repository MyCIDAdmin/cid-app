/**
 * Automatisch gesperrte Konten und IP-Adressen (apps/aktivitaet/sperren.py) mit Freigabe. Ohne
 * Sperren erscheint nur eine kurze Zeile.
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { useDarfHandeln } from "../../hooks/useAufsicht";
import { useSperreAufheben, useSperren } from "../../hooks/useAktivitaet";
import type { Sperre } from "../../types/aktivitaet";
import { zeitpunkt } from "../../utils/aktivitaet";
import ConfirmDialog from "../ui/ConfirmDialog";

export default function SperrenListe() {
  const { t, i18n } = useTranslation("aktivitaet");
  const darfHandeln = useDarfHandeln();
  const { data } = useSperren();
  const aufheben = useSperreAufheben();
  const [auswahl, setAuswahl] = useState<Sperre | null>(null);
  if (!data) return null;
  const name = (s: Sperre) => s.user?.name || s.user?.email || s.ip || "";

  return (
    <section className="rounded-cid-lg bg-bg-primary p-4 shadow-sm" aria-labelledby="sperren-titel">
      <h3 id="sperren-titel" className="text-sm font-semibold text-text-primary">
        {t("sperren.titel")} ({data.length})
      </h3>
      <p className="mt-1 text-xs text-text-tertiary">
        {t(data.length ? "sperren.hinweis" : "sperren.leer")}
      </p>
      <ul className="mt-2 divide-y divide-text-tertiary/10">
        {data.map((s) => (
          <li key={s.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
            <div className="min-w-0 text-sm text-text-primary">
              <span className="font-medium">{name(s)}</span>
              <span className="block text-xs text-text-tertiary">
                {t(`sperren.grund.${s.grund}`, { n: s.anzahl, minuten: s.minuten })} ·{" "}
                {zeitpunkt(s.erstellt_am, i18n.language)}
                {s.bis && ` · ${t("sperren.bis", { zeit: zeitpunkt(s.bis, i18n.language) })}`}
              </span>
            </div>
            {darfHandeln && (
              <button
                type="button"
                className="rounded-cid border border-ca px-3 py-1 text-xs font-medium text-ca"
                onClick={() => setAuswahl(s)}
              >
                {t("sperren.freigeben")}
              </button>
            )}
          </li>
        ))}
      </ul>
      {auswahl && (
        <ConfirmDialog
          open
          title={t("sperren.frage_titel")}
          message={t(auswahl.user ? "sperren.frage_konto" : "sperren.frage_ip", {
            name: name(auswahl),
          })}
          confirmLabel={t("sperren.freigeben")}
          onCancel={() => setAuswahl(null)}
          onConfirm={() => aufheben.mutate(auswahl.id, { onSettled: () => setAuswahl(null) })}
        />
      )}
    </section>
  );
}
