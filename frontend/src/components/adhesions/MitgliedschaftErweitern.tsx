/**
 * „Mitgliedschaft erweitern“ (28.12.2026) : Upgrade auf ein höheres Angebot und Anmeldung weiterer
 * Personen (Kinder, Erwachsene) über das eigene Konto, auch lange nach dem Beitritt.
 *
 * Was möglich ist und was es kostet, kommt vom Server (GET souscriptions/<id>/antraege/). Je nach
 * Angebot prüft erst das Büro, sonst geht es direkt zur Zahlung. Übernommen wird alles erst, wenn
 * die Zahlung bestätigt ist.
 */
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";

import { useAntraege, useAntragStellen, useAntragZurueckziehen } from "../../hooks/useAdhesions";
import {
  BEZIEHUNGEN,
  KIND_BEZIEHUNGEN,
  type CampagneAdhesion,
  type MitgliedschaftsAntrag,
  type OffreAdhesion,
  type PersonAntragPayload,
  type Souscription,
} from "../../types/adhesion";
import { extractApiErrorMessage } from "../../utils/apiError";
import { uebersetzt } from "../../utils/uebersetzung";
import ConfirmDialog from "../ui/ConfirmDialog";
import Akkordeon from "./Akkordeon";
import { alleVorteile } from "./angebotsLogik";
import { formatEuro } from "./familienpreis";
import {
  angebotPasst,
  LEERE_PERSON,
  personVollstaendig,
  type PersonEingabe,
} from "./personenEingabe";
import VorteilSymbol from "./VorteilSymbol";
import { vorteilText } from "./vorteile";

const FELD =
  "w-full rounded-cid border border-text-tertiary/30 bg-bg-primary px-2 py-1.5 text-sm text-text-primary";
const LABEL = "mb-1 block text-xs text-text-secondary";
const KNOPF =
  "rounded-cid bg-ca px-3 py-1.5 text-sm font-semibold text-white hover:bg-cad disabled:opacity-40";
const KNOPF_LEISE =
  "rounded-cid border border-text-tertiary/30 px-3 py-1.5 text-sm text-text-secondary hover:bg-bg-tertiary";

const STATUS_STIL: Record<MitgliedschaftsAntrag["status"], string> = {
  beantragt: "bg-status-warningBg text-status-warningText",
  zahlung_offen: "bg-status-warningBg text-status-warningText",
  abgelehnt: "bg-status-dangerBg text-status-dangerText",
};

export default function MitgliedschaftErweitern({
  souscription,
  campagne,
}: {
  souscription: Souscription;
  campagne: CampagneAdhesion;
}) {
  const { t } = useTranslation("adhesions");
  const daten = useAntraege(souscription.id).data;
  if (!daten) return null;

  const angebot = (id: string) => campagne.offres.find((o) => o.id === id);
  const upgrades = daten.upgrades.flatMap((u) => {
    const offre = angebot(u.offre);
    return offre ? [{ ...u, angebot: offre }] : [];
  });
  const fuerPersonen = daten.personen_angebote.flatMap((id) => angebot(id) ?? []);
  const upgradeOffen = daten.antraege.some((a) => a.art === "upgrade" && a.status !== "abgelehnt");
  if (daten.antraege.length === 0 && upgrades.length === 0 && fuerPersonen.length === 0)
    return null;

  return (
    <Akkordeon id="erweitern" titel={t("erweitern.titel")} hinweis={t("erweitern.hinweis")} offen>
      <div className="space-y-6">
        <OffeneAntraege
          antraege={daten.antraege}
          aufEigenerRechnung={souscription.statut !== "payee"}
        />
        {upgrades.length > 0 && !upgradeOffen && (
          <Upgrades souscriptionId={souscription.id} upgrades={upgrades} />
        )}
        {fuerPersonen.length > 0 && (
          <WeiterePersonen
            souscription={souscription}
            campagne={campagne}
            angebote={fuerPersonen}
          />
        )}
      </div>
    </Akkordeon>
  );
}

