/** Alles vor dem offenen Tresor : einrichten, Zugriff beantragen, öffnen, wiederherstellen. */
import { IconLock } from "@tabler/icons-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import * as api from "../../api/tresor";
import { useTresorAktion } from "../../hooks/useTresor";
import { extractApiErrorMessage } from "../../utils/apiError";
import * as krypto from "../../utils/tresorKrypto";
import CodeSichern from "./CodeSichern";
import PasswortWaehlen from "./PasswortWaehlen";
import { FELD, Fehler, HAUPT, KARTE, LABEL, NEBEN, Pruefzahl } from "./ui";

export interface Offen {
  schluessel: CryptoKey;
  version: number;
}
interface Props {
  status: api.Status;
  onOffen: (offen: Offen) => void;
}

function Einrichten({ onOffen }: Props) {
  const { t } = useTranslation("tresor");
  const [passwort, setPasswort] = useState<string | null>(null);
  const [code] = useState(krypto.neuerCode);
  const speichern = useTresorAktion(async (code_ort: string) => {
    const k = await krypto.neuerTresorschluessel();
    const paar = await krypto.neuesSchluesselpaar(passwort!);
    await api.einrichten({
      ...paar,
      ...(await krypto.mitCodeVerpacken(k, code)),
      code_ort,
      tresor_schluessel: await krypto.fuerPerson(k, paar.oeffentlicher_schluessel),
    });
    onOffen({ schluessel: k, version: 1 });
  });
  return (
    <section className={`${KARTE} space-y-4`}>
      <h2 className="text-base font-semibold text-text-primary">
        {t(passwort ? "einrichten.schritt2" : "einrichten.schritt1")}
      </h2>
      {passwort ? (
        <CodeSichern
          code={code}
          laeuft={speichern.isPending}
          fehler={
            speichern.error ? extractApiErrorMessage(speichern.error, t("fehler.allgemein")) : null
          }
          knopf={t("einrichten.fertig")}
          onFertig={speichern.mutate}
        />
      ) : (
        <>
          <p className="text-sm text-text-secondary">{t("einrichten.intro")}</p>
          <PasswortWaehlen knopf={t("weiter")} onFertig={setPasswort} />
        </>
      )}
    </section>
  );
}

function Beantragen({ wartet, schluessel }: { wartet: boolean; schluessel?: string }) {
  const { t } = useTranslation("tresor");
  const antrag = useTresorAktion(async (passwort: string) =>
    api.beantragen(await krypto.neuesSchluesselpaar(passwort)),
  );
  const [neu, setNeu] = useState(false);
  if (wartet && !neu)
    return (
      <div className="space-y-3">
        <p className="text-sm text-text-secondary">{t("antrag.wartet")}</p>
        <p className="text-sm text-text-primary">
          {t("zugriff.meine")} <Pruefzahl schluessel={schluessel!} />
        </p>
        <button type="button" className={NEBEN} onClick={() => setNeu(true)}>
          {t("antrag.neu")}
        </button>
      </div>
    );
  return (
    <div className="space-y-3">
      <p className="text-sm text-text-secondary">{t("antrag.intro")}</p>
      <PasswortWaehlen
        knopf={t("antrag.senden")}
        laeuft={antrag.isPending}
        fehler={antrag.error ? extractApiErrorMessage(antrag.error, t("fehler.allgemein")) : null}
        onFertig={(p) => antrag.mutate(p, { onSuccess: () => setNeu(false) })}
      />
    </div>
  );
}

