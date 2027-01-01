import { useTranslation } from "react-i18next";

/** Fotos mit erkennbaren Kindern werden nicht veröffentlicht (Entscheidung Ghazi, 2027-01-01). */
export default function KinderBilderHinweis({ className = "" }: { className?: string }) {
  const { t } = useTranslation("common");
  return <p className={`text-[11px] text-text-tertiary ${className}`}>{t("kinder_bilder")}</p>;
}
