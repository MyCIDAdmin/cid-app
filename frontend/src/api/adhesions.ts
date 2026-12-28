/**
 * Client API — module adhesions (TDD §2.4, backend/apps/adhesions/views.py).
 */
import { apiClient } from "./client";
import type { CursorPage } from "../types/membre";
import type {
  AntraegeUebersicht,
  AntragBuero,
  AntragPayload,
  CampagneAdhesion,
  CampagneCreatePayload,
  Einladung,
  MeineKarte,
  ErwachsenerPayload,
  FamilienberichtZeile,
  FamilienpaketeUebersicht,
  JustificatifRabais,
  OffreAdhesion,
  OffreCreatePayload,
  RabaisCreatePayload,
  RabaisOffre,
  Souscription,
  SouscrireEspecesPayload,
  SouscrirePayload,
  VorjahrFamilie,
  ValiderJustificatifPayload,
} from "../types/adhesion";

/** Campagne publiée en cours (mockup #pg-mon-adhesion) — 404 si aucune. */
export async function getCampagneActive(): Promise<CampagneAdhesion> {
  const { data } = await apiClient.get<CampagneAdhesion>("/adhesions/campagnes/active/");
  return data;
}

/**
 * Catalogue des campagnes — lecture ouverte à tout authentifié
 * (CataloguePermission) : utilisé à la fois par la page admin (liste
 * complète, tous statuts) et par la page membre (résoudre les noms de
 * campagne/offre de son historique, cf. MonAdhesionPage).
 */
export async function listCampagnes(): Promise<CursorPage<CampagneAdhesion>> {
  const { data } = await apiClient.get<CursorPage<CampagneAdhesion>>("/adhesions/campagnes/");
  return data;
}

export async function creerCampagne(payload: CampagneCreatePayload): Promise<CampagneAdhesion> {
  const { data } = await apiClient.post<CampagneAdhesion>("/adhesions/campagnes/", payload);
  return data;
}

export async function publierCampagne(id: string): Promise<CampagneAdhesion> {
  const { data } = await apiClient.post<CampagneAdhesion>(`/adhesions/campagnes/${id}/publier/`);
  return data;
}

export async function cloturerCampagne(id: string): Promise<CampagneAdhesion> {
  const { data } = await apiClient.post<CampagneAdhesion>(`/adhesions/campagnes/${id}/cloturer/`);
  return data;
}

/**
 * Gestion des offres/rabais d'une campagne — demande utilisateur du 2026-09-16 ("tool" frontend
 * analogue au Django Admin, périmètre étendu par rapport à la version initiale d'AdminCampagnesPage
 * qui renvoyait à Django Admin pour ceci). Le backend expose déjà ce CRUD complet depuis AHM-19
 * (OffreAdhesionViewSet/RabaisOffreViewSet) : seule l'UI manquait.
 */
export async function creerOffre(payload: OffreCreatePayload): Promise<OffreAdhesion> {
  const { data } = await apiClient.post<OffreAdhesion>("/adhesions/offres/", payload);
  return data;
}

export async function modifierOffre(
  id: string,
  payload: Partial<OffreCreatePayload>,
): Promise<OffreAdhesion> {
  const { data } = await apiClient.patch<OffreAdhesion>(`/adhesions/offres/${id}/`, payload);
  return data;
}

export async function supprimerOffre(id: string): Promise<void> {
  await apiClient.delete(`/adhesions/offres/${id}/`);
}

/**
 * Upload/remplacement de l'icône d'une offre (retour utilisateur du 2026-09-29, "Icons für
 * jede Angebotskachel hochladen") — même principe que televerserImageProduit (boutique.ts) :
 * PATCH multipart sur la ressource existante, seul le champ fichier est envoyé.
 */
export async function televerserIconeOffre(id: string, fichier: File): Promise<OffreAdhesion> {
  const formData = new FormData();
  formData.append("icone", fichier);
  const { data } = await apiClient.patch<OffreAdhesion>(`/adhesions/offres/${id}/`, formData);
  return data;
}

export async function creerRabais(payload: RabaisCreatePayload): Promise<RabaisOffre> {
  const { data } = await apiClient.post<RabaisOffre>("/adhesions/rabais/", payload);
  return data;
}

export async function modifierRabais(
  id: string,
  payload: Partial<RabaisCreatePayload>,
): Promise<RabaisOffre> {
  const { data } = await apiClient.patch<RabaisOffre>(`/adhesions/rabais/${id}/`, payload);
  return data;
}

export async function supprimerRabais(id: string): Promise<void> {
  await apiClient.delete(`/adhesions/rabais/${id}/`);
}

/**
 * Stornieren/zurückziehen (demande utilisateur du 2026-09-16) — POST
 * /adhesions/souscriptions/{id}/annuler/ : le membre propriétaire (souscription non payée) ou
 * RH+/Bureau Admin (voir SouscriptionViewSet.annuler côté backend, qui recalcule lui-même les
 * statuts autorisés — jamais fait confiance au frontend, CLAUDE.md §8).
 */
