/** Organigramm mit Suche, Detailfenster und Export ; öffentlich, in der App und als Vorschau. */
import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { IconDownload, IconSearch } from "@tabler/icons-react";

import { exportiere, type OrganigrammFilter } from "../../api/verein";
import { useOrganigramm } from "../../hooks/useVerein";
import { useAuthStore } from "../../store/authStore";
import type { ExportWahl } from "../../types/verein";
import { baueBaum, trefferIds } from "../../utils/organigramm";
import KnotenDetail from "./KnotenDetail";
import OrganigrammBaum from "./OrganigrammBaum";

interface Props extends OrganigrammFilter {
  /** Ohne Inhalt nichts anzeigen (öffentliche Seite). */
  leerVerbergen?: boolean;
}

export default function OrganigrammAnzeige({ entwurf, oeffentlich, leerVerbergen }: Props) {
  const { t, i18n } = useTranslation("verein");
  const angemeldet = useAuthStore((s) => s.isAuthenticated);
  const filter = useMemo(() => ({ entwurf, oeffentlich }), [entwurf, oeffentlich]);
  const { data, isLoading, isError } = useOrganigramm(filter);
  const [suche, setSuche] = useState("");
  const [offen, setOffen] = useState<string | null>(null);
  const [laedt, setLaedt] = useState<ExportWahl | null>(null);
  const [exportFehler, setExportFehler] = useState(false);

  const knoten = useMemo(() => data?.knoten ?? [], [data]);
  const baum = useMemo(() => baueBaum(knoten), [knoten]);
  const treffer = useMemo(() => trefferIds(knoten, suche), [knoten, suche]);
  const gewaehlt = knoten.find((k) => k.id === offen);

  async function herunterladen(typ: ExportWahl) {
    setLaedt(typ);
    setExportFehler(false);
    try {
      const url = URL.createObjectURL(await exportiere(typ, i18n.language.slice(0, 2), filter));
      const link = document.createElement("a");
      link.href = url;
      link.download = `CID-Organigramm.${typ}`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 10_000);
    } catch {
      setExportFehler(true);
    } finally {
      setLaedt(null);
    }
  }

  if (knoten.length === 0) {
    if (leerVerbergen) return null;
    return (
      <p className="rounded-cid-lg bg-bg-primary p-6 text-center text-sm text-text-secondary shadow-sm">
        {isLoading ? t("laedt") : isError ? t("fehler") : t("leer")}
      </p>
    );
  }

  return (
    <section aria-label={t("titel")}>
      {leerVerbergen && <h2 className="mb-3 text-lg font-bold text-text-primary">{t("titel")}</h2>}
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <label className="relative min-w-0 flex-1 basis-60">
          <span className="sr-only">{t("suche.label")}</span>
          <IconSearch
            size={16}
            aria-hidden="true"
            className="absolute left-2.5 top-1/2 -translate-y-1/2 text-text-tertiary"
          />
          <input
            type="search"
            value={suche}
            onChange={(e) => setSuche(e.target.value)}
            placeholder={t("suche.platzhalter")}
            className="w-full rounded-cid border border-text-tertiary/30 bg-bg-primary py-2 pl-8 pr-2 text-sm"
          />
        </label>
        {angemeldet &&
          (["pdf", "png"] as const).map((typ) => (
            <button
              key={typ}
              type="button"
              disabled={laedt !== null}
              onClick={() => void herunterladen(typ)}
              className="inline-flex items-center gap-1.5 rounded-cid border border-text-tertiary/30 bg-bg-primary px-3 py-2 text-sm text-text-secondary hover:border-ca hover:text-ca disabled:opacity-50"
            >
              <IconDownload size={16} />
              {laedt === typ ? t("laedt") : typ === "pdf" ? t("export.pdf") : t("export.png")}
            </button>
          ))}
      </div>
      {exportFehler && (
        <p role="alert" className="mb-3 text-sm text-status-dangerText">
          {t("export.fehler")}
        </p>
      )}
      {treffer !== null && (
        <p role="status" className="mb-3 text-sm text-text-secondary">
          {treffer.size === 0 ? t("suche.keine") : t("suche.treffer", { count: treffer.size })}
        </p>
      )}
      <OrganigrammBaum baum={baum} treffer={treffer} onOeffnen={setOffen} />
      {data?.stand && !entwurf && (
        <p className="mt-4 text-xs text-text-tertiary">
          {t("stand", { datum: new Date(data.stand).toLocaleDateString(i18n.language) })}
        </p>
      )}
      {gewaehlt && (
        <KnotenDetail
          knoten={gewaehlt}
          kannBewerben={data?.kann_bewerben ?? false}
          vorschau={entwurf}
          onClose={() => setOffen(null)}
        />
      )}
    </section>
  );
}
