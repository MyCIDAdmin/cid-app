/** Rahmen der Fenster „Teilzahlung“ und „Korrektur“. */
import type { ReactNode } from "react";

import { hintergrundKlick } from "../../hooks/useEscapeSchliessen";
import { EscapeSchliessen } from "../ui/EscapeSchliessen";

interface Props {
  titel: string;
  bezeichnung: string;
  onClose: () => void;
  children: ReactNode;
}

export const FELD =
  "mt-1 w-full rounded-cid border border-text-tertiary/30 bg-bg-primary px-2 py-1.5 text-sm";
export const BESCHRIFTUNG = "block text-xs font-semibold text-text-secondary";

export default function ZahlungsFenster({ titel, bezeichnung, onClose, children }: Props) {
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="zahlungsfenster-titel"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      {...hintergrundKlick(onClose)}
    >
      <EscapeSchliessen onClose={onClose} />
      <div className="max-h-[90vh] w-full max-w-md overflow-y-auto whitespace-normal rounded-cid-lg bg-bg-primary p-5 text-left shadow-xl">
        <h2 id="zahlungsfenster-titel" className="text-base font-semibold text-text-primary">
          {titel}
        </h2>
        <p className="mt-1 text-sm font-medium text-text-primary">{bezeichnung}</p>
        {children}
      </div>
    </div>
  );
}