function OffeneAntraege({
  antraege,
  aufEigenerRechnung,
}: {
  antraege: MitgliedschaftsAntrag[];
  aufEigenerRechnung: boolean;
}) {
  const { t } = useTranslation("adhesions");
  const zurueckziehen = useAntragZurueckziehen();
  const [zuLoeschen, setZuLoeschen] = useState<MitgliedschaftsAntrag | null>(null);
  if (antraege.length === 0) return null;

  // Eine Rechnung kann mehrere Personen enthalten : ein Knopf je Rechnung.
  const rechnungen = new Map<string, number>();
  for (const a of antraege) {
    if (a.status === "zahlung_offen" && a.cotisation)
      rechnungen.set(a.cotisation, (rechnungen.get(a.cotisation) ?? 0) + Number(a.betrag));
  }

  return (
    <section aria-label={t("erweitern.offen_titel")}>
      <h3 className="text-sm font-bold text-text-primary">{t("erweitern.offen_titel")}</h3>
      <ul className="mt-2 divide-y divide-text-tertiary/10">
        {antraege.map((a) => (
          <li key={a.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm">
            <span className="min-w-0 flex-1 basis-48 text-text-primary">
              {a.art === "upgrade"
                ? t("erweitern.zeile_upgrade", { von: a.von_angebot, nach: a.angebot })
                : t("erweitern.zeile_person", {
                    name: `${a.vorname} ${a.nachname}`,
                    angebot: a.angebot,
                  })}
              {a.status === "abgelehnt" && a.ablehnungsgrund && (
                <span className="block text-xs text-text-secondary">
                  {t("erweitern.grund", { grund: a.ablehnungsgrund })}
                </span>
              )}
            </span>
            <span className="tabular-nums text-text-secondary">{formatEuro(a.betrag)}</span>
            <span
              className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${STATUS_STIL[a.status]}`}
            >
              {t(`erweitern.status_${a.status}`)}
            </span>
            {a.status !== "abgelehnt" && (
              <button
                type="button"
                onClick={() => setZuLoeschen(a)}
                className="text-xs text-text-secondary underline hover:text-text-primary"
              >
                {t("erweitern.zurueckziehen")}
              </button>
            )}
          </li>
        ))}
      </ul>
      {aufEigenerRechnung && rechnungen.size > 0 && (
        <p className="mt-1 text-xs text-text-secondary">{t("erweitern.gemeinsame_rechnung")}</p>
      )}
      {!aufEigenerRechnung &&
        [...rechnungen].map(([id, summe]) => (
          <Link
            key={id}
            to={`/mon-adhesion?paiement=${id}`}
            className={`${KNOPF} mr-2 mt-2 inline-block`}
          >
            {t("erweitern.bezahlen", { betrag: formatEuro(summe) })}
          </Link>
        ))}
      {zurueckziehen.isError && (
        <p role="alert" className="mt-2 text-xs text-status-dangerText">
          {extractApiErrorMessage(zurueckziehen.error, t("erweitern.fehler"))}
        </p>
      )}
      <ConfirmDialog
        open={zuLoeschen !== null}
        title={t("erweitern.zurueckziehen_titel")}
        message={t("erweitern.zurueckziehen_text")}
        danger
        onConfirm={() =>
          zuLoeschen &&
          zurueckziehen.mutate(zuLoeschen.id, { onSettled: () => setZuLoeschen(null) })
        }
        onCancel={() => setZuLoeschen(null)}
      />
    </section>
  );
}

interface UpgradeMitAngebot {
  offre: string;
  aufpreis: string;
  rabatt: string;
  buero_zustimmung: boolean;
  angebot: OffreAdhesion;
}

function Upgrades({
  souscriptionId,
  upgrades,
}: {
  souscriptionId: string;
  upgrades: UpgradeMitAngebot[];
}) {
  const { t } = useTranslation("adhesions");
  const stellen = useAntragStellen(souscriptionId);
  const [gewaehlt, setGewaehlt] = useState<UpgradeMitAngebot | null>(null);

  return (
    <section aria-label={t("erweitern.upgrade_titel")}>
      <h3 className="text-sm font-bold text-text-primary">{t("erweitern.upgrade_titel")}</h3>
      <p className="mt-0.5 text-sm text-text-secondary">{t("erweitern.upgrade_text")}</p>
      <ul className="mt-3 grid gap-3 sm:grid-cols-[repeat(auto-fit,minmax(16rem,1fr))]">
        {upgrades.map((u) => {
          const eigene = u.angebot.avantages.slice().sort((a, b) => a.ordre - b.ordre);
          const vorteile = (eigene.length > 0 ? eigene : alleVorteile(u.angebot)).slice(0, 4);
          const name = uebersetzt(u.angebot, "nom");
          return (
            <li
              key={u.offre}
              className="flex max-w-md flex-col rounded-cid-lg border border-text-tertiary/20 p-4"
            >
              <div className="flex items-baseline justify-between gap-3">
                <span className="font-bold text-text-primary">{name}</span>
                <span className="whitespace-nowrap font-display text-xl font-bold text-text-primary">
                  + {formatEuro(u.aufpreis)}
                </span>
              </div>
              {u.rabatt && (
                <p className="text-xs text-status-successText">{t("erweitern.rabatt_bleibt")}</p>
              )}
              {u.buero_zustimmung && u.angebot.description && (
                <p className="mt-2 text-sm text-text-secondary">
                  {uebersetzt(u.angebot, "description")}
                </p>
              )}
              <ul className="mb-3 mt-2 flex-1 space-y-1 text-sm text-text-secondary">
                {vorteile.map((v) => (
                  <li key={v.ordre} className="flex items-start gap-1.5">
                    <VorteilSymbol name={v.icone} className="mt-0.5 h-4 w-4 shrink-0 text-ca" />
                    {vorteilText(v)}
                  </li>
                ))}
              </ul>
              <button type="button" onClick={() => setGewaehlt(u)} className={KNOPF}>
                {t(
                  u.buero_zustimmung ? "erweitern.upgrade_beantragen" : "erweitern.upgrade_knopf",
                  {
                    name,
                  },
                )}
              </button>
            </li>
          );
        })}
      </ul>
      {stellen.isError && (
        <p role="alert" className="mt-2 text-xs text-status-dangerText">
          {extractApiErrorMessage(stellen.error, t("erweitern.fehler"))}
        </p>
      )}
      <ConfirmDialog
        open={gewaehlt !== null}
        title={t("erweitern.upgrade_frage", {
          name: gewaehlt ? uebersetzt(gewaehlt.angebot, "nom") : "",
        })}
        message={t(
          gewaehlt?.buero_zustimmung
            ? "erweitern.upgrade_ablauf_buero"
            : "erweitern.upgrade_ablauf",
          { betrag: formatEuro(gewaehlt?.aufpreis ?? 0) },
        )}
        onConfirm={() =>
          gewaehlt &&
          stellen.mutate(
            { art: "upgrade", offre: gewaehlt.offre },
            { onSettled: () => setGewaehlt(null) },
          )
        }
        onCancel={() => setGewaehlt(null)}
      />
    </section>
  );
}

function WeiterePersonen({
  souscription,
  campagne,
  angebote,
}: {
  souscription: Souscription;
  campagne: CampagneAdhesion;
  angebote: OffreAdhesion[];
}) {
  const { t } = useTranslation("adhesions");
  const stellen = useAntragStellen(souscription.id);
  const [personen, setPersonen] = useState<PersonEingabe[]>([]);
  const [einwilligung, setEinwilligung] = useState(false);

  const kinderMoeglich = angebote.some((o) => angebotPasst(o, { art: "kind" }, campagne));
  const erwachseneMoeglich = angebote.some((o) =>
    angebotPasst(o, { art: "erwachsener" }, campagne),
  );
  const passende = (p: PersonEingabe) => angebote.filter((o) => angebotPasst(o, p, campagne));
  // Vorauswahl : das einzige passende Angebot, bei Kindern das eine Kinderangebot (mit Altersgrenze).
  const gewaehltes = (p: PersonEingabe) => {
    const liste = passende(p);
    const kinderangebote =
      p.art === "kind" && p.geburtsjahr ? liste.filter((o) => o.condition_age_max != null) : [];
    const vorgabe = [liste, kinderangebote].find((l) => l.length === 1)?.[0];
    return liste.find((o) => o.id === p.offre) ?? vorgabe;
  };

  const hatKinder = personen.some((p) => p.art === "kind");
  const fertig =
    personen.length > 0 &&
    personen.every((p) => personVollstaendig(p) && gewaehltes(p)) &&
    (!hatKinder || einwilligung);
  const summe = personen.reduce((s, p) => s + Number(gewaehltes(p)?.prix_plein ?? 0), 0);
  const mitPruefung = personen.some((p) => gewaehltes(p)?.buero_zustimmung);

  function aendern(i: number, teil: Partial<PersonEingabe>) {
    setPersonen(personen.map((p, n) => (n === i ? { ...p, ...teil } : p)));
  }

  function absenden(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!fertig) return;
    const payload: PersonAntragPayload[] = personen.map((p) => ({
      art: p.art,
      offre: gewaehltes(p)!.id,
      vorname: p.vorname.trim(),
      nachname: p.nachname.trim(),
      beziehung: p.beziehung,
      ...(p.art === "kind"
        ? { geburtsjahr: Number(p.geburtsjahr), einwilligung }
        : { email: p.email.trim() }),
    }));
    stellen.mutate(
      { personen: payload },
      {
        onSuccess: () => {
          setPersonen([]);
          setEinwilligung(false);
        },
      },
    );
  }

  return (
    <section aria-label={t("erweitern.personen_titel")}>
      <h3 className="text-sm font-bold text-text-primary">{t("erweitern.personen_titel")}</h3>
      <p className="mt-0.5 max-w-prose text-sm text-text-secondary">
        {t(erwachseneMoeglich ? "erweitern.personen_text" : "erweitern.personen_text_kinder")}
      </p>
      <form onSubmit={absenden} className="mt-3 space-y-3">
        {personen.map((p, i) => {
          const auswahl = passende(p);
          return (
            <fieldset
              key={i}
              className="grid gap-3 rounded-cid-lg border border-text-tertiary/20 p-3 sm:grid-cols-2"
            >
              <legend className="px-1 text-sm font-semibold text-text-primary">
                {t(`erweitern.art_${p.art}`)}
              </legend>
              <div>
                <label className={LABEL} htmlFor={`neu-vorname-${i}`}>
                  {t("familie.vorname")}
                </label>
                <input
                  id={`neu-vorname-${i}`}
                  className={FELD}
                  maxLength={100}
                  required
                  value={p.vorname}
                  onChange={(e) => aendern(i, { vorname: e.target.value })}
                />
              </div>
              <div>
                <label className={LABEL} htmlFor={`neu-nachname-${i}`}>
                  {t("familie.nachname")}
                </label>
                <input
                  id={`neu-nachname-${i}`}
                  className={FELD}
                  maxLength={100}
                  required
                  value={p.nachname}
                  onChange={(e) => aendern(i, { nachname: e.target.value })}
                />
              </div>
              {p.art === "kind" ? (
                <div>
                  <label className={LABEL} htmlFor={`neu-jahr-${i}`}>
                    {t("familie.geburtsjahr")}
                  </label>
                  <input
                    id={`neu-jahr-${i}`}
                    type="number"
                    className={FELD}
                    required
                    min={campagne.annee - campagne.familie_max_alter_kind}
                    max={campagne.annee}
                    value={p.geburtsjahr}
                    onChange={(e) => aendern(i, { geburtsjahr: e.target.value })}
                  />
                </div>
              ) : (
                <div>
                  <label className={LABEL} htmlFor={`neu-email-${i}`}>
                    {t("familie.email")}
                  </label>
                  <input
                    id={`neu-email-${i}`}
                    type="email"
                    className={FELD}
                    required
                    value={p.email}
                    onChange={(e) => aendern(i, { email: e.target.value })}
                  />
                </div>
              )}
              <div>
                <label className={LABEL} htmlFor={`neu-beziehung-${i}`}>
                  {t("familie.beziehung")}
                </label>
                <select
                  id={`neu-beziehung-${i}`}
                  className={FELD}
                  required
                  value={p.beziehung}
                  onChange={(e) =>
                    aendern(i, { beziehung: e.target.value as PersonEingabe["beziehung"] })
                  }
                >
                  <option value="">{t("familie.beziehung_waehlen")}</option>
                  {(p.art === "kind" ? KIND_BEZIEHUNGEN : BEZIEHUNGEN).map((b) => (
                    <option key={b} value={b}>
                      {t(`familie.beziehung_${b}`)}
                    </option>
                  ))}
                </select>
              </div>
              <div className="sm:col-span-2">
                <label className={LABEL} htmlFor={`neu-angebot-${i}`}>
                  {t("erweitern.angebot")}
                </label>
                <select
                  id={`neu-angebot-${i}`}
                  className={FELD}
                  required
                  value={gewaehltes(p)?.id ?? ""}
                  onChange={(e) => aendern(i, { offre: e.target.value })}
                >
                  <option value="">{t("familie.beziehung_waehlen")}</option>
                  {auswahl.map((o) => (
                    <option key={o.id} value={o.id}>
                      {uebersetzt(o, "nom")} · {formatEuro(o.prix_plein)}
                    </option>
                  ))}
                </select>
                {auswahl.length === 0 && (
                  <p className="mt-1 text-xs text-status-warningText">
                    {t("erweitern.kein_angebot")}
                  </p>
                )}
              </div>
              <button
                type="button"
                onClick={() => setPersonen(personen.filter((_, n) => n !== i))}
                className="justify-self-start text-xs text-status-dangerText hover:underline"
              >
                {t("familie.person_entfernen")}
              </button>
            </fieldset>
          );
        })}

        <div className="flex flex-wrap gap-2">
          {kinderMoeglich && (
            <button
              type="button"
              className={KNOPF_LEISE}
              onClick={() =>
                setPersonen([...personen, { ...LEERE_PERSON, art: "kind", beziehung: "kind" }])
              }
            >
              {t("erweitern.kind_hinzufuegen")}
            </button>
          )}
          {erwachseneMoeglich && (
            <button
              type="button"
              className={KNOPF_LEISE}
              onClick={() => setPersonen([...personen, { ...LEERE_PERSON, art: "erwachsener" }])}
            >
              {t("erweitern.erwachsenen_hinzufuegen")}
            </button>
          )}
        </div>

        {personen.length > 0 && (
          <>
            {hatKinder && (
              <label className="flex max-w-prose items-start gap-2 text-sm text-text-secondary">
                <input
                  type="checkbox"
                  className="mt-1"
                  checked={einwilligung}
                  onChange={(e) => setEinwilligung(e.target.checked)}
                />
                <span>{t("erweitern.einwilligung")}</span>
              </label>
            )}
            <p className="text-sm text-text-secondary">
              {t(
                mitPruefung
                  ? "erweitern.ablauf_buero"
                  : souscription.statut === "payee"
                    ? "erweitern.ablauf_direkt"
                    : "erweitern.ablauf_rechnung",
              )}
            </p>
            <button type="submit" disabled={!fertig || stellen.isPending} className={KNOPF}>
              {t("erweitern.anmelden", { count: personen.length, betrag: formatEuro(summe) })}
            </button>
          </>
        )}
        {stellen.isError && (
          <p role="alert" className="text-xs text-status-dangerText">
            {extractApiErrorMessage(stellen.error, t("erweitern.fehler"))}
          </p>
        )}
      </form>
    </section>
  );
}
