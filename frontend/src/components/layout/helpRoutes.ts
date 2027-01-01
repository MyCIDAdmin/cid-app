/** Pfad-Präfix → Schlüssel in help.json. Längere Präfixe zuerst. */
export const HILFE_ROUTEN: ReadonlyArray<readonly [string, string]> = [
  ["/admin/campagnes-adhesion", "campagnes"],
  ["/admin/einstellungen", "zentral"],
  ["/admin/regionen", "regionen_struktur"],
  ["/admin/justificatifs", "justificatifs"],
  ["/admin/articles-cotisation", "articles"],
  ["/admin/configuration-site", "hero"],
  ["/admin/fan-club-logos", "logos"],
  ["/admin/notifications", "notifications"],
  ["/admin/partner", "partner"],
  ["/admin/boutique", "boutique"],
  ["/admin/events", "events"],
  ["/admin/projets", "projets"],
  ["/admin/albums", "albums"],
  ["/admin/aktivitaet", "aktivitaet"],
  ["/admin/tresor", "tresor"],
  ["/admin/datenschutz", "datenschutz"],
  ["/admin/roles", "roles"],
  ["/admin/quiz", "quiz"],
  ["/einlass", "einlass"],
  ["/cotisations/en-attente", "paiements"],
  ["/cotisations/import", "zahlungen_import"],
  ["/cotisations/relances", "relances"],
  ["/admin/support", "support"],
  ["/admin/organigramm", "organigramm"],
  ["/admin/ueber-uns", "ueber_uns"],
  ["/verein", "verein"],
  ["/admin/zahlungskorrekturen", "zahlungskorrekturen"],
  ["/admin/zahlungsverbindungen", "zahlungsverbindungen"],
  ["/membres/import", "membres_import"],
  ["/membres/zuordnung", "membres_zuordnung"],
  ["/membres", "membres"],
  ["/inscriptions", "inscriptions"],
  ["/kalender", "kalender"],
  ["/reisen", "reisen"],
  ["/support", "support"],
  ["/mon-adhesion", "mitgliedschaft"],
  ["/votes", "vote"],
  ["/wahlen", "wahlen"],
  ["/live", "fanclub"],
  ["/fil", "fil"],
  ["/forum", "forum"],
  ["/chats", "chats"],
  ["/regionen/wettbewerb", "regionen_wettbewerb"],
  ["/regionen/bericht", "regionen_bericht"],
  ["/regionen", "regionen"],
  ["/stats", "stats"],
  ["/admin/finances", "finances"],
];

export function cleHilfe(pathname: string, search = ""): string | null {
  if (pathname === "/cotisations/en-attente" && new URLSearchParams(search).get("tab") === "import")
    return "zahlungen_import";
  if (/^\/projets\/[^/]+\/arbeitsbereich$/.test(pathname)) return "arbeitsbereich";
  const treffer = HILFE_ROUTEN.find(
    ([prefix]) => pathname === prefix || pathname.startsWith(`${prefix}/`),
  );
  return treffer ? treffer[1] : null;
}
