import { IconCheck, IconCopy } from "@tabler/icons-react";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState, type InputHTMLAttributes, type ReactNode } from "react";
import { useTranslation } from "react-i18next";

import { hintergrundKlick, useEscapeSchliessen } from "../../hooks/useEscapeSchliessen";
import { pruefzahl } from "../../utils/tresorKrypto";

export const KARTE = "rounded-cid-lg bg-bg-primary p-4 shadow-sm";
export const HAUPT =
  "rounded-cid bg-ca px-4 py-2 text-sm font-medium text-white hover:bg-cad disabled:opacity-50";
export const NEBEN =
  "rounded-cid border border-text-tertiary/30 px-3 py-1.5 text-sm text-text-secondary hover:bg-bg-tertiary disabled:opacity-50";
export const FELD =
  "mt-1 w-full rounded-cid border border-text-tertiary/30 bg-bg-primary px-2 py-1.5 text-sm text-text-primary";
export const LABEL = "block text-xs font-medium text-text-secondary";

export function Fehler({ text }: { text: string | null }) {
  return text ? (
    <p role="alert" className="text-sm text-status-dangerText">
      {text}
    </p>
  ) : null;
}

/**
 * Feld für Geheimes. Bewusst kein `type="password"` : der Browser würde das Passwort speichern und
 * den Tresor nach dem Sperren wieder ausfüllen (`autocomplete="off"` beachtet er dort nicht). Die
 * Punkte macht CSS ; kann ein Browser das nicht, bleibt es beim Passwortfeld.
 */
export function GeheimFeld({
  sichtbar = false,
  className = FELD,
  ...rest
}: InputHTMLAttributes<HTMLInputElement> & { sichtbar?: boolean }) {
  const perCss = globalThis.CSS?.supports?.("-webkit-text-security", "disc") ?? false;
  return (
    <input
      {...rest}
      type={sichtbar || perCss ? "text" : "password"}
      autoComplete="off"
      autoCorrect="off"
      autoCapitalize="none"
      spellCheck={false}
      data-1p-ignore
      data-lpignore="true"
      data-bwignore
      className={`${className} ${!sichtbar && perCss ? "[-webkit-text-security:disc]" : ""}`}
    />
  );
}

const ABLAGE_SEKUNDEN = 30;

/** Kopieren ; nach 30 Sekunden wird die Zwischenablage geleert (soweit der Browser es erlaubt). */
export function Kopieren({ wert, label }: { wert: string; label: string }) {
  const { t } = useTranslation("tresor");
  const [fertig, setFertig] = useState(false);
  return (
    <button
      type="button"
      className={`${NEBEN} inline-flex items-center gap-1`}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(wert);
        } catch {
          return;
        }
        setFertig(true);
        window.setTimeout(() => setFertig(false), 2_000);
        window.setTimeout(
          () => void navigator.clipboard.writeText("").catch(() => undefined),
          ABLAGE_SEKUNDEN * 1_000,
        );
      }}
    >
      {fertig ? <IconCheck size={15} /> : <IconCopy size={15} />}
      {fertig ? t("kopiert") : label}
    </button>
  );
}

export function Dialog({
  titel,
  onClose,
  children,
}: {
  titel: string;
  onClose: () => void;
  children: ReactNode;
}) {
  useEscapeSchliessen(onClose, true);
  useEffect(() => {
    const vorher = document.activeElement as HTMLElement | null;
    return () => vorher?.focus?.();
  }, []);
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={titel}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      {...hintergrundKlick(onClose)}
    >
      <div className="max-h-full w-full max-w-xl overflow-y-auto rounded-cid-lg bg-bg-primary p-5 shadow-xl">
        <h2 className="mb-4 text-base font-semibold text-text-primary">{titel}</h2>
        {children}
      </div>
    </div>
  );
}

export function Pruefzahl({ schluessel }: { schluessel: string }) {
  const { data } = useQuery({
    queryKey: ["tresor-pruefzahl", schluessel],
    queryFn: () => pruefzahl(schluessel),
    staleTime: Infinity,
  });
  return <span className="whitespace-nowrap font-mono">{data ?? "…"}</span>;
}
