import { useTranslation } from "react-i18next";

/** Herunterladen und Weiterverwenden der Bilder sind untersagt. */
export default function BilderHinweis({ className = "" }: { className?: string }) {
  const { t } = useTranslation("common");
  return <p className={`text-[11px] text-text-tertiary ${className}`}>{t("bilder_hinweis")}</p>;
}