export async function annulerSouscription(id: string): Promise<Souscription> {
  const { data } = await apiClient.post<Souscription>(`/adhesions/souscriptions/${id}/annuler/`);
  return data;
}

export async function souscrire(payload: SouscrirePayload): Promise<Souscription> {
  const { data } = await apiClient.post<Souscription>(
    "/adhesions/souscriptions/souscrire/",
    payload,
  );
  return data;
}

/**
 * Souscription + paiement immédiat en espèces pour le compte d'un autre membre (ajouté le
 * 2026-09-21, F-015) — voir SouscriptionViewSet.souscrire_especes côté backend.
 */
export async function souscrireEspeces(payload: SouscrireEspecesPayload): Promise<Souscription> {
  const { data } = await apiClient.post<Souscription>(
    "/adhesions/souscriptions/souscrire-especes/",
    payload,
  );
  return data;
}

export async function listMesSouscriptions(): Promise<CursorPage<Souscription>> {
  const { data } = await apiClient.get<CursorPage<Souscription>>(
    "/adhesions/souscriptions/mes-souscriptions/",
  );
  return data;
}

/**
 * POST /adhesions/justificatifs/ (multipart, AHM-20) — upload initial ou remplacement (le
 * backend remplace le fichier sur le même enregistrement tant que le justificatif existant
 * est encore "en_attente" — voir JustificatifRabaisViewSet.create côté API). Réutilisée telle
 * quelle par AdminJustificatifsPage pour l'upload RH+ "pour le compte d'un membre" (demande
 * utilisateur du 2026-09-16) : aucune vérification de propriétaire côté frontend, c'est le
 * backend qui autorise ou non selon le rôle de l'appelant.
 */
export async function uploaderJustificatif(
  souscriptionId: string,
  fichier: File,
): Promise<JustificatifRabais> {
  const formData = new FormData();
  formData.append("souscription", souscriptionId);
  formData.append("fichier", fichier);
  const { data } = await apiClient.post<JustificatifRabais>("/adhesions/justificatifs/", formData, {
    headers: { "Content-Type": "multipart/form-data" },
  });
  return data;
}

/**
 * File de validation RH+ (AHM-20, RICEFW R-ADH-05) — réutilise GET /adhesions/souscriptions/
 * (déjà scopé RH+ voit tout par SouscriptionPermission) plutôt que GET /adhesions/justificatifs/
 * : la souscription nichée porte membre/offre/rabais/campagne, nécessaires pour un affichage
 * utile de la file — JustificatifRabaisSerializer seul (id/statut/dates) ne suffirait pas.
 * Inclut aussi les souscriptions dont le justificatif n'a pas encore été uploadé (justificatif
 * null) : file d'attente au sens large, pas uniquement les fichiers déjà soumis.
 */
export async function listSouscriptionsEnAttenteJustificatif(): Promise<CursorPage<Souscription>> {
  const { data } = await apiClient.get<CursorPage<Souscription>>("/adhesions/souscriptions/", {
    params: { statut: "en_attente_justificatif" },
  });
  return data;
}

/** GET /adhesions/justificatifs/{id}/telecharger/ — URL MinIO pré-signée, TTL 15 min. */
export async function telechargerJustificatif(
  id: string,
): Promise<{ url: string; expires_in: number }> {
  const { data } = await apiClient.get<{ url: string; expires_in: number }>(
    `/adhesions/justificatifs/${id}/telecharger/`,
  );
  return data;
}

/** POST /adhesions/justificatifs/{id}/valider/ — RH+, motif obligatoire en cas de rejet. */
export async function validerJustificatif(
  id: string,
  payload: ValiderJustificatifPayload,
): Promise<JustificatifRabais> {
  const { data } = await apiClient.post<JustificatifRabais>(
    `/adhesions/justificatifs/${id}/valider/`,
    payload,
  );
  return data;
}

/** Historique du module "Nachweise" (point 6, 2026-10-06) : toutes les souscriptions avec un
 * justificatif déposé, quel que soit son statut. */
export async function listSouscriptionsAvecJustificatif(): Promise<CursorPage<Souscription>> {
  const { data } = await apiClient.get<CursorPage<Souscription>>("/adhesions/souscriptions/", {
    params: { avec_justificatif: true },
  });
  return data;
}

/** PATCH /adhesions/campagnes/{id}/ — Frist für Bestandsmitglieder (point 3, 2026-10-06). */
export async function modifierFristCampagne(
  id: string,
  date_limite_renouvellement: string | null,
): Promise<CampagneAdhesion> {
  const { data } = await apiClient.patch<CampagneAdhesion>(`/adhesions/campagnes/${id}/`, {
    date_limite_renouvellement,
  });
  return data;
}

/** PATCH /adhesions/campagnes/{id}/ — Höchstalter eines Kindes im Familienpaket (je Kampagne). */
export async function modifierAlterKind(id: string, alter: number): Promise<CampagneAdhesion> {
  const { data } = await apiClient.patch<CampagneAdhesion>(`/adhesions/campagnes/${id}/`, {
    familie_max_alter_kind: alter,
  });
  return data;
}

