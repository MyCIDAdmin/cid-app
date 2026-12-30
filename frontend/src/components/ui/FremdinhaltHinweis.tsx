import { useTranslation } from "react-i18next";

import { type Anbieter, erlaubeFremdinhalt } from "../../hooks/useFremdinhalt";

/** Platzhalter, bis die Person dem Laden vom fremden Anbieter zustimmt (siehe useFremdinhalt). */
export default function FremdinhaltHinweis({
  anbieter,
  className = "",
}: {
  anbieter: Anbieter;
  className?: string;
}) {
  const { t } = useTranslation("common");
  return (
    <div
      className={`flex flex-col items-start justify-center gap-2 rounded-cid bg-bg-tertiary p-3 text-xs text-text-secondary ${className}`}
    >
      <p>{t(`fremdinhalt.${anbieter}.hinweis`)}</p>
      <button
        type="button"
        onClick={() => erlaubeFremdinhalt(anbieter)}
        className="rounded-cid border border-ca bg-bg-primary px-3 py-1 font-medium text-ca"
      >
        {t(`fremdinhalt.${anbieter}.laden`)}
      </button>
    </div>
  );
}
