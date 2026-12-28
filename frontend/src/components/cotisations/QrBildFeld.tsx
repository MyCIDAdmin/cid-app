/** QR-Bild fürs Bankkonto oder PayPal : Vorschau, Hochladen/Ersetzen, Entfernen (sofort wirksam). */
import { useRef } from "react";
import { useTranslation } from "react-i18next";

import { useSetzeQrBild } from "../../hooks/useZahlungshinweise";
import type { QrArt } from "../../types/zahlungshinweis";
import { extractApiErrorMessage } from "../../utils/apiError";

interface Props {
  art: QrArt;
  url: string;
  darfAendern: boolean;
}

const KNOPF =
  "rounded-cid border border-text-tertiary/30 px-3 py-1.5 text-sm hover:bg-bg-tertiary disabled:opacity-40";

export default function QrBildFeld({ art, url, darfAendern }: Props) {
  const { t } = useTranslation("cotisations");
  const eingabe = useRef<HTMLInputElement>(null);
  const setzen = useSetzeQrBild(art);
  const name = t(`zahlungsverbindung.qr.${art}`);

  return (
    <div className="md:col-span-2">
      <div className="mb-1 text-xs font-semibold text-text-secondary">{name}</div>
      <div className="flex flex-wrap items-center gap-4">
        {url ? (
          <img
            src={url}
            alt={name}
            className="h-32 w-32 rounded-cid border border-text-tertiary/20 bg-white object-contain p-1"
          />
        ) : (
          <span className="text-sm text-text-tertiary">{t("zahlungsverbindung.qr.keins")}</span>
        )}
        {darfAendern && (
          <div className="flex flex-wrap gap-2">
            <input
              ref={eingabe}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              aria-label={name}
              className="hidden"
              onChange={(e) => {
                const datei = e.target.files?.[0];
                if (datei) setzen.mutate(datei);
                e.target.value = "";
              }}
            />
            <button
              type="button"
              disabled={setzen.isPending}
              onClick={() => eingabe.current?.click()}
              className={`${KNOPF} text-text-secondary`}
            >
              {t(url ? "zahlungsverbindung.qr.ersetzen" : "zahlungsverbindung.qr.hochladen")}
            </button>
            {url && (
              <button
                type="button"
                disabled={setzen.isPending}
                onClick={() => setzen.mutate(null)}
                className={`${KNOPF} text-status-dangerText`}
              >
                {t("zahlungsverbindung.qr.entfernen")}
              </button>
            )}
          </div>
        )}
      </div>
      <p className="mt-1 text-xs text-text-tertiary">{t("zahlungsverbindung.qr.hinweis")}</p>
      {setzen.isError && (
        <p className="mt-1 text-xs text-status-dangerText">
          {extractApiErrorMessage(setzen.error, t("zahlungsverbindung.fehler"))}
        </p>
      )}
    </div>
  );
}
