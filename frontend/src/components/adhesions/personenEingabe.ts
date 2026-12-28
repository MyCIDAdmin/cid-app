import type { Beziehung, CampagneAdhesion, OffreAdhesion } from "../../types/adhesion";

export interface PersonEingabe {
  art: "kind" | "erwachsener";
  offre: string;
  vorname: string;
  nachname: string;
  geburtsjahr: string;
  email: string;
  beziehung: Beziehung | "";
}

export const LEERE_PERSON: PersonEingabe = {
  art: "kind",
  offre: "",
  vorname: "",
  nachname: "",
  geburtsjahr: "",
  email: "",
  beziehung: "",
};

const VOLLJAEHRIG = 18;

/** Passt das Angebot zur Person ? Ohne (vollständiges) Geburtsjahr zählt nur, ob es überhaupt
 * Kinder in diesem Angebot geben kann. Der Server prüft dasselbe noch einmal. */
export function angebotPasst(
  offre: OffreAdhesion,
  person: Pick<PersonEingabe, "art"> & Partial<PersonEingabe>,
  campagne: CampagneAdhesion,
): boolean {
  const min = offre.condition_age_min ?? 0;
  const max = offre.condition_age_max ?? Infinity;
  if (person.art === "erwachsener") return max >= VOLLJAEHRIG;
  if (!/^\d{4}$/.test(person.geburtsjahr ?? "")) return min <= campagne.familie_max_alter_kind;
  const alter = campagne.annee - Number(person.geburtsjahr);
  return alter >= min && alter <= max;
}

export function personVollstaendig(p: PersonEingabe): boolean {
  return (
    p.vorname.trim() !== "" &&
    p.nachname.trim() !== "" &&
    p.beziehung !== "" &&
    (p.art === "kind" ? /^\d{4}$/.test(p.geburtsjahr) : /\S+@\S+\.\S+/.test(p.email))
  );
}
