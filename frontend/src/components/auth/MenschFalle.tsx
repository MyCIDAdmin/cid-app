import type { RefObject } from "react";

/**
 * Feld, das nur Bots ausfüllen : für Menschen unsichtbar, per Tastatur und Vorleser übersprungen.
 * Bewusst ohne Namen wie „website“ : Den füllt das automatische Ausfüllen mancher Handys mit aus,
 * `autoComplete="off"` wird dabei nicht immer beachtet. Die data-Attribute gelten Passwort-Managern.
 */
export default function MenschFalle({ feld }: { feld: RefObject<HTMLInputElement> }) {
  return (
    <div aria-hidden="true" className="absolute -left-[9999px] h-px w-px overflow-hidden">
      <input
        ref={feld}
        type="text"
        name="zusatz_leer"
        tabIndex={-1}
        autoComplete="off"
        data-lpignore="true"
        data-1p-ignore="true"
        data-bwignore="true"
        data-form-type="other"
      />
    </div>
  );
}
