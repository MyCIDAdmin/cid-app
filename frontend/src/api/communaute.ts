/**
 * Client API — module communaute, lot Fil d'actualité + Forum (TDD §2.4,
 * backend/apps/communaute/views.py).
 */
import { apiClient } from "./client";
import type { CursorPage } from "../types/membre";
import type {
  BildBereich,
  Album,
  Gemeinschaft,
  AlbumPayload,
  ArrierePlanModule,
  Auteur,
  CategorieForum,
  ChoixQuestion,
  ChoixQuestionPayload,
  ClassementLigue,
  Commentaire,
  ConfigurationSitePublic,
  Conversation,
  EquipeInfo,
  EquipeLogo,
  GroupeChat,
  GroupeChatPayload,
  Match,
  MatchCommentaire,
  MatchEvenement,
  MatchEvenementPayload,
  MatchMiseAJourPayload,
  MatchPayload,
  MessageGroupe,
  MessagePrive,
  ParticipationQuiz,
  Photo,
  PhotoCommentaire,
  PhotoUploadPayload,
  Publication,
  PublicationPayload,
  Reaktion,
  ReaktionsZiel,
  QuestionQuiz,
  QuestionQuizPayload,
  Quiz,
  QuizClassement,
  QuizMiseAJourPayload,
  QuizPayload,
  RencontreCalendrier,
  RencontreCalendrierPayload,
  SpielerDesSpiels,
  ReponseForum,
  ReponseQuiz,
  StatistiqueJoueur,
  Sujet,
  SujetPayload,
  Tippspiel,
  TippspielPayload,
  TippspielTeilnahme,
  TippspielMatrix,
  TippspielTip,
  TippspielTipPayload,
} from "../types/communaute";

// --- Fil d'actualité ---

export interface PublicationsFiltres {
  hashtag?: string;
  auteur?: string;
  /** Filter-Chips „Wichtig“ / „Fotos“. */
  wichtig?: boolean;
  mit_bild?: boolean;
  cursor?: string;
}

export async function listPublications(
  filtres: PublicationsFiltres = {},
): Promise<CursorPage<Publication>> {
  const { data } = await apiClient.get<CursorPage<Publication>>("/communaute/publications/", {
    params: filtres,
  });
  return data;
}

export async function creerPublication(payload: PublicationPayload): Promise<Publication> {
  if (payload.image || payload.document) {
    const formData = new FormData();
    formData.append("contenu", payload.contenu);
    if (payload.image) formData.append("image", payload.image);
    if (payload.document) formData.append("document", payload.document);
    if (payload.important) formData.append("important", "true");
    const { data } = await apiClient.post<Publication>("/communaute/publications/", formData);
    return data;
  }
  const { data } = await apiClient.post<Publication>("/communaute/publications/", {
    contenu: payload.contenu,
    important: payload.important ?? false,
  });
  return data;
}

export async function supprimerPublication(id: string): Promise<void> {
  await apiClient.delete(`/communaute/publications/${id}/`);
}

export async function likerPublication(id: string): Promise<Publication> {
  const { data } = await apiClient.post<Publication>(`/communaute/publications/${id}/liker/`);
  return data;
}

export async function partagerPublication(id: string): Promise<Publication> {
  const { data } = await apiClient.post<Publication>(`/communaute/publications/${id}/partager/`);
  return data;
}

export async function masquerPublication(id: string, motif?: string): Promise<Publication> {
  const { data } = await apiClient.post<Publication>(`/communaute/publications/${id}/masquer/`, {
    motif,
  });
  return data;
}

export async function commenterPublication(
  publicationId: string,
  contenu: string,
  parent?: string,
  // IDs de membres mentionnés via "@" (ajouté le 2026-09-29) — voir
  // hooks/useMentionAutocomplete.ts et CommentaireSerializer.mentions côté backend.
  mentions?: string[],
): Promise<Commentaire> {
  const { data } = await apiClient.post<Commentaire>("/communaute/commentaires/", {
    publication: publicationId,
    contenu,
    parent,
    mentions,
  });
  return data;
}

export async function supprimerCommentaire(id: string): Promise<void> {
  await apiClient.delete(`/communaute/commentaires/${id}/`);
}

export async function masquerCommentaire(id: string): Promise<Commentaire> {
  const { data } = await apiClient.post<Commentaire>(`/communaute/commentaires/${id}/masquer/`);
  return data;
}

