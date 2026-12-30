/** Verwaltung : ein Kästchen anlegen oder bearbeiten. */
import { useId, useMemo, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { holePerson } from "../../api/verein";
import { hintergrundKlick, useEscapeSchliessen } from "../../hooks/useEscapeSchliessen";
import { useAusschreiben, useKnotenSpeichern } from "../../hooks/useVerein";
import type { Ausschreibung, Knoten, KnotenArt, KnotenPayload } from "../../types/verein";
import { extractApiErrorMessage } from "../../utils/apiError";
import { baueBaum, mitTiefe, titelVon } from "../../utils/organigramm";
import PersonFeld from "./PersonFeld";

interface Props {
  knoten: Knoten | null;
  parent: string | null;
  alle: Knoten[];
  onClose: () => void;
}

const FELD = "w-full rounded-cid border border-text-tertiary/30 bg-bg-primary px-2 py-1.5 text-sm";
const LABEL = "mb-1 block text-xs font-medium text-text-secondary";
const ARTEN: KnotenArt[] = ["bereich", "amt", "frei"];

const zeilen = (text: string) =>
  text
    .split("\n")
    .map((z) => z.trim())
    .filter(Boolean);

export default function KnotenEditor({ knoten, parent, alle, onClose }: Props) {
  const { t, i18n } = useTranslation(["verein", "common"]);
  const id = useId();
  useEscapeSchliessen(onClose);
  const speichern = useKnotenSpeichern();
  const ausschreiben = useAusschreiben();

  const [art, setArt] = useState<KnotenArt>(knoten?.art ?? "amt");
  const [eltern, setEltern] = useState(knoten ? knoten.parent : parent);
  const [titelDe, setTitelDe] = useState(knoten?.titel_de ?? "");
  const [titelFr, setTitelFr] = useState(knoten?.titel_fr ?? "");
  const [aufgabenDe, setAufgabenDe] = useState((knoten?.aufgaben_de ?? []).join("\n"));
  const [aufgabenFr, setAufgabenFr] = useState((knoten?.aufgaben_fr ?? []).join("\n"));
  const [person, setPerson] = useState(knoten?.person_detail ?? null);
  const [vertretung, setVertretung] = useState(knoten?.vertretung_detail ?? null);
  const [von, setVon] = useState(knoten?.amtszeit_von ?? "");
  const [bis, setBis] = useState(knoten?.amtszeit_bis ?? "");
  const [ausschreibung, setAusschreibung] = useState<Ausschreibung>(
    knoten?.ausschreibung ?? "keine",
  );
  const [frist, setFrist] = useState("");
  const [oeffentlich, setOeffentlich] = useState(false);
  const [fehler, setFehler] = useState("");
  const [gespeichert, setGespeichert] = useState(knoten?.id ?? null);

  // Nicht unter sich selbst oder einen eigenen Zweig einordnen.
  const moeglicheEltern = useMemo(() => {
    const liste = mitTiefe(baueBaum(alle));
    const start = liste.findIndex((e) => e.knoten.id === knoten?.id);
    if (start < 0) return liste;
    let ende = start + 1;
    while (ende < liste.length && liste[ende].tiefe > liste[start].tiefe) ende += 1;
    return [...liste.slice(0, start), ...liste.slice(ende)];
  }, [alle, knoten]);

  const frei = art === "frei";
  const hatGesuch = knoten?.ausschreibung === "gesuch" && knoten.stelle !== null;
  const meldeFehler = (e: unknown) => setFehler(extractApiErrorMessage(e, t("fehler")));

  const nutzlast = (): KnotenPayload => ({
    art,
    parent: eltern,
    titel_de: titelDe.trim(),
    titel_fr: titelFr.trim(),
    aufgaben_de: zeilen(aufgabenDe),
    aufgaben_fr: zeilen(aufgabenFr),
    person: frei ? null : (person?.id ?? null),
    vertretung: frei ? null : (vertretung?.id ?? null),
    amtszeit_von: frei ? null : von || null,
    amtszeit_bis: frei ? null : bis || null,
    ...(frei ? { ausschreibung } : {}),
  });

  function absenden(e: FormEvent) {
    e.preventDefault();
    setFehler("");
    speichern.mutate(
      { id: gespeichert, payload: nutzlast() },
      { onSuccess: onClose, onError: meldeFehler },
    );
  }

  /** Erst speichern : Das Gesuch übernimmt Titel und Aufgaben aus dem Kästchen. */
  async function stelleAusschreiben() {
    setFehler("");
    try {
      const k = await speichern.mutateAsync({ id: gespeichert, payload: nutzlast() });
      setGespeichert(k.id);
      await ausschreiben.mutateAsync({ id: k.id, oeffentlich, frist: frist || null });
      onClose();
    } catch (e) {
      meldeFehler(e);
    }
  }

  async function besetzeMit(membre: string) {
    setFehler("");
    try {
      setPerson(await holePerson({ membre }));
      setArt("amt");
    } catch (e) {
      meldeFehler(e);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/40 p-4"
      {...hintergrundKlick(onClose)}
    >
      <form
        onSubmit={absenden}
        role="dialog"
        aria-modal="true"
        aria-labelledby={`${id}-titel`}
        className="my-4 w-full max-w-2xl space-y-4 rounded-cid-lg bg-bg-primary p-5 shadow-lg"
      >
        <h2 id={`${id}-titel`} className="text-base font-bold text-text-primary">
          {t(knoten ? "admin.bearbeiten_titel" : "admin.neu_titel")}
        </h2>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label htmlFor={`${id}-art`} className={LABEL}>
              {t("admin.art")}
            </label>
            <select
              id={`${id}-art`}
              value={art}
              onChange={(e) => setArt(e.target.value as KnotenArt)}
              className={FELD}
            >
              {ARTEN.map((a) => (
                <option key={a} value={a}>
                  {t(`art.${a}`)}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor={`${id}-eltern`} className={LABEL}>
              {t("admin.unter")}
            </label>
            <select
              id={`${id}-eltern`}
              value={eltern ?? ""}
              onChange={(e) => setEltern(e.target.value || null)}
              className={FELD}
            >
              <option value="">{t("admin.ganz_oben")}</option>
              {moeglicheEltern.map(({ knoten: k, tiefe }) => (
                <option key={k.id} value={k.id}>
                  {`${"– ".repeat(tiefe)}${titelVon(k, i18n.language)}`}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor={`${id}-de`} className={LABEL}>
              {t("admin.titel_de")}
            </label>
            <input
              id={`${id}-de`}
              value={titelDe}
              onChange={(e) => setTitelDe(e.target.value)}
              maxLength={100}
              required
              className={FELD}
            />
          </div>
          <div>
            <label htmlFor={`${id}-fr`} className={LABEL}>
              {t("admin.titel_fr")}
            </label>
            <input
              id={`${id}-fr`}
              value={titelFr}
              onChange={(e) => setTitelFr(e.target.value)}
              maxLength={100}
              className={FELD}
            />
          </div>
          <div>
            <label htmlFor={`${id}-ade`} className={LABEL}>
              {t("admin.aufgaben_de")}
            </label>
            <textarea
              id={`${id}-ade`}
              value={aufgabenDe}
              onChange={(e) => setAufgabenDe(e.target.value)}
              rows={5}
              className={FELD}
            />
          </div>
          <div>
            <label htmlFor={`${id}-afr`} className={LABEL}>
              {t("admin.aufgaben_fr")}
            </label>
            <textarea
              id={`${id}-afr`}
              value={aufgabenFr}
              onChange={(e) => setAufgabenFr(e.target.value)}
              rows={5}
              className={FELD}
            />
          </div>
        </div>
        <p className="text-xs text-text-tertiary">{t("admin.aufgaben_hinweis")}</p>

        {!frei && (
          <>
            <PersonFeld label={t("admin.person")} person={person} onChange={setPerson} />
            <PersonFeld
              label={t("admin.vertretung")}
              person={vertretung}
              onChange={setVertretung}
            />
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor={`${id}-von`} className={LABEL}>
                  {t("admin.amtszeit_von")}
                </label>
                <input
                  id={`${id}-von`}
                  type="date"
                  value={von}
                  onChange={(e) => setVon(e.target.value)}
                  className={FELD}
                />
              </div>
              <div>
                <label htmlFor={`${id}-bis`} className={LABEL}>
                  {t("admin.amtszeit_bis")}
                </label>
                <input
                  id={`${id}-bis`}
                  type="date"
                  value={bis}
                  onChange={(e) => setBis(e.target.value)}
                  className={FELD}
                />
              </div>
            </div>
          </>
        )}

        {frei && (
          <div className="space-y-3 rounded-cid border border-dashed border-ca p-3">
            <div>
              <label htmlFor={`${id}-aus`} className={LABEL}>
                {t("admin.bewerbung")}
              </label>
              <select
                id={`${id}-aus`}
                value={ausschreibung}
                onChange={(e) => setAusschreibung(e.target.value as Ausschreibung)}
                className={FELD}
              >
                <option value="keine">{t("ausschreibung.keine")}</option>
                <option value="initiativ">{t("ausschreibung.initiativ")}</option>
                {hatGesuch && <option value="gesuch">{t("ausschreibung.gesuch")}</option>}
              </select>
            </div>
            {knoten?.stelle_status && (
              <p className="text-sm text-text-secondary">
                {t(`stelle_status.${knoten.stelle_status}`)}
              </p>
            )}
            {(knoten?.angenommen ?? []).map((a) => (
              <button
                key={a.membre}
                type="button"
                onClick={() => void besetzeMit(a.membre)}
                className="rounded-cid border border-ca px-3 py-1.5 text-sm font-medium text-ca hover:bg-cal"
              >
                {t("admin.besetzen_mit", { name: a.name })}
              </button>
            ))}
            {knoten?.stelle_status !== "offen" && (
              <div className="space-y-2 border-t border-text-tertiary/20 pt-3">
                <p className="text-sm font-semibold text-text-primary">
                  {t("admin.ausschreiben_titel")}
                </p>
                <p className="text-xs text-text-secondary">{t("admin.ausschreiben_hinweis")}</p>
                <div className="flex flex-wrap items-end gap-3">
                  <div>
                    <label htmlFor={`${id}-frist`} className={LABEL}>
                      {t("admin.frist")}
                    </label>
                    <input
                      id={`${id}-frist`}
                      type="date"
                      value={frist}
                      onChange={(e) => setFrist(e.target.value)}
                      className={FELD}
                    />
                  </div>
                  <label className="flex items-center gap-2 pb-2 text-sm text-text-primary">
                    <input
                      type="checkbox"
                      checked={oeffentlich}
                      onChange={(e) => setOeffentlich(e.target.checked)}
                      className="accent-ca"
                    />
                    {t("admin.auch_oeffentlich")}
                  </label>
                  <button
                    type="button"
                    disabled={ausschreiben.isPending || speichern.isPending || !titelDe.trim()}
                    onClick={() => void stelleAusschreiben()}
                    className="rounded-cid border border-ca px-3 py-1.5 text-sm font-medium text-ca hover:bg-cal disabled:opacity-50"
                  >
                    {t("admin.ausschreiben")}
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        {fehler && (
          <p role="alert" className="text-sm text-status-dangerText">
            {fehler}
          </p>
        )}
        <div className="flex flex-wrap justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="rounded-cid px-3 py-2 text-sm text-text-secondary"
          >
            {t("admin.abbrechen")}
          </button>
          <button
            type="submit"
            disabled={speichern.isPending || !titelDe.trim()}
            className="rounded-cid bg-ca px-4 py-2 text-sm font-medium text-white hover:bg-cad disabled:opacity-50"
          >
            {t("admin.speichern")}
          </button>
        </div>
      </form>
    </div>
  );
}
