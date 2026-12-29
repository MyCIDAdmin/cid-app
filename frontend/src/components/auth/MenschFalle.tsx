import type { RefObject } from "react";

/** Feld, das nur Bots ausfüllen : für Menschen unsichtbar, per Tastatur und Vorleser übersprungen. */
export default function MenschFalle({ feld }: { feld: RefObject<HTMLInputElement> }) {
  return (
    <div aria-hidden="true" className="absolute -left-[9999px] h-px w-px overflow-hidden">
      <input ref={feld} type="text" name="website" tabIndex={-1} autoComplete="off" />
    </div>
  );
}