/** Emoji-Reaktion setzen oder entfernen (Toggle) – gilt für Neuigkeit, Kommentar, Forumsthema
 * und Forumsantwort ; die Antwort liefert die neuen Zähler. */
export async function reagieren(
  ziel: ReaktionsZiel,
  id: string,
  emoji: string,
): Promise<Reaktion[]> {
  const { data } = await apiClient.post<{ reaktionen: Reaktion[] }>(
    `/communaute/${ziel}/${id}/reagieren/`,
    { emoji },
  );
  return data.reaktionen;
}

// --- Forum ---

export type SujetSortierung = "neu" | "aktiv" | "beliebt";

export interface SujetsFiltres {
  categorie?: CategorieForum;
  auteur?: string;
  /** Suche in Titel und Text. */
  suche?: string;
  sortierung?: SujetSortierung;
  unbeantwortet?: boolean;
  cursor?: string;
}

export async function listSujets(filtres: SujetsFiltres = {}): Promise<CursorPage<Sujet>> {
  const { data } = await apiClient.get<CursorPage<Sujet>>("/communaute/sujets/", {
    params: filtres,
  });
  return data;
}

export async function getSujet(id: string): Promise<Sujet> {
  const { data } = await apiClient.get<Sujet>(`/communaute/sujets/${id}/`);
  return data;
}

export async function creerSujet(payload: SujetPayload): Promise<Sujet> {
  const { data } = await apiClient.post<Sujet>("/communaute/sujets/", payload);
  return data;
}

export async function supprimerSujet(id: string): Promise<void> {
  await apiClient.delete(`/communaute/sujets/${id}/`);
}

export async function epinglerSujet(id: string): Promise<Sujet> {
  const { data } = await apiClient.post<Sujet>(`/communaute/sujets/${id}/epingler/`);
  return data;
}

export async function verrouillerSujet(id: string): Promise<Sujet> {
  const { data } = await apiClient.post<Sujet>(`/communaute/sujets/${id}/verrouiller/`);
  return data;
}

export async function masquerSujet(id: string, motif?: string): Promise<Sujet> {
  const { data } = await apiClient.post<Sujet>(`/communaute/sujets/${id}/masquer/`, { motif });
  return data;
}

export async function repondreAuSujet(
  sujetId: string,
  contenu: string,
  // Voir commenterPublication ci-dessus — même mécanisme.
  mentions?: string[],
  // Zitat-Antwort : ID einer früheren Antwort desselben Themas.
  repondA?: string,
): Promise<ReponseForum> {
  const { data } = await apiClient.post<ReponseForum>("/communaute/reponses-forum/", {
    sujet: sujetId,
    contenu,
    mentions,
    repond_a: repondA,
  });
  return data;
}

/** Eine Antwort als „beste Antwort“ markieren (null = Markierung lösen). */
export async function waehleBesteAntwort(
  sujetId: string,
  reponseId: string | null,
): Promise<Sujet> {
  const { data } = await apiClient.post<Sujet>(`/communaute/sujets/${sujetId}/beste-antwort/`, {
    reponse: reponseId,
  });
  return data;
}

export async function supprimerReponseForum(id: string): Promise<void> {
  await apiClient.delete(`/communaute/reponses-forum/${id}/`);
}

export async function masquerReponseForum(id: string): Promise<ReponseForum> {
  const { data } = await apiClient.post<ReponseForum>(`/communaute/reponses-forum/${id}/masquer/`);
  return data;
}

// --- Messagerie privée (REST = historique seul, voir hooks/useMessagerieSocket.ts) ---

export async function listConversations(cursor?: string): Promise<CursorPage<Conversation>> {
  const { data } = await apiClient.get<CursorPage<Conversation>>("/communaute/conversations/", {
    params: { cursor },
  });
  return data;
}

export async function creerConversation(destinataire: string): Promise<Conversation> {
  const { data } = await apiClient.post<Conversation>("/communaute/conversations/", {
    destinataire,
  });
  return data;
}

export async function listMessagesPrives(
  conversationId: string,
  cursor?: string,
): Promise<CursorPage<MessagePrive>> {
  const { data } = await apiClient.get<CursorPage<MessagePrive>>("/communaute/messages-prives/", {
    params: { conversation: conversationId, cursor },
  });
  return data;
}

