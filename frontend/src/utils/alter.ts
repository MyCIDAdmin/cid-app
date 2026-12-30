/** Zugang ab 18 Jahren (Gegenstück zu backend/apps/accounts/alter.py). */
export const MINDESTALTER = 18;

/** Volle Jahre am heutigen Tag ; null bei leerem, künftigem oder unmöglichem Datum. */
export function alterInJahren(iso: string, heute = new Date()): number | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
  if (!m) return null;
  const [jahr, monat, tag] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const vorGeburtstag =
    heute.getMonth() + 1 < monat || (heute.getMonth() + 1 === monat && heute.getDate() < tag);
  const alter = heute.getFullYear() - jahr - (vorGeburtstag ? 1 : 0);
  return alter < 0 || alter > 120 ? null : alter;
}

export function istVolljaehrig(iso: string): boolean {
  return (alterInJahren(iso) ?? 0) >= MINDESTALTER;
}
