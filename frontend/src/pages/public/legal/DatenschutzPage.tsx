/**
 * Route publique /datenschutz (retour utilisateur du 2026-09-28, point 3.2) — nachbau de
 * https://www.mycid.org/privacy, voir docstring legalContent.ts.
 */
import { useTranslation } from "react-i18next";

import FotoEntfernenKnopf from "../../../components/ui/FotoEntfernenKnopf";
import { DATENSCHUTZ } from "./legalContent";
import LegalPageLayout from "./LegalPageLayout";

export default function DatenschutzPage() {
  const { t, i18n } = useTranslation("common");
  const langue = i18n.language?.toLowerCase().startsWith("de") ? "de" : "fr";
  return (
    <LegalPageLayout contenu={DATENSCHUTZ[langue]}>
      <section
        id="foto"
        className="mt-4 rounded-cid-lg bg-bg-primary p-4 text-sm text-text-secondary shadow-card sm:p-6"
      >
        <h2 className="mb-1 text-base font-bold text-text-primary">{t("foto_entfernen.titel")}</h2>
        <p className="mb-2">{t("foto_entfernen.erklaerung")}</p>
        <FotoEntfernenKnopf className="text-ca" />
      </section>
    </LegalPageLayout>
  );
}