function MitCode({ onOffen }: { onOffen: (offen: Offen) => void }) {
  const { t } = useTranslation("tresor");
  const [code, setCode] = useState("");
  const [geprueft, setGeprueft] = useState<Offen | null>(null);
  const pruefen = useTresorAktion(async () => {
    const r = await api.codeNachweisen(await krypto.nachweis(code));
    setGeprueft({
      schluessel: await krypto.mitCodeOeffnen(r.notfall_schluessel, code),
      version: r.version,
    });
  });
  const fertig = useTresorAktion(async (passwort: string) => {
    const paar = await krypto.neuesSchluesselpaar(passwort);
    await api.wiederherstellen({
      ...paar,
      nachweis: await krypto.nachweis(code),
      tresor_schluessel: await krypto.fuerPerson(
        geprueft!.schluessel,
        paar.oeffentlicher_schluessel,
      ),
      version: geprueft!.version,
    });
    onOffen(geprueft!);
  });
  const text = (e: unknown) => (e ? extractApiErrorMessage(e, t("fehler.allgemein")) : null);
  if (geprueft)
    return (
      <div className="space-y-3">
        <p className="text-sm text-text-secondary">{t("wiederherstellen.passwort")}</p>
        <PasswortWaehlen
          knopf={t("wiederherstellen.fertig")}
          laeuft={fertig.isPending}
          fehler={text(fertig.error)}
          onFertig={(p) => fertig.mutate(p)}
        />
      </div>
    );
  return (
    <form
      className="max-w-md space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        pruefen.mutate(undefined);
      }}
    >
      <p className="text-sm text-text-secondary">{t("wiederherstellen.intro")}</p>
      <label className={LABEL}>
        {t("wiederherstellen.code")}
        <input
          required
          autoComplete="off"
          spellCheck={false}
          value={code}
          onChange={(e) => setCode(e.target.value)}
          className={`${FELD} font-mono`}
        />
      </label>
      <Fehler text={text(pruefen.error)} />
      <button
        type="submit"
        disabled={!krypto.codeVollstaendig(code) || pruefen.isPending}
        className={HAUPT}
      >
        {t("wiederherstellen.pruefen")}
      </button>
    </form>
  );
}

function Oeffnen({ status, onOffen }: Props) {
  const { t } = useTranslation("tresor");
  const [passwort, setPasswort] = useState("");
  const [falsch, setFalsch] = useState(false);
  const [laeuft, setLaeuft] = useState(false);
  const z = status.zugang!;
  return (
    <form
      className="max-w-md space-y-3"
      onSubmit={async (e) => {
        e.preventDefault();
        setLaeuft(true);
        setFalsch(false);
        try {
          onOffen({
            schluessel: await krypto.oeffnen(z.privater_schluessel, z.tresor_schluessel, passwort),
            version: status.version,
          });
        } catch {
          setFalsch(true);
          setLaeuft(false);
        }
      }}
    >
      <label className={LABEL}>
        {t("oeffnen.passwort")}
        <input
          type="password"
          required
          autoFocus
          autoComplete="current-password"
          value={passwort}
          onChange={(e) => setPasswort(e.target.value)}
          className={FELD}
        />
      </label>
      <Fehler text={falsch ? t("oeffnen.falsch") : null} />
      <button type="submit" disabled={laeuft} className={HAUPT}>
        {laeuft ? t("laeuft") : t("oeffnen.knopf")}
      </button>
    </form>
  );
}

export default function Zugangstor({ status, onOffen }: Props) {
  const { t } = useTranslation("tresor");
  const [weg, setWeg] = useState<"standard" | "antrag" | "code">("standard");
  if (!status.eingerichtet) return <Einrichten status={status} onOffen={onOffen} />;
  const frei = status.zugang?.freigeschaltet ?? false;
  return (
    <section className={`${KARTE} space-y-4`}>
      <h2 className="flex items-center gap-2 text-base font-semibold text-text-primary">
        <IconLock size={18} /> {t(frei ? "oeffnen.titel" : "antrag.titel")}
      </h2>
      {weg === "code" ? (
        <MitCode onOffen={onOffen} />
      ) : weg === "antrag" || !frei ? (
        <Beantragen
          wartet={status.zugang !== null && !frei}
          schluessel={status.zugang?.oeffentlicher_schluessel}
        />
      ) : (
        <Oeffnen status={status} onOffen={onOffen} />
      )}
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
        {weg !== "standard" && (
          <button type="button" className="text-ca underline" onClick={() => setWeg("standard")}>
            {t("zurueck")}
          </button>
        )}
        {weg === "standard" && frei && (
          <button type="button" className="text-ca underline" onClick={() => setWeg("antrag")}>
            {t("oeffnen.vergessen")}
          </button>
        )}
        {weg !== "code" && (
          <button type="button" className="text-ca underline" onClick={() => setWeg("code")}>
            {t("wiederherstellen.link")}
          </button>
        )}
      </div>
    </section>
  );
}
