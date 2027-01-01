/** Wer Zugriff hat : freischalten, ablehnen, entziehen (mit neuem Schlüssel und Code). */
import { useState } from "react";
import { useTranslation } from "react-i18next";

import * as api from "../../api/tresor";
import { schluesselWechseln, useTresorAktion, useZugaenge } from "../../hooks/useTresor";
import { extractApiErrorMessage } from "../../utils/apiError";
import { lokaleSprache } from "../../utils/datum";
import { fuerPerson, neuerCode, passwortWechseln } from "../../utils/tresorKrypto";
import CodeSichern from "./CodeSichern";
import PasswortWaehlen from "./PasswortWaehlen";
import { Dialog, Fehler, HAUPT, KARTE, NEBEN, Pruefzahl } from "./ui";
import type { Offen } from "./Zugangstor";

interface RotationProps {
  offen: Offen;
  ort: string;
  person: api.Zugang | null;
  onNeu: (offen: Offen) => void;
  onClose: () => void;
}

/** `person` entziehen oder (ohne Person) nur Schlüssel und Code erneuern. */
export function RotationDialog({ offen, ort, person, onNeu, onClose }: RotationProps) {
  const { t } = useTranslation("tresor");
  const [code] = useState(neuerCode);
  const [schritt, setSchritt] = useState(person ? 1 : 2);
  const [bekannt, setBekannt] = useState<api.Eintrag[]>([]);
  const wechsel = useTresorAktion(async (codeOrt: string) => {
    if (person) setBekannt(await api.getBekannt(person.id));
    onNeu(await schluesselWechseln(offen.schluessel, code, codeOrt, person?.id ?? null));
  });
  const titel = person
    ? t("zugriff.entziehen_titel", { name: person.name })
    : t("notfall.erneuern");
  return (
    <Dialog titel={titel} onClose={wechsel.isPending ? () => undefined : onClose}>
      {schritt === 1 && (
        <div className="space-y-4">
          <p className="text-sm text-text-secondary">{t("zugriff.entziehen_intro")}</p>
          <div className="flex justify-end gap-2">
            <button type="button" className={NEBEN} onClick={onClose}>
              {t("abbrechen")}
            </button>
            <button type="button" className={HAUPT} onClick={() => setSchritt(2)}>
              {t("weiter")}
            </button>
          </div>
        </div>
      )}
      {schritt === 2 && (
        <CodeSichern
          code={code}
          ortVorgabe={ort}
          laeuft={wechsel.isPending}
          fehler={
            wechsel.error ? extractApiErrorMessage(wechsel.error, t("fehler.allgemein")) : null
          }
          knopf={person ? t("zugriff.entziehen") : t("notfall.erneuern")}
          onFertig={(o) => wechsel.mutate(o, { onSuccess: () => setSchritt(3) })}
        />
      )}
      {schritt === 3 && (
        <div className="space-y-3">
          <p role="status" className="text-sm text-text-primary">
            {t("zugriff.fertig")}
          </p>
          {person && bekannt.length > 0 && (
            <>
              <p className="text-sm font-semibold text-text-primary">
                {t("zugriff.bekannt", { name: person.name })}
              </p>
              <ul className="list-disc pl-5 text-sm text-text-secondary">
                {bekannt.map((e) => (
                  <li key={e.id}>{e.titel}</li>
                ))}
              </ul>
            </>
          )}
          <button type="button" className={HAUPT} onClick={onClose}>
            {t("schliessen")}
          </button>
        </div>
      )}
    </Dialog>
  );
}

interface Props {
  offen: Offen;
  status: api.Status;
  onNeu: (offen: Offen) => void;
}