// Demande utilisateur du 2026-09-16 ("Nachricht ... kann vom Ersteller gelöscht werden") —
// réservé à l'expéditeur côté backend (voir MessagePrivePermission) ; diffusé en temps réel
// aux autres participants via MessagerieConsumer.message_supprime.
export async function supprimerMessagePrive(id: string): Promise<void> {
  await apiClient.delete(`/communaute/messages-prives/${id}/`);
}

// "Like" (demande utilisateur 2026-09-25) — bascule le like du membre courant, diffusé en
// temps réel aux 2 participants via MessagerieConsumer.message_like.
export async function likerMessagePrive(id: string): Promise<MessagePrive> {
  const { data } = await apiClient.post<MessagePrive>(`/communaute/messages-prives/${id}/liker/`);
  return data;
}

// --- Groupes de chat (REST = liste/gestion, voir hooks/useGroupeChatSocket.ts pour l'envoi) ---

export interface GroupesFiltres {
  cursor?: string;
}

export async function listGroupes(filtres: GroupesFiltres = {}): Promise<CursorPage<GroupeChat>> {
  const { data } = await apiClient.get<CursorPage<GroupeChat>>("/communaute/groupes/", {
    params: filtres,
  });
  return data;
}

export async function getGroupe(id: string): Promise<GroupeChat> {
  const { data } = await apiClient.get<GroupeChat>(`/communaute/groupes/${id}/`);
  return data;
}

export async function creerGroupe(payload: GroupeChatPayload): Promise<GroupeChat> {
  const { data } = await apiClient.post<GroupeChat>("/communaute/groupes/", payload);
  return data;
}

export async function rejoindreGroupe(id: string): Promise<GroupeChat> {
  const { data } = await apiClient.post<GroupeChat>(`/communaute/groupes/${id}/rejoindre/`);
  return data;
}

export async function quitterGroupe(id: string): Promise<GroupeChat> {
  const { data } = await apiClient.post<GroupeChat>(`/communaute/groupes/${id}/quitter/`);
  return data;
}

// Demande utilisateur du 2026-09-16 ("Besprechungen ... vom Ersteller gelöscht werden") —
// réservé au créateur (ou Bureau Admin+) côté backend, voir GroupeChatPermission.
export async function supprimerGroupe(id: string): Promise<void> {
  await apiClient.delete(`/communaute/groupes/${id}/`);
}

export async function inviterAuGroupe(id: string, membres: string[]): Promise<GroupeChat> {
  const { data } = await apiClient.post<GroupeChat>(`/communaute/groupes/${id}/inviter/`, {
    membres,
  });
  return data;
}

export async function listMessagesGroupe(
  groupeId: string,
  cursor?: string,
): Promise<CursorPage<MessageGroupe>> {
  const { data } = await apiClient.get<CursorPage<MessageGroupe>>("/communaute/messages-groupe/", {
    params: { groupe: groupeId, cursor },
  });
  return data;
}

// Demande utilisateur du 2026-09-16 — réservé à l'auteur côté backend (voir
// MessageGroupePermission) ; diffusé en temps réel aux autres membres du groupe via
// GroupeChatConsumer.message_supprime.
export async function supprimerMessageGroupe(id: string): Promise<void> {
  await apiClient.delete(`/communaute/messages-groupe/${id}/`);
}

// "Like" (demande utilisateur 2026-09-25) — voir likerMessagePrive ci-dessus.
export async function likerMessageGroupe(id: string): Promise<MessageGroupe> {
  const { data } = await apiClient.post<MessageGroupe>(`/communaute/messages-groupe/${id}/liker/`);
  return data;
}

// --- Recherche de membres (démarrer une conversation, inviter dans un groupe) — distinct de
// apps/membres (réservé RH+, voir MembreRechercheViewSet côté backend), 2 caractères min. ---

export async function rechercherMembres(q: string): Promise<Auteur[]> {
  // Sans recherche (q vide), le backend renvoie une liste parcourable par défaut plutôt qu'une
  // liste vide — voir MembreRechercheViewSet.get_queryset côté backend — pour permettre de
  // choisir un destinataire sans devoir taper son nom (bug remonté en test manuel Phase 4).
  const recherche = q.trim();
  const { data } = await apiClient.get<CursorPage<Auteur>>("/communaute/membres-recherche/", {
    params: recherche ? { q: recherche } : {},
  });
  return data.results;
}

// --- Live Match (REST = gestion/historique, voir hooks/useLiveMatchSocket.ts pour les
// commentaires/réactions temps réel — troisième lot, Phase 4B) ---

export interface MatchsFiltres {
  cursor?: string;
}

