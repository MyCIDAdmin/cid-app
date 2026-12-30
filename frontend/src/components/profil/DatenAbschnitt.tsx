/**
 * Abschnitt „Meine Daten“ unter Mein Profil > Einstellungen : Löschung beantragen (Art. 17 DSGVO)
 * oder den Antrag zurückziehen. Bearbeitet wird er unter Verwaltung > Datenschutz.
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { useMeinAntrag, useMeinAntragAendern } from "../../hooks/useDatenschutz";
import { lokaleSprache } from "../../utils/datum";
import ConfirmDialog from "../ui/ConfirmDialog";
import DatenHerunterladen from "./DatenHerunterladen";

export default function DatenAbschnitt() {
  const { t } = useTranslation("datenschutz");
  const { data } = useMeinAntrag();
  const aendern = useMeinAntragAendern();
  const [frage, setFrage] = useState(false);

  return (
    <section className="rounded-cid-lg bg-bg-primary p-4 shadow-sm">
      <h2 className="text-sm font-bold text-text-primary">{t("mein.titel")}</h2>
      <p className="mb-3 text-xs text-text-tertiary">
        {t("mein.hinweis")}{" "}
        <Link to="/datenschutz" className="text-ca underline">
          {t("mein.erklaerung")}
        </Link>
      </p>
      <DatenHerunterladen />
      {data?.offen && data.frist && (
        <p className="mb-2 text-sm text-text-primary">
          {t("mein.laeuft", { datum: new Date(data.frist).toLocaleDateString(lokaleSprache()) })}
        </p>
      )}
      {data && (
        <button
          type="button"
          disabled={aendern.isPending}
          onClick={() => (data.offen ? aendern.mutate(null) : setFrage(true))}
          className="rounded-cid border border-text-tertiary/30 px-3 py-1.5 text-sm text-text-secondary hover:bg-bg-tertiary disabled:opacity-50"
        >
          {t(data.offen ? "mein.zurueckziehen" : "mein.beantragen")}
        </button>
      )}
      {aendern.isError && <p className="mt-2 text-xs text-status-dangerText">{t("fehler")}</p>}
      <ConfirmDialog
        open={frage}
        danger
        title={t("mein.frage_titel")}
        message={t("mein.frage_text")}
        confirmLabel={t("mein.beantragen")}
        onCancel={() => setFrage(false)}
        onConfirm={() => {
          setFrage(false);
          aendern.mutate("");
        }}
      />
    </section>
  );
}
