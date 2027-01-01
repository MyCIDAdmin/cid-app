/** Ein Eintrag, geöffnet. Jeder Aufruf steht im Protokoll ; entschlüsselt wird nur hier. */
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import * as api from "../../api/tresor";
import { useTresorAktion } from "../../hooks/useTresor";
import { lokaleSprache } from "../../utils/datum";
import { eintragEntschluesseln } from "../../utils/tresorKrypto";
import ConfirmDialog from "../ui/ConfirmDialog";
import EintragFormular from "./EintragFormular";
import { Dialog, Fehler, Kopieren, NEBEN } from "./ui";
import type { Offen } from "./Zugangstor";

const zeit = (iso: string) => new Date(iso).toLocaleString(lokaleSprache());

function Geheim({ name, wert, verdeckt }: { name: string; wert?: string; verdeckt?: boolean }) {
  const { t } = useTranslation("tresor");
  const [sichtbar, setSichtbar] = useState(!verdeckt);
  if (!wert) return null;
  return (
    <div className="border-t border-text-tertiary/10 py-2">
      <dt className="text-xs text-text-secondary">{name}</dt>
      <dd className="flex flex-wrap items-center justify-between gap-2">
        <span
          className={`min-w-0 whitespace-pre-wrap text-sm text-text-primary [overflow-wrap:anywhere] ${verdeckt ? "font-mono" : ""}`}
        >
          {sichtbar ? wert : "••••••••••••"}
        </span>
        <span className="flex gap-2">
          {verdeckt && (
            <button type="button" className={NEBEN} onClick={() => setSichtbar(!sichtbar)}>
              {t(sichtbar ? "verbergen" : "anzeigen")}
            </button>
          )}
          <Kopieren wert={wert} label={t("kopieren")} />
        </span>
      </dd>
    </div>
  );
}

interface Props {
  id: string;
  offen: Offen;
  onClose: () => void;
}

export default function EintragAnsicht({ id, offen, onClose }: Props) {
  const { t } = useTranslation("tresor");
  const [daten, setDaten] = useState<{
    eintrag: api.EintragMitInhalt;
    inhalt: api.Inhalt;
  } | null>(null);
  const [fassungen, setFassungen] = useState<(api.Fassung & { klar: api.Inhalt })[] | null>(null);
  const [fehler, setFehler] = useState(false);
  const [aendern, setAendern] = useState(false);
  const [loeschen, setLoeschen] = useState(false);
  const entfernen = useTresorAktion(api.eintragLoeschen);

  useEffect(() => {
    let da = true;
    api
      .getEintrag(id)
      .then(async (eintrag) => {
        const inhalt = await eintragEntschluesseln<api.Inhalt>(
          offen.schluessel,
          id,
          eintrag.inhalt,
        );
        if (da) setDaten({ eintrag, inhalt });
      })
      .catch(() => da && setFehler(true));
    return () => {
      da = false;
    };
  }, [id, offen]);

  if (aendern && daten)
    return (
      <EintragFormular
        offen={offen}
        vorhanden={daten}
        onClose={() => setAendern(false)}
        onGespeichert={onClose}
      />
    );
  const i = daten?.inhalt;
  const leer = i && Object.keys(i).length === 0;
  return (
    <Dialog titel={daten?.eintrag.titel ?? "…"} onClose={onClose}>
      <Fehler text={fehler || entfernen.isError ? t("fehler.allgemein") : null} />
      {leer && <p className="text-sm text-text-secondary">{t("ansicht.leer")}</p>}
      {i && (
        <dl>
          <Geheim name={t("feld.benutzername")} wert={i.benutzername} />
          <Geheim name={t("feld.passwort")} wert={i.passwort} verdeckt />
          <Geheim name={t("feld.adresse")} wert={i.adresse} />
          <Geheim name={t("feld.codes")} wert={i.codes} verdeckt />
          <Geheim name={t("feld.notizen")} wert={i.notizen} />
        </dl>
      )}
      {fassungen && (
        <section className="mt-3 rounded-cid bg-bg-tertiary p-3">
          <h3 className="text-sm font-semibold text-text-primary">{t("ansicht.verlauf")}</h3>
          {fassungen.length === 0 && (
            <p className="text-sm text-text-secondary">{t("ansicht.kein_verlauf")}</p>
          )}
          {fassungen.map((f) => (
            <dl key={f.id} className="mt-2">
              <p className="text-xs text-text-tertiary">
                {t("ansicht.bis", { zeit: zeit(f.bis), name: f.ersetzt_von ?? "–" })}
              </p>
              <Geheim name={t("feld.benutzername")} wert={f.klar.benutzername} />
              <Geheim name={t("feld.passwort")} wert={f.klar.passwort} verdeckt />
              <Geheim name={t("feld.codes")} wert={f.klar.codes} verdeckt />
            </dl>
          ))}
        </section>
      )}
      <div className="mt-4 flex flex-wrap justify-end gap-2">
        {daten && (
          <>
            <button type="button" className={NEBEN} onClick={() => setLoeschen(true)}>
              {t("loeschen")}
            </button>
            {!fassungen && (
              <button
                type="button"
                className={NEBEN}
                onClick={async () => {
                  try {
                    const liste = await api.getVerlauf(id);
                    const alle = await Promise.all(
                      liste.map(async (f) => ({
                        ...f,
                        klar: await eintragEntschluesseln<api.Inhalt>(
                          offen.schluessel,
                          id,
                          f.inhalt,
                        ),
                      })),
                    );
                    setFassungen(alle.filter((f) => Object.keys(f.klar).length > 0));
                  } catch {
                    setFehler(true);
                  }
                }}
              >
                {t("ansicht.verlauf")}
              </button>
            )}
            <button type="button" className={NEBEN} onClick={() => setAendern(true)}>
              {t("aendern")}
            </button>
          </>
        )}
        <button type="button" className={NEBEN} onClick={onClose}>
          {t("schliessen")}
        </button>
      </div>
      <ConfirmDialog
        open={loeschen}
        danger
        title={t("loeschen")}
        message={t("ansicht.loeschen_frage")}
        confirmLabel={t("loeschen")}
        onCancel={() => setLoeschen(false)}
        onConfirm={() => {
          setLoeschen(false);
          entfernen.mutate(id, { onSuccess: onClose });
        }}
      />
    </Dialog>
  );
}
