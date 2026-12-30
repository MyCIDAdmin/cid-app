/** Hilfen für das Organigramm : Baum aus der flachen Liste, Sprache, Suche. */

interface Text {
  titel_de: string;
  titel_fr: string;
  aufgaben_de: string[];
  aufgaben_fr: string[];
}

export type Ast<T> = T & { kinder: Ast<T>[] };

/** Unbekannte Eltern (z. B. gelöscht) machen einen Eintrag zur Wurzel, damit nichts verschwindet. */
export function baueBaum<T extends { id: string; parent: string | null }>(liste: T[]): Ast<T>[] {
  const nachId = new Map(liste.map((k) => [k.id, { ...k, kinder: [] as Ast<T>[] } as Ast<T>]));
  const wurzeln: Ast<T>[] = [];
  for (const k of liste) {
    const ast = nachId.get(k.id)!;
    const eltern = k.parent ? nachId.get(k.parent) : undefined;
    (eltern ? eltern.kinder : wurzeln).push(ast);
  }
  return wurzeln;
}

/** Baum als Liste mit Tiefe, Eltern vor Kindern. */
export function mitTiefe<T>(aeste: Ast<T>[], tiefe = 0): { knoten: Ast<T>; tiefe: number }[] {
  return aeste.flatMap((a) => [{ knoten: a, tiefe }, ...mitTiefe(a.kinder, tiefe + 1)]);
}

const istFr = (sprache: string) => sprache.startsWith("fr");

export const titelVon = (k: Pick<Text, "titel_de" | "titel_fr">, sprache: string) =>
  (istFr(sprache) && k.titel_fr) || k.titel_de;

export const aufgabenVon = (k: Text, sprache: string) =>
  istFr(sprache) && k.aufgaben_fr.length > 0 ? k.aufgaben_fr : k.aufgaben_de;

const einfach = (s: string) =>
  s
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();

/** „Wer ist zuständig für …?“ : alle Wörter kommen in Titel, Aufgaben oder Namen vor. */
export function trefferIds(
  liste: (Text & {
    id: string;
    person: { name: string } | null;
    vertretung: { name: string } | null;
  })[],
  suche: string,
): Set<string> | null {
  const woerter = einfach(suche).split(/\s+/).filter(Boolean);
  if (woerter.length === 0) return null;
  return new Set(
    liste
      .filter((k) => {
        const text = einfach(
          [
            k.titel_de,
            k.titel_fr,
            ...k.aufgaben_de,
            ...k.aufgaben_fr,
            k.person?.name ?? "",
            k.vertretung?.name ?? "",
          ].join(" "),
        );
        return woerter.every((w) => text.includes(w));
      })
      .map((k) => k.id),
  );
}

export function initialen(name: string): string {
  const teile = name.trim().split(/\s+/).filter(Boolean);
  const wahl = teile.length > 1 ? [teile[0], teile[teile.length - 1]] : teile;
  return wahl.map((t) => t[0].toUpperCase()).join("");
}