export async function kindLoeschen(souscriptionId: string, kindId: string): Promise<void> {
  await apiClient.delete(`/adhesions/souscriptions/${souscriptionId}/kinder/${kindId}/`);
}

/** Name/E-Mail einer weiteren erwachsenen Person korrigieren (nur bis zur Annahme). */
export async function erwachsenerAendern(
  souscriptionId: string,
  erwachsenerId: string,
  payload: Partial<Pick<ErwachsenerPayload, "vorname" | "nachname" | "email">>,
): Promise<void> {
  await apiClient.patch(
    `/adhesions/souscriptions/${souscriptionId}/erwachsene/${erwachsenerId}/`,
    payload,
  );
}

export async function einladungErneutSenden(
  souscriptionId: string,
  erwachsenerId: string,
): Promise<void> {
  await apiClient.post(
    `/adhesions/souscriptions/${souscriptionId}/erwachsene/${erwachsenerId}/einladung/`,
  );
}

/** Büro : einer Person ein anderes Angebot zuweisen (Preise bleiben wie bezahlt). */
export async function personAngebotZuweisen(
  typ: "kind" | "erwachsener",
  id: string,
  angebot: string,
): Promise<void> {
  await apiClient.patch(`/adhesions/familienpakete/personen/${typ}/${id}/`, { angebot });
}

export async function getEinladung(token: string): Promise<Einladung> {
  const { data } = await apiClient.get<Einladung>(`/adhesions/einladungen/${token}/`);
  return data;
}

export async function einladungAnnehmen(token: string): Promise<Einladung> {
  const { data } = await apiClient.post<Einladung>(`/adhesions/einladungen/${token}/annehmen/`);
  return data;
}

export async function einladungAblehnen(token: string): Promise<Einladung> {
  const { data } = await apiClient.post<Einladung>(`/adhesions/einladungen/${token}/ablehnen/`);
  return data;
}

/** Kennung und QR der eigenen Mitgliedskarte (wird beim ersten Aufruf angelegt). */
export async function getMeineKarte(): Promise<MeineKarte> {
  const { data } = await apiClient.get<MeineKarte>("/adhesions/karte/mein/");
  return data;
}

export async function listMeineEinladungen(): Promise<Einladung[]> {
  const { data } = await apiClient.get<Einladung[]>("/adhesions/meine-einladungen/");
  return data;
}

/** Büro-Übersicht der Familienpakete (R34), optional je Kampagne. */
export async function listFamilienpakete(campagne?: string): Promise<FamilienpaketeUebersicht> {
  const { data } = await apiClient.get<FamilienpaketeUebersicht>("/adhesions/familienpakete/", {
    params: campagne ? { campagne } : undefined,
  });
  return data;
}

/** Personen aus dem letzten Familienpaket zum Übernehmen (nur Vorschlag). */
export async function getVorjahrFamilie(campagne: string): Promise<VorjahrFamilie> {
  const { data } = await apiClient.get<VorjahrFamilie>("/adhesions/familienpakete/vorjahr/", {
    params: { campagne },
  });
  return data;
}

/** Büro : Bericht über Familienpakete je Kampagne, ohne Personenbezug. */
export async function getFamilienbericht(campagne?: string): Promise<FamilienberichtZeile[]> {
  const { data } = await apiClient.get<{ kampagnen: FamilienberichtZeile[] }>(
    "/adhesions/familienpakete/bericht/",
    { params: campagne ? { campagne } : undefined },
  );
  return data.kampagnen;
}

/** Büro : Bericht als CSV-Datei (Excel) herunterladen. */
export async function downloadFamilienberichtCsv(campagne?: string): Promise<Blob> {
  const { data } = await apiClient.get<Blob>("/adhesions/familienpakete/bericht/", {
    params: { export: "csv", ...(campagne ? { campagne } : {}) },
    responseType: "blob",
  });
  return data;
}

/** Offene Anträge, mögliche Upgrades (mit Aufpreis) und Angebote für weitere Personen. */
export async function getAntraege(souscriptionId: string): Promise<AntraegeUebersicht> {
  const { data } = await apiClient.get<AntraegeUebersicht>(
    `/adhesions/souscriptions/${souscriptionId}/antraege/`,
  );
  return data;
}

export async function antragStellen(
  souscriptionId: string,
  payload: AntragPayload,
): Promise<AntraegeUebersicht> {
  const { data } = await apiClient.post<AntraegeUebersicht>(
    `/adhesions/souscriptions/${souscriptionId}/antraege/`,
    payload,
  );
  return data;
}

export async function antragZurueckziehen(id: string): Promise<void> {
  await apiClient.delete(`/adhesions/antraege/${id}/`);
}

/** Büro : Anträge, die auf eine Entscheidung warten. */
export async function listAntraegeBuero(): Promise<AntragBuero[]> {
  const { data } = await apiClient.get<AntragBuero[]>("/adhesions/antraege/");
  return data;
}

export async function antragEntscheiden(
  id: string,
  zustimmen: boolean,
  grund?: string,
): Promise<void> {
  await apiClient.post(`/adhesions/antraege/${id}/entscheiden/`, { zustimmen, grund });
}
