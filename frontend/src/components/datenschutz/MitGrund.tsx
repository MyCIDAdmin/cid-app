import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";

/** Knopf, der vor der Aktion nach einem Grund fragt (Ablehnen, Archiv öffnen). */
export default function MitGrund({
  knopf,
  frage,
  laeuft,
  onAbsenden,
}: {
  knopf: string;
  frage: string;
  laeuft: boolean;
  onAbsenden: (grund: string) => void;
}) {
  const { t } = useTranslation("datenschutz");
  const [offen, setOffen] = useState(false);
  const [grund, setGrund] = useState("");
  const klasse = "rounded-cid border border-text-tertiary/30 px-3 py-1 text-xs text-text-secondary";

  function absenden(e: FormEvent) {
    e.preventDefault();
    if (!grund.trim()) return;
    onAbsenden(grund.trim());
    setOffen(false);
    setGrund("");
  }

  if (!offen) {
    return (
      <button type="button" className={klasse} onClick={() => setOffen(true)}>
        {knopf}
      </button>
    );
  }
  return (
    <form onSubmit={absenden} className="flex w-full flex-wrap items-end gap-2">
      <label className="min-w-0 flex-1 text-xs text-text-secondary">
        {frage}
        <input
          autoFocus
          value={grund}
          maxLength={300}
          onChange={(e) => setGrund(e.target.value)}
          className="mt-1 w-full rounded-cid border border-text-tertiary/30 bg-bg-primary px-2 py-1 text-sm"
        />
      </label>
      <button
        type="submit"
        disabled={!grund.trim() || laeuft}
        className="rounded-cid bg-ca px-3 py-1 text-xs font-medium text-white disabled:opacity-50"
      >
        {knopf}
      </button>
      <button type="button" className={klasse} onClick={() => setOffen(false)}>
        {t("abbrechen")}
      </button>
    </form>
  );
}