export default function ZugriffTab({ offen, status, onNeu }: Props) {
  const { t } = useTranslation("tresor");
  const { data = [] } = useZugaenge();
  const [entziehen, setEntziehen] = useState<api.Zugang | null>(null);
  const [pruefe, setPruefe] = useState<api.Zugang | null>(null);
  const [passwort, setPasswort] = useState(false);
  const [falsch, setFalsch] = useState(false);
  const frei = useTresorAktion(async (z: api.Zugang) =>
    api.freischalten(
      z,
      await fuerPerson(offen.schluessel, z.oeffentlicher_schluessel),
      offen.version,
    ),
  );
  const ablehnen = useTresorAktion(api.ablehnen);
  const wechseln = useTresorAktion(async (d: { neu: string; alt: string }) => {
    const z = status.zugang!;
    let privat: string;
    try {
      privat = await passwortWechseln(z.privater_schluessel, d.alt, d.neu);
    } catch (e) {
      setFalsch(true);
      throw e;
    }
    await api.passwortSpeichern({
      oeffentlicher_schluessel: z.oeffentlicher_schluessel,
      privater_schluessel: privat,
    });
  });
  const fehler = frei.error ?? ablehnen.error;
  const aktive = data.filter((z) => z.freigeschaltet && !z.ohne_recht).length;

  return (
    <div className="space-y-4">
      <section className={`${KARTE} space-y-3`}>
        <p className="text-sm text-text-secondary">{t("zugriff.intro")}</p>
        {aktive === 1 && (
          <p className="text-sm font-medium text-status-dangerText">{t("zugriff.allein")}</p>
        )}
        <Fehler text={fehler ? extractApiErrorMessage(fehler, t("fehler.allgemein")) : null} />
        <ul className="divide-y divide-text-tertiary/10">
          {data.map((z) => (
            <li key={z.id} className="flex flex-wrap items-center justify-between gap-2 py-3">
              <div className="min-w-0 text-sm">
                <p className="break-words font-medium text-text-primary">
                  {z.name}
                  {z.ich && ` (${t("zugriff.ich")})`}
                </p>
                <p className="break-words text-xs text-text-tertiary">{z.email}</p>
                <p
                  className={`text-xs ${z.ohne_recht || !z.freigeschaltet ? "text-status-dangerText" : "text-text-secondary"}`}
                >
                  {z.ohne_recht
                    ? t("zugriff.ohne_recht")
                    : z.freigeschaltet
                      ? t("zugriff.seit", {
                          datum: new Date(z.freigeschaltet_am!).toLocaleDateString(lokaleSprache()),
                          name: z.freigeschaltet_von ?? "–",
                        })
                      : t("zugriff.wartet")}
                </p>
                <p className="text-xs text-text-tertiary">
                  {t("zugriff.pruefzahl")} <Pruefzahl schluessel={z.oeffentlicher_schluessel} />
                </p>
              </div>
              <div className="flex flex-wrap gap-2">
                {!z.freigeschaltet && (
                  <>
                    <button type="button" className={NEBEN} onClick={() => ablehnen.mutate(z.id)}>
                      {t("zugriff.ablehnen")}
                    </button>
                    <button type="button" className={HAUPT} onClick={() => setPruefe(z)}>
                      {t("zugriff.freischalten")}
                    </button>
                  </>
                )}
                {z.freigeschaltet && !z.ich && (
                  <button type="button" className={NEBEN} onClick={() => setEntziehen(z)}>
                    {t("zugriff.entziehen")}
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      </section>
      <section className={`${KARTE} space-y-3`}>
        <h2 className="text-sm font-semibold text-text-primary">{t("passwort.titel")}</h2>
        {passwort ? (
          <PasswortWaehlen
            mitAltem
            knopf={t("speichern")}
            laeuft={wechseln.isPending}
            fehler={wechseln.isError ? t(falsch ? "oeffnen.falsch" : "fehler.allgemein") : null}
            onFertig={(neu, alt) => {
              setFalsch(false);
              wechseln.mutate({ neu, alt }, { onSuccess: () => setPasswort(false) });
            }}
          />
        ) : (
          <>
            {wechseln.isSuccess && (
              <p role="status" className="text-sm text-status-successText">
                {t("passwort.gespeichert")}
              </p>
            )}
            <button type="button" className={NEBEN} onClick={() => setPasswort(true)}>
              {t("passwort.aendern")}
            </button>
          </>
        )}
      </section>
      {pruefe && (
        <Dialog titel={t("zugriff.freischalten")} onClose={() => setPruefe(null)}>
          <div className="space-y-4 text-sm text-text-secondary">
            <p>{t("zugriff.vergleichen", { name: pruefe.name })}</p>
            <p className="text-base font-semibold text-text-primary">
              <Pruefzahl schluessel={pruefe.oeffentlicher_schluessel} />
            </p>
            <div className="flex justify-end gap-2">
              <button type="button" className={NEBEN} onClick={() => setPruefe(null)}>
                {t("abbrechen")}
              </button>
              <button
                type="button"
                className={HAUPT}
                onClick={() => {
                  frei.mutate(pruefe);
                  setPruefe(null);
                }}
              >
                {t("zugriff.stimmt")}
              </button>
            </div>
          </div>
        </Dialog>
      )}
      {entziehen && (
        <RotationDialog
          offen={offen}
          ort={status.notfall?.code_ort ?? ""}
          person={entziehen}
          onNeu={onNeu}
          onClose={() => setEntziehen(null)}
        />
      )}
    </div>
  );
}