export async function listMatchs(filtres: MatchsFiltres = {}): Promise<CursorPage<Match>> {
  const { data } = await apiClient.get<CursorPage<Match>>("/communaute/matchs/", {
    params: filtres,
  });
  return data;
}

export async function getMatch(id: string): Promise<Match> {
  const { data } = await apiClient.get<Match>(`/communaute/matchs/${id}/`);
  return data;
}

export async function creerMatch(payload: MatchPayload): Promise<Match> {
  const { data } = await apiClient.post<Match>("/communaute/matchs/", payload);
  return data;
}

export async function modifierMatch(id: string, payload: MatchMiseAJourPayload): Promise<Match> {
  const { data } = await apiClient.patch<Match>(`/communaute/matchs/${id}/`, payload);
  return data;
}

export async function listMatchCommentaires(
  matchId: string,
  cursor?: string,
): Promise<CursorPage<MatchCommentaire>> {
  const { data } = await apiClient.get<CursorPage<MatchCommentaire>>(
    "/communaute/match-commentaires/",
    { params: { match: matchId, cursor } },
  );
  return data;
}

// --- Fan-Club — classement/calendrier/statistiques joueurs/événements (extension du Live
// Match, 2026-09-24, voir backend apps.communaute.services pour la synchronisation GOAL
// API) ---

// Une seule page (PAGE_SIZE=20, voir settings/base.py) ne couvre pas forcément un
// classement (jusqu'à ~20 équipes) ni surtout l'effectif complet (73 joueurs testés) : ces
// deux endpoints parcourent donc systématiquement toutes les pages (`next`, une URL
// absolue générée par CursorPagination) — même correctif que `listCalendrierRencontres()`
// ci-dessous, suite au même type de retour utilisateur ("Tabelle ist falsch und Listet
// Daten aus alten Säsons", 2026-09-24) : le backend filtre désormais par saison courante
// par défaut (`ClassementLigueViewSet`/`StatistiqueJoueurViewSet.get_queryset()`), mais une
// page unique aurait quand même tronqué l'effectif/la tableau une fois plusieurs
// équipes/joueurs synchronisés. `PAGINATION_MAX_PAGES` est un garde-fou, pas une limite
// attendue.
const PAGINATION_MAX_PAGES = 20;

async function listerToutesLesPages<T>(urlInitiale: string): Promise<CursorPage<T>> {
  let url: string | null = urlInitiale;
  let tous: T[] = [];
  for (let page = 0; page < PAGINATION_MAX_PAGES && url; page += 1) {
    const { data }: { data: CursorPage<T> } = await apiClient.get<CursorPage<T>>(url);
    tous = tous.concat(data.results);
    url = data.next;
  }
  return { next: null, previous: null, results: tous };
}

export async function listClassementLigue(): Promise<CursorPage<ClassementLigue>> {
  return listerToutesLesPages<ClassementLigue>("/communaute/classement/");
}

export async function listCalendrierRencontres(): Promise<CursorPage<RencontreCalendrier>> {
  return listerToutesLesPages<RencontreCalendrier>("/communaute/calendrier/");
}

export async function creerRencontre(
  payload: RencontreCalendrierPayload,
): Promise<RencontreCalendrier> {
  const { data } = await apiClient.post<RencontreCalendrier>("/communaute/calendrier/", payload);
  return data;
}

export async function modifierRencontre(
  id: string,
  payload: RencontreCalendrierPayload,
): Promise<RencontreCalendrier> {
  const { data } = await apiClient.patch<RencontreCalendrier>(
    `/communaute/calendrier/${id}/`,
    payload,
  );
  return data;
}

export async function reinitialiserRencontre(id: string): Promise<RencontreCalendrier> {
  const { data } = await apiClient.post<RencontreCalendrier>(
    `/communaute/calendrier/${id}/zuruecksetzen/`,
  );
  return data;
}

export async function supprimerRencontre(id: string): Promise<void> {
  await apiClient.delete(`/communaute/calendrier/${id}/`);
}

export async function listStatistiquesJoueurs(): Promise<CursorPage<StatistiqueJoueur>> {
  return listerToutesLesPages<StatistiqueJoueur>("/communaute/statistiques-joueurs/");
}

// Singleton (pas de pagination — voir EquipeInfoViewSet.list côté backend, qui renvoie
// directement l'objet).
export async function getEquipeInfo(): Promise<EquipeInfo> {
  const { data } = await apiClient.get<EquipeInfo>("/communaute/equipe-info/");
  return data;
}

