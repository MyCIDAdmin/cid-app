/** „Unser Verein“ : Organigramm und „Über uns“ für alle angemeldeten Personen, auch Fans. */
import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router-dom";

import UeberUnsTab from "../../components/public/UeberUnsTab";
import TabLeiste from "../../components/ui/TabLeiste";
import MeinEintrag from "../../components/verein/MeinEintrag";
import OrganigrammAnzeige from "../../components/verein/OrganigrammAnzeige";

export default function VereinPage() {
  const { t } = useTranslation("verein");
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") === "ueber-uns" ? "ueber-uns" : "organigramm";
  return (
    <div>
      <h1 className="text-xl font-bold text-text-primary">{t("seite.titel")}</h1>
      <p className="mb-4 mt-1 text-sm text-text-secondary">{t("seite.untertitel")}</p>
      <TabLeiste
        ariaLabel={t("seite.titel")}
        tabs={[
          { id: "organigramm", label: t("titel") },
          { id: "ueber-uns", label: t("seite.ueber_uns") },
        ]}
        aktiv={tab}
        onChange={(id) => setParams(id === "organigramm" ? {} : { tab: id }, { replace: true })}
      />
      {tab === "ueber-uns" ? (
        <UeberUnsTab ohneOrganigramm />
      ) : (
        <>
          <MeinEintrag />
          <OrganigrammAnzeige />
        </>
      )}
    </div>
  );
}
