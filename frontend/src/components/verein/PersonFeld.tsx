/** Verwaltung : Person eines Amts wählen (Mitglied oder Name ohne Konto), Bild und Zustimmung. */
import { useRef, useState } from "react";
import { useTranslation } from "react-i18next";

import * as api from "../../api/verein";
import type { OrgaPersonAdmin } from "../../types/verein";
import { extractApiErrorMessage } from "../../utils/apiError";
import MembreSearchPicker from "../membres/MembreSearchPicker";
import PersonBild from "./PersonBild";

interface Props {
  label: string;
  person: OrgaPersonAdmin | null;
  onChange: (person: OrgaPersonAdmin | null) => void;
}

const LINK = "text-sm font-medium text-ca underline disabled:opacity-50";

export default function PersonFeld({ label, person, onChange }: Props) {
  const { t } = useTranslation("verein");
  const datei = useRef<HTMLInputElement>(null);
  const [ohneKonto, setOhneKonto] = useState(false);
  const [name, setName] = useState("");
  const [laeuft, setLaeuft] = useState(false);
  const [fehler, setFehler] = useState("");

  async function tue(aktion: () => Promise<OrgaPersonAdmin>) {
    setLaeuft(true);
    setFehler("");
    try {
      onChange(await aktion());
    } catch (e) {
      setFehler(extractApiErrorMessage(e, t("fehler")));
    } finally {
      setLaeuft(false);
    }
  }

  return (
    <div role="group" aria-label={label}>
      <span className="mb-1 block text-xs font-medium text-text-secondary">{label}</span>
      {person ? (
        <div className="flex flex-wrap items-center gap-3 rounded-cid border border-text-tertiary/30 p-2">
          <PersonBild name={person.name} foto={person.foto} />
          <div className="min-w-0 flex-1">
            <p className="break-words text-sm font-semibold text-text-primary">{person.name}</p>
            <p className="text-xs text-text-tertiary">
              {t(`zustimmung.${person.sichtbarkeit}`)}
              {person.foto && !person.mit_bild && ` · ${t("zustimmung.bild_offen")}`}
            </p>
            {!person.aktiv && (
              <p className="text-xs text-status-warningText">{t("admin.nicht_aktiv")}</p>
            )}
            {!person.membre && (
              <label className="mt-1 flex items-start gap-2 text-xs text-text-primary">
                <input
                  type="checkbox"
                  disabled={laeuft}
                  checked={person.sichtbarkeit === "oeffentlich"}
                  onChange={(e) => {
                    const ja = e.target.checked;
                    void tue(() => api.bestaetigeZustimmung(person.id, ja));
                  }}
                  className="mt-0.5 accent-ca"
                />
                <span>{t("admin.zustimmung_liegt_vor")}</span>
              </label>
            )}
            <div className="mt-1 flex flex-wrap gap-3">
              <input
                ref={datei}
                type="file"
                accept="image/jpeg,image/png,image/webp"
                aria-label={t("admin.bild_fuer", { name: person.name })}
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) void tue(() => api.personFoto(person.id, f));
                  e.target.value = "";
                }}
              />
              <button
                type="button"
                disabled={laeuft}
                onClick={() => datei.current?.click()}
                className={LINK}
              >
                {t(person.foto ? "mein.bild_ersetzen" : "mein.bild_hochladen")}
              </button>
              {person.foto && (
                <button
                  type="button"
                  disabled={laeuft}
                  onClick={() => void tue(() => api.personFoto(person.id, null))}
                  className={LINK}
                >
                  {t("mein.bild_entfernen")}
                </button>
              )}
              <button
                type="button"
                disabled={laeuft}
                onClick={() => onChange(null)}
                className={LINK}
              >
                {t("admin.person_entfernen")}
              </button>
            </div>
          </div>
        </div>
      ) : (
        <div className="space-y-1">
          {ohneKonto ? (
            <div className="flex gap-2">
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                maxLength={120}
                aria-label={t("admin.name_ohne_konto")}
                placeholder={t("admin.name_ohne_konto")}
                className="min-w-0 flex-1 rounded-cid border border-text-tertiary/30 bg-bg-primary px-2 py-1.5 text-sm"
              />
              <button
                type="button"
                disabled={laeuft || !name.trim()}
                onClick={() => void tue(() => api.holePerson({ name: name.trim() }))}
                className="rounded-cid border border-ca px-3 text-sm font-medium text-ca disabled:opacity-50"
              >
                {t("admin.uebernehmen")}
              </button>
            </div>
          ) : (
            <MembreSearchPicker
              selection={null}
              onSelect={(m) => {
                if (m) void tue(() => api.holePerson({ membre: m.id }));
              }}
              placeholder={t("admin.mitglied_suchen")}
            />
          )}
          <button type="button" onClick={() => setOhneKonto((v) => !v)} className={LINK}>
            {t(ohneKonto ? "admin.mitglied_waehlen" : "admin.ohne_konto")}
          </button>
        </div>
      )}
      {fehler && (
        <p role="alert" className="mt-1 text-sm text-status-dangerText">
          {fehler}
        </p>
      )}
    </div>
  );
}