export async function listMatchEvenements(
  matchId: string,
  cursor?: string,
): Promise<CursorPage<MatchEvenement>> {
  const { data } = await apiClient.get<CursorPage<MatchEvenement>>(
    "/communaute/match-evenements/",
    {
      params: { match: matchId, cursor },
    },
  );
  return data;
}

export async function creerMatchEvenement(payload: MatchEvenementPayload): Promise<MatchEvenement> {
  const { data } = await apiClient.post<MatchEvenement>("/communaute/match-evenements/", payload);
  return data;
}

// --- Tippspiel (pronostics Ligue 1, 2026-09-24) — voir backend apps.communaute.views
// pour le détail des permissions par action. ---

export interface TippspieleFiltres {
  cursor?: string;
}

export async function listTippspiele(
  filtres: TippspieleFiltres = {},
): Promise<CursorPage<Tippspiel>> {
  const { data } = await apiClient.get<CursorPage<Tippspiel>>("/communaute/tippspiel/", {
    params: filtres,
  });
  return data;
}

// Réservé Administrateur App (super_admin) — voir TippspielPermission côté backend.
export async function creerTippspiel(payload: TippspielPayload): Promise<Tippspiel> {
  const { data } = await apiClient.post<Tippspiel>("/communaute/tippspiel/", payload);
  return data;
}

export async function modifierTippspiel(
  id: string,
  payload: Partial<TippspielPayload>,
): Promise<Tippspiel> {
  const { data } = await apiClient.patch<Tippspiel>(`/communaute/tippspiel/${id}/`, payload);
  return data;
}

// "Jeder Mitglied kann daran teilnehmen" (retour utilisateur) — tout authentifié.
export async function teilnehmenTippspiel(id: string): Promise<TippspielTeilnahme> {
  const { data } = await apiClient.post<TippspielTeilnahme>(
    `/communaute/tippspiel/${id}/teilnehmen/`,
  );
  return data;
}

export interface TippspielTeilnahmenFiltres {
  /** Requis pour le classement/`?mine=` — optionnel pour `statutPaiement:"en_attente"`,
   * qui liste alors les paiements en attente à travers TOUS les Tippspiele (voir
   * docstring de tête TippspielTeilnahmeViewSet côté backend, 2026-09-24). */
  tippspiel?: string;
  /** `true` : ma propre inscription (quel que soit son statut de paiement). Omis ou
   * `false` : classement (participations confirmées uniquement), sauf si
   * `statutPaiement` est renseigné. */
  mine?: boolean;
  /** `"en_attente"` : liste des paiements à confirmer — réservé Directeur Financier+
   * côté backend (voir TippspielTeilnahmeViewSet.get_queryset). */
  statutPaiement?: "en_attente";
  cursor?: string;
}

export async function listTippspielTeilnahmen(
  filtres: TippspielTeilnahmenFiltres,
): Promise<CursorPage<TippspielTeilnahme>> {
  const { tippspiel, mine, statutPaiement, cursor } = filtres;
  const { data } = await apiClient.get<CursorPage<TippspielTeilnahme>>(
    "/communaute/tippspiel-teilnahmen/",
    {
      params: {
        tippspiel,
        mine: mine ? "true" : undefined,
        statut_paiement: statutPaiement,
        cursor,
      },
    },
  );
  return data;
}

// "bestätigt vom Finanzdirektor" (retour utilisateur) — réservé Directeur Financier+.
export async function confirmerPaiementTeilnahme(id: string): Promise<TippspielTeilnahme> {
  const { data } = await apiClient.post<TippspielTeilnahme>(
    `/communaute/tippspiel-teilnahmen/${id}/confirmer-paiement/`,
  );
  return data;
}

export interface TippspielTippsFiltres {
  tippspiel?: string;
  cursor?: string;
}

// Toujours filtré côté backend sur mes propres pronostics (IDOR, voir
// TippspielTipViewSet.get_queryset) — jamais ceux d'un autre membre.
export async function listTippspielTipps(
  filtres: TippspielTippsFiltres = {},
): Promise<CursorPage<TippspielTip>> {
  const { data } = await apiClient.get<CursorPage<TippspielTip>>("/communaute/tippspiel-tipps/", {
    params: filtres,
  });
  return data;
}

export async function creerTippspielTip(payload: TippspielTipPayload): Promise<TippspielTip> {
  const { data } = await apiClient.post<TippspielTip>("/communaute/tippspiel-tipps/", payload);
  return data;
}

