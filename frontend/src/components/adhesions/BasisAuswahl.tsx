/** „Baut auf“ : wählt das Angebot, dessen Vorteile übernommen werden, und zeigt sie als Vorschau. */
import { useTranslation } from "react-i18next";

import type { OffreAdhesion } from "../../types/adhesion";
import { alleVorteile } from "./angebotsLogik";
import { vorteilText } from "./vorteile";

export default function BasisAuswahl({
  id,
  wert,
  moeglich,
  onChange,
  disabled,
}: {
  id: string;
  wert: string | null;
  /** Wählbare Angebote (siehe `moeglicheBasis`). */
  moeglich: OffreAdhesion[];
  onChange: (offreId: string | null) => void;
  disabled?: boolean;
}) {
  const { t } = useTranslation("adhesions");
  const basis = moeglich.find((o) => o.id === wert);
  const geerbt = basis ? alleVorteile(basis) : [];

  return (
    <div className="mb-3 text-xs text-text-secondary">
      <label htmlFor={id} className="mb-1 block text-[11px] font-bold text-text-primary">
        {t("admin_offres.basis_label")}
      </label>
      <select
        id={id}
        value={wert ?? ""}
        onChange={(e) => onChange(e.target.value || null)}
        disabled={disabled}
        className="w-full max-w-xs rounded-cid border border-text-tertiary/30 px-2 py-1 text-xs disabled:opacity-40"
      >
        <option value="">{t("admin_offres.basis_keine")}</option>
        {moeglich.map((o) => (
          <option key={o.id} value={o.id}>
            {o.nom}
          </option>
        ))}
      </select>
      <p className="mt-1 text-[11px] text-text-tertiary">{t("admin_offres.basis_hinweis")}</p>
      {basis && (
        <div className="mt-2 rounded-cid bg-bg-tertiary/40 p-2">
          <p className="text-[11px] font-medium text-text-primary">
            {t("admin_offres.basis_uebernommen", { name: basis.nom })}
          </p>
          <ul className="mt-1 space-y-0.5 text-[11px]">
            {geerbt.map((v) => (
              <li key={v.ordre}>✓ {vorteilText(v)}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
