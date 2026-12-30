/**
 * Das Organigramm als Baum. Solange es nur ein oberstes Kästchen gibt, steht es mittig ; darunter
 * die Bereiche als Spalten, tiefere Ebenen eingerückt. So passt der Baum ohne seitliches Scrollen
 * auf jede Breite, auf dem Handy stehen die Spalten untereinander.
 */
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { IconChevronDown, IconChevronRight } from "@tabler/icons-react";

import type { OrgaKnoten } from "../../types/verein";
import { aufgabenVon, titelVon, type Ast } from "../../utils/organigramm";
import PersonBild from "./PersonBild";

interface Props {
  baum: Ast<OrgaKnoten>[];
  /** Kästchen, die zur Suche passen ; null = keine Suche. */
  treffer: Set<string> | null;
  onOeffnen: (id: string) => void;
}

const LINIE = "border-text-tertiary/40";
const AUFGABEN_IM_KASTEN = 3;

function Kasten({ k, treffer, onOeffnen }: { k: Ast<OrgaKnoten> } & Omit<Props, "baum">) {
  const { t, i18n } = useTranslation("verein");
  const frei = k.art === "frei";
  const aufgaben = aufgabenVon(k, i18n.language);
  const rest = aufgaben.length - AUFGABEN_IM_KASTEN;
  const passt = treffer === null || treffer.has(k.id);
  const farbe = frei
    ? "border-dashed border-ca bg-bg-primary"
    : k.art === "bereich"
      ? "border-ca/30 bg-cal"
      : "border-text-tertiary/25 bg-bg-primary";
  return (
    <button
      type="button"
      onClick={() => onOeffnen(k.id)}
      className={`block w-full rounded-cid-lg border p-3 text-left shadow-sm transition hover:border-ca hover:shadow focus-visible:outline focus-visible:outline-2 focus-visible:outline-ca ${farbe} ${
        passt ? "" : "opacity-35"
      } ${treffer !== null && passt ? "ring-2 ring-ca" : ""}`}
    >
      <span className="flex items-center gap-3">
        {(k.art !== "bereich" || k.besetzt) && (
          <PersonBild name={k.person?.name} foto={k.person?.foto} frei={frei} />
        )}
        <span className="min-w-0 flex-1">
          <span className="block break-words text-sm font-bold text-text-primary">
            {titelVon(k, i18n.language)}
          </span>
          {k.person && (
            <span className="block break-words text-sm text-text-secondary">{k.person.name}</span>
          )}
          {frei && (
            <span className="block text-xs font-semibold text-ca">
              {k.stelle
                ? t("kasten.ausgeschrieben")
                : k.ausschreibung === "initiativ"
                  ? t("kasten.initiativ")
                  : t("kasten.frei")}
            </span>
          )}
          {k.art === "amt" && !k.besetzt && (
            <span className="block text-xs text-text-tertiary">{t("kasten.unbesetzt")}</span>
          )}
        </span>
      </span>
      {aufgaben.length > 0 && (
        <span className="mt-2 block space-y-0.5 text-xs text-text-secondary">
          {aufgaben.slice(0, AUFGABEN_IM_KASTEN).map((a, i) => (
            <span key={i} className="flex gap-1.5">
              <span aria-hidden="true">•</span>
              <span className="min-w-0 break-words">{a}</span>
            </span>
          ))}
          {rest > 0 && (
            <span className="block font-medium text-ca">
              {t("kasten.weitere_aufgaben", { count: rest })}
            </span>
          )}
        </span>
      )}
    </button>
  );
}

function AstListe({ k, ...rest }: { k: Ast<OrgaKnoten> } & Omit<Props, "baum">) {
  const { t, i18n } = useTranslation("verein");
  const [offen, setOffen] = useState(true);
  // Während der Suche bleibt nichts verborgen.
  const zeigen = offen || rest.treffer !== null;
  return (
    <li>
      <Kasten k={k} {...rest} />
      {k.kinder.length > 0 && (
        <>
          <button
            type="button"
            onClick={() => setOffen((v) => !v)}
            aria-expanded={zeigen}
            aria-label={t(zeigen ? "baum.zuklappen" : "baum.aufklappen", {
              titel: titelVon(k, i18n.language),
            })}
            className="ml-2 mt-1 flex items-center gap-1 rounded px-1 py-1 text-xs text-text-tertiary hover:text-ca"
          >
            {zeigen ? <IconChevronDown size={14} /> : <IconChevronRight size={14} />}
            {t("baum.darunter", { count: k.kinder.length })}
          </button>
          {zeigen && (
            <ul className={`ml-3 space-y-3 border-l-2 pl-3 pt-1 ${LINIE}`}>
              {k.kinder.map((kind) => (
                <AstListe key={kind.id} k={kind} {...rest} />
              ))}
            </ul>
          )}
        </>
      )}
    </li>
  );
}

export default function OrganigrammBaum({ baum, treffer, onOeffnen }: Props) {
  const kopf: Ast<OrgaKnoten>[] = [];
  let ebene = baum;
  while (ebene.length === 1) {
    kopf.push(ebene[0]);
    ebene = ebene[0].kinder;
  }
  const strich = <div aria-hidden="true" className={`mx-auto h-5 w-0 border-l-2 ${LINIE}`} />;
  return (
    <div>
      {kopf.map((k, i) => (
        <div key={k.id}>
          {i > 0 && strich}
          <div className="mx-auto max-w-sm">
            <Kasten k={k} treffer={treffer} onOeffnen={onOeffnen} />
          </div>
        </div>
      ))}
      {ebene.length > 0 && (
        <>
          {kopf.length > 0 && strich}
          <ul
            className={`grid items-start gap-4 pt-4 sm:grid-cols-2 ${
              ebene.length > 2 ? "lg:grid-cols-3" : ""
            } ${ebene.length > 3 ? "2xl:grid-cols-4" : ""} ${
              kopf.length > 0 ? `border-t-2 ${LINIE}` : ""
            }`}
          >
            {ebene.map((k) => (
              <AstListe key={k.id} k={k} treffer={treffer} onOeffnen={onOeffnen} />
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