export async function modifierTippspielTip(
  id: string,
  payload: Pick<TippspielTipPayload, "score_domicile" | "score_exterieur">,
): Promise<TippspielTip> {
  const { data } = await apiClient.patch<TippspielTip>(
    `/communaute/tippspiel-tipps/${id}/`,
    payload,
  );
  return data;
}

// Fan-Club-Umbau (2026-11) : Tipps aller Teilnehmer nach der Sperre, „Spieler des Spiels“, Kalender-Abo.

export async function getTippspielMatrix(tippspiel: string, spalten = 8): Promise<TippspielMatrix> {
  const { data } = await apiClient.get<TippspielMatrix>("/communaute/tippspiel-matrix/", {
    params: { tippspiel, spalten },
  });
  return data;
}

export async function getSpielerDesSpiels(rencontre?: string): Promise<SpielerDesSpiels> {
  const { data } = await apiClient.get<SpielerDesSpiels>("/communaute/spieler-des-spiels/", {
    params: rencontre ? { rencontre } : undefined,
  });
  return data;
}

export async function stimmeFuerSpieler(
  rencontre: string,
  spieler: string,
): Promise<SpielerDesSpiels> {
  const { data } = await apiClient.post<SpielerDesSpiels>("/communaute/spieler-des-spiels/", {
    rencontre,
    spieler,
  });
  return data;
}

/** Öffentliche Adresse des Spielplan-Kalenders (.ics) zum Abonnieren. */
export function spielplanIcsUrl(): string {
  const basis = String(apiClient.defaults.baseURL ?? "").replace(/\/$/, "");
  const absolut = basis.startsWith("http") ? basis : `${window.location.origin}${basis}`;
  return `${absolut}/communaute/spielplan.ics`;
}

// --- Albums photos (troisième lot, Phase 4B) ---

export interface AlbumsFiltres {
  cursor?: string;
}

export async function listAlbums(filtres: AlbumsFiltres = {}): Promise<CursorPage<Album>> {
  const { data } = await apiClient.get<CursorPage<Album>>("/communaute/albums/", {
    params: filtres,
  });
  return data;
}

export async function getAlbum(id: string): Promise<Album> {
  const { data } = await apiClient.get<Album>(`/communaute/albums/${id}/`);
  return data;
}

export async function creerAlbum(payload: AlbumPayload): Promise<Album> {
  const { data } = await apiClient.post<Album>("/communaute/albums/", payload);
  return data;
}

// Gestion complète (modifier/supprimer) réservée à Bureau Admin+ depuis le 2026-09-22 (voir
// AlbumPermission côté backend) — utilisées uniquement par AdminAlbumsPage.
export async function modifierAlbum(id: string, payload: AlbumPayload): Promise<Album> {
  const { data } = await apiClient.patch<Album>(`/communaute/albums/${id}/`, payload);
  return data;
}

export async function supprimerAlbum(id: string): Promise<void> {
  await apiClient.delete(`/communaute/albums/${id}/`);
}

export interface PhotosFiltres {
  album?: string;
  cursor?: string;
}

export async function listPhotos(filtres: PhotosFiltres = {}): Promise<CursorPage<Photo>> {
  const { data } = await apiClient.get<CursorPage<Photo>>("/communaute/photos/", {
    params: filtres,
  });
  return data;
}

export async function uploaderPhoto(payload: PhotoUploadPayload): Promise<Photo> {
  const formData = new FormData();
  formData.append("album", payload.album);
  formData.append("image", payload.image);
  if (payload.legende) formData.append("legende", payload.legende);
  const { data } = await apiClient.post<Photo>("/communaute/photos/", formData);
  return data;
}

export async function supprimerPhoto(id: string): Promise<void> {
  await apiClient.delete(`/communaute/photos/${id}/`);
}

export async function likerPhoto(id: string): Promise<Photo> {
  const { data } = await apiClient.post<Photo>(`/communaute/photos/${id}/liker/`);
  return data;
}

export async function verpixelePhoto(id: string, bereiche: BildBereich[]): Promise<Photo> {
  const { data } = await apiClient.post<Photo>(`/communaute/photos/${id}/verpixeln/`, { bereiche });
  return data;
}

export async function verpixelePublication(
  id: string,
  bereiche: BildBereich[],
): Promise<Publication> {
  const { data } = await apiClient.post<Publication>(`/communaute/publications/${id}/verpixeln/`, {
    bereiche,
  });
  return data;
}

export async function masquerPhoto(id: string): Promise<Photo> {
  const { data } = await apiClient.post<Photo>(`/communaute/photos/${id}/masquer/`);
  return data;
}

/** Foto für die öffentliche Startseite freigeben/herausnehmen (Verwaltung, page_albums). */
export async function setzePhotoOeffentlich(id: string, oeffentlich: boolean): Promise<Photo> {
  const { data } = await apiClient.post<Photo>(`/communaute/photos/${id}/oeffentlich/`, {
    oeffentlich,
  });
  return data;
}

/** Alle Fotos eines Albums auf einmal freigeben/herausnehmen. */
export async function setzeAlbumFotosOeffentlich(
  albumId: string,
  oeffentlich: boolean,
): Promise<{ geaendert: number; oeffentlich: boolean }> {
  const { data } = await apiClient.post<{ geaendert: number; oeffentlich: boolean }>(
    `/communaute/albums/${albumId}/fotos-freigabe/`,
    { oeffentlich },
  );
  return data;
}

export async function loeschePhotoKommentar(id: string): Promise<void> {
  await apiClient.delete(`/communaute/photo-commentaires/${id}/`);
}

export async function commenterPhoto(photoId: string, contenu: string): Promise<PhotoCommentaire> {
  const { data } = await apiClient.post<PhotoCommentaire>("/communaute/photo-commentaires/", {
    photo: photoId,
    contenu,
  });
  return data;
}

// --- Quiz (troisième lot, Phase 4B) ---

export interface QuizFiltres {
  cursor?: string;
}

export async function listQuiz(filtres: QuizFiltres = {}): Promise<CursorPage<Quiz>> {
  const { data } = await apiClient.get<CursorPage<Quiz>>("/communaute/quiz/", {
    params: filtres,
  });
  return data;
}

export async function getQuiz(id: string): Promise<Quiz> {
  const { data } = await apiClient.get<Quiz>(`/communaute/quiz/${id}/`);
  return data;
}

export async function demarrerQuiz(id: string): Promise<ParticipationQuiz> {
  const { data } = await apiClient.post<ParticipationQuiz>(`/communaute/quiz/${id}/demarrer/`);
  return data;
}

export async function repondreQuiz(
  quizId: string,
  question: string,
  choix: string,
): Promise<ReponseQuiz> {
  const { data } = await apiClient.post<ReponseQuiz>(`/communaute/quiz/${quizId}/repondre/`, {
    question,
    choix,
  });
  return data;
}

export async function classementQuiz(id: string): Promise<QuizClassement> {
  const { data } = await apiClient.get<QuizClassement>(`/communaute/quiz/${id}/classement/`);
  return data;
}

// --- Gestion Quiz (Bureau Admin+ — création/édition questions & choix, voir
// GestionQuizPermission côté backend ; distinct du jeu ci-dessus) ---

export async function creerQuiz(payload: QuizPayload): Promise<Quiz> {
  const { data } = await apiClient.post<Quiz>("/communaute/quiz/", payload);
  return data;
}

export async function modifierQuiz(id: string, payload: QuizMiseAJourPayload): Promise<Quiz> {
  const { data } = await apiClient.patch<Quiz>(`/communaute/quiz/${id}/`, payload);
  return data;
}

export async function supprimerQuiz(id: string): Promise<void> {
  await apiClient.delete(`/communaute/quiz/${id}/`);
}

export async function creerQuestionQuiz(payload: QuestionQuizPayload): Promise<QuestionQuiz> {
  const { data } = await apiClient.post<QuestionQuiz>("/communaute/quiz-questions/", payload);
  return data;
}

export async function supprimerQuestionQuiz(id: string): Promise<void> {
  await apiClient.delete(`/communaute/quiz-questions/${id}/`);
}

export async function creerChoixQuestion(payload: ChoixQuestionPayload): Promise<ChoixQuestion> {
  const { data } = await apiClient.post<ChoixQuestion>("/communaute/quiz-choix/", payload);
  return data;
}

export async function supprimerChoixQuestion(id: string): Promise<void> {
  await apiClient.delete(`/communaute/quiz-choix/${id}/`);
}

/**
 * Configuration du site public (singleton, demande utilisateur du 2026-09-27, Phase 5
 * "Startseite Hero-Video") — GET ouvert à tout visiteur (voir HeroVideo.tsx, AccueilTab.tsx),
 * PATCH réservé au Bureau Admin+ côté backend (voir AdminConfigurationSitePage.tsx).
 */
export async function getConfigurationSitePublic(): Promise<ConfigurationSitePublic> {
  const { data } = await apiClient.get<ConfigurationSitePublic>("/communaute/configuration-site/");
  return data;
}

export async function modifierConfigurationSitePublic(
  videoHero: File,
): Promise<ConfigurationSitePublic> {
  const formData = new FormData();
  formData.append("video_hero", videoHero);
  const { data } = await apiClient.patch<ConfigurationSitePublic>(
    "/communaute/configuration-site/",
    formData,
  );
  return data;
}

/**
 * Logos d'équipes du Fan-Club (retour utilisateur du 2026-09-28 : "Fan-Club: Vereins-Logos
 * anzeigen + Upload-Möglichkeit") — voir apps.communaute.views.EquipeLogoViewSet. Liste
 * ouverte à tout visiteur, sans pagination (voir docstring backend) ; upload/suppression
 * réservés au Bureau Admin+ côté backend (voir AdminFanClubLogosPage.tsx).
 */
export async function listEquipesLogos(): Promise<EquipeLogo[]> {
  const { data } = await apiClient.get<EquipeLogo[]>("/communaute/equipe-logos/");
  return data;
}

// Upsert par nom d'équipe (voir docstring EquipeLogoViewSet.create côté backend) : uploader
// un logo pour un nom déjà présent remplace le logo existant plutôt que d'échouer.
export async function enregistrerEquipeLogo(equipe: string, logo: File): Promise<EquipeLogo> {
  const formData = new FormData();
  formData.append("equipe", equipe);
  formData.append("logo", logo);
  const { data } = await apiClient.post<EquipeLogo>("/communaute/equipe-logos/", formData);
  return data;
}

export async function supprimerEquipeLogo(id: number): Promise<void> {
  await apiClient.delete(`/communaute/equipe-logos/${id}/`);
}

/**
 * Images de fond par module (demande utilisateur du 2026-09-29 : "Im Modul 'Hero Video' es
 * soll möglich sein Hintergrund Bilder pro Modul (außer in der Kategorie Verwaltung)
 * hochzuladen") — voir apps.communaute.views.ArrierePlanModuleViewSet. Contrairement à
 * listEquipesLogos ci-dessus, la liste requiert d'être authentifié côté backend (voir
 * ArrierePlanModulePermission) ; upload/suppression réservés au Bureau Admin+.
 */
export async function listArrierePlansModules(): Promise<ArrierePlanModule[]> {
  const { data } = await apiClient.get<ArrierePlanModule[]>("/communaute/arriere-plans-modules/");
  return data;
}

// Upsert par slug de module (voir docstring ArrierePlanModuleViewSet.create côté backend) :
// uploader une image pour un module déjà présent remplace l'image existante.
export async function enregistrerArrierePlanModule(
  module: string,
  image: File,
): Promise<ArrierePlanModule> {
  const formData = new FormData();
  formData.append("module", module);
  formData.append("image", image);
  const { data } = await apiClient.post<ArrierePlanModule>(
    "/communaute/arriere-plans-modules/",
    formData,
  );
  return data;
}

export async function supprimerArrierePlanModule(id: number): Promise<void> {
  await apiClient.delete(`/communaute/arriere-plans-modules/${id}/`);
}

/** Kacheln sous le hero (point 11, 2026-10-06) — PATCH partiel multipart d'une Kachel. */
export async function modifierKachelHero(
  index: 1 | 2,
  valeurs: {
    active?: boolean;
    media?: File;
    titre?: string;
    texte?: string;
    lien?: string;
    lien_text?: string;
    largeur?: "pleine" | "demi";
  },
): Promise<ConfigurationSitePublic> {
  const formData = new FormData();
  Object.entries(valeurs).forEach(([cle, valeur]) => {
    if (valeur === undefined) return;
    formData.append(`kachel${index}_${cle}`, valeur instanceof File ? valeur : String(valeur));
  });
  const { data } = await apiClient.patch<ConfigurationSitePublic>(
    "/communaute/configuration-site/",
    formData,
  );
  return data;
}

/** Zahlen zum Verein und „Neu dabei“ für die Startseite nach der Anmeldung. */
export async function getGemeinschaft(): Promise<Gemeinschaft> {
  const { data } = await apiClient.get<Gemeinschaft>("/communaute/gemeinschaft/");
  return data;
}
