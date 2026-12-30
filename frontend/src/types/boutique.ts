/**
 * Types partagés — module boutique (miroir de apps.boutique.models /
 * serializers côté backend, Phase 2A/2B). Garder synchronisé en cas de
 * changement de schéma.
 */

/** "bon_achat" (demande utilisateur du 2026-09-23, "Gutschein soll als Kategorie im shop
 * auftauchen") : catégorie du produit-bon-d'achat intégré au catalogue — voir TypeProduit
 * ci-dessous pour la distinction structurelle (montant libre, sans stock). */
import type { Uebersetzungen } from "../utils/uebersetzung";

export type CategorieProduit =
  "vetements" | "accessoires" | "articles_club" | "cartes_docs" | "divers" | "bon_achat";

export type StatutProduit = "brouillon" | "publie" | "archive";

/** Voir apps.boutique.models.TypeProduit (ajouté le 2026-09-23). "physique" : stock réel par
 * variante taille/couleur, prix catalogue fixe (prix_final). "bon_achat" : montant choisi par
 * l'acheteur au moment de l'ajout au panier (borné à [5, 500] €, voir CataloguePage), sans
 * stock — une seule variante "sentinelle" auto-créée côté serveur pour satisfaire le schéma
 * LigneCommande existant, jamais affichée/sélectionnée en tant que variante. */
export type TypeProduit = "physique" | "bon_achat";

export type StatutCommande =
  "en_attente" | "confirmee" | "en_preparation" | "expediee" | "livree" | "annulee" | "remboursee";

/** Voir apps.boutique.models.ModePaiementCommande. "en_ligne" est confirmé automatiquement par
 * webhook PSP (voir initierPaiementEnLigneCommande/reference_paiement) ; virement/especes restent
 * confirmés manuellement par le Directeur Financier (confirmerPaiementCommande). */
/** "bon_achat" (demande utilisateur du 2026-09-23) : renseigné automatiquement quand un bon
 * d'achat couvre intégralement une commande (montant_du <= 0 après application du code) — la
 * commande est alors auto-confirmée sans étape de paiement séparée, voir CommandeViewSet.passer
 * côté backend. */
export type ModePaiementCommande = "en_ligne" | "virement" | "especes" | "bon_achat";

/** Passerelle de paiement en ligne choisie au moment d'initier le paiement (ajouté le
 * 2026-09-17, même principe que apps.cotisations — voir InitierPaiementEnLigneCommandeSerializer
 * côté backend). Contrairement à Cotisation.mode_paiement, ModePaiementCommande.EN_LIGNE ne
 * distingue pas la passerelle : le choix se fait ici, à l'appel de l'API. */
export type PasserelleCommande = "stripe" | "paypal";

/** Voir apps.boutique.models.MotifRetour. */
export type MotifRetour =
  "defectueux" | "mauvaise_taille" | "ne_convient_pas" | "erreur_envoi" | "autre";

/**
 * Offres personnalisées / réductions par quantité (demande utilisateur du 2026-09-23 :
 * "Beim Kauf von über 10 Artikeln... 10% Rabatt" / "Beim Kauf von 5 Stück... geschenkten
 * Artikel") — voir apps.boutique.models.TypeReduction. Les deux types sont indépendants et
 * peuvent coexister sur un même produit à des seuils différents (voir
 * calculer_reduction_quantite côté backend) : seule la règle au seuil le plus élevé ATTEINT de
 * chaque type s'applique, jamais de cumul de plusieurs paliers d'un même type.
 */
export type TypeReduction = "pourcentage" | "article_offert";

/** Voir apps.boutique.models.RegleReduction / RegleReductionSerializer. */
export interface RegleReduction {
  id: string;
  produit: string;
  seuil_quantite: number;
  type_reduction: TypeReduction;
  /** Requis (1-90) si type_reduction="pourcentage", ignoré/doit être vide sinon — voir
   * RegleReductionSerializer.validate côté backend. */
  pourcentage: number | null;
  actif: boolean;
  created_at: string;
  updated_at: string;
}

/** Payload de POST/PATCH /boutique/regles-reduction/ (Bureau Admin+, même permission que
 * Produit/VarianteProduit — CatalogueBoutiquePermission). */
export interface RegleReductionPayload {
  produit: string;
  seuil_quantite: number;
  type_reduction: TypeReduction;
  pourcentage?: number | null;
  actif?: boolean;
}

export interface VarianteProduit {
  id: string;
  produit: string;
  taille: string;
  couleur: string;
  stock: number;
  /** Lagerstand abzüglich der Warenkörbe anderer (Warenkorb-Reservierung, 2026-10-20) ;
   * optional, damit ältere Antworten/Tests weiter gültig sind — siehe utils/produit.stockVerfuegbar. */
  stock_verfuegbar?: number;
  /** Release 6: eigener Preis / Mitgliederpreis der Variante (Rohwerte, null = Produktpreis). */
  prix?: string | null;
  prix_membre?: string | null;
  /** Release 6: vom Server aufgelöster Preis für den aktuellen Benutzer (siehe utils/produit). */
  prix_final?: string;
  prix_affiche?: string;
  est_prix_membre?: boolean;
}

/** Photo supplémentaire de la galerie produit (demande utilisateur du 2026-09-27, point 13.1
 * "mehr als ein Bild pro Produkt hochladen") — distincte de Produit.image (image principale/
 * kachel du catalogue, inchangée), voir apps.boutique.models.ProduitImage côté backend. */
export interface ProduitImage {
  id: string;
  produit: string;
  image: string;
  ordre: number;
  uploaded_by: string | null;
  created_at: string;
}

/** Payload de POST /boutique/produit-images/ — même principe que ProjetImagePayload
 * (apps.projets). */
export interface ProduitImagePayload {
  produit: string;
  image: File;
  ordre?: number;
}

export interface Produit {
  /** DeepL-Übersetzungen der Textfelder (apps.uebersetzung), siehe utils/uebersetzung. */
  uebersetzungen?: Uebersetzungen;
  id: string;
  nom: string;
  categorie: CategorieProduit;
  description: string;
  prix: string;
  /** Rabais optionnel en % (1-90), voir Produit.pourcentage_reduction / prix_final côté backend. */
  pourcentage_reduction: number | null;
  /** Prix effectivement facturé (lecture seule) — prix avec le rabais appliqué s'il y en a un ;
   * c'est TOUJOURS cette valeur qui doit être affichée/utilisée, jamais `prix` seul. */
  prix_final: string;
  /** Prix membre optionnel (demande utilisateur, mycid.org/shop — badge "Mitglieder Preis").
   * Voir Produit.prix_membre côté backend : ne PAS utiliser cette valeur directement pour
   * décider quoi afficher — c'est `prix_affiche`/`est_prix_membre` (ci-dessous) qui portent la
   * décision déjà résolue côté serveur (CLAUDE.md §8). Exposé pour l'admin (édition) et, en simple
   * affichage, pour l'incitation « Mitglieder zahlen nur X » faite aux non-membres
   * (MitgliederPreisHinweis) — jamais pour calculer un montant. */
  prix_membre: string | null;
  /** Prix à AFFICHER (et qui sera réellement facturé) pour l'utilisateur courant — déjà résolu
   * côté serveur entre `prix_membre` et `prix_final` selon son statut membre (voir
   * ProduitSerializer.get_prix_affiche / Produit.prix_pour_membre). C'est TOUJOURS cette valeur
   * qui doit être affichée dans le catalogue/panier, jamais `prix_final` seul. */
  prix_affiche: string;
  /** true si `prix_affiche` est le prix membre (badge "Mitglieder Preis" — voir CataloguePage/
   * ProduitDetailPage). Toujours résolu côté serveur, jamais déduit du frontend. */
  est_prix_membre: boolean;
  image: string | null;
  /** Galerie de photos supplémentaires (demande utilisateur du 2026-09-27, point 13.1) —
   * toujours triée par `ordre` (voir ProduitImage.Meta.ordering côté backend). */
  images: ProduitImage[];
  statut: StatutProduit;
  /** Voir TypeProduit — pilote l'affichage catalogue/panier (CataloguePage) : sélecteur de
   * montant libre au lieu du sélecteur taille/couleur pour "bon_achat". */
  type_produit: TypeProduit;
  nouveaute: boolean;
  /** Release 7 : „Exklusiv für Mitglieder“ — sichtbar für alle; `zugang_gesperrt` kommt vom Server
   * (true, wenn der aktuelle Nutzer kein aktives Mitglied ist). */
  nur_mitglieder?: boolean;
  zugang_gesperrt?: boolean;
  seuil_alerte_stock: number;
  variantes: VarianteProduit[];
  stock_total: number;
  stock_faible: boolean;
  en_rupture: boolean;
  /** Uniquement les paliers actifs, triés par seuil croissant (demande utilisateur du
   * 2026-09-23) — lecture seule, sert à l'affichage catalogue/panier (CataloguePage,
   * PanierCommandePage). L'admin gère l'ensemble des règles (actives et inactives) via
   * /boutique/regles-reduction/?produit=<id>, voir RegleReductionManager. */
  regles_reduction_actives: RegleReduction[];
  /** Reservierung (Release 4, 2026-10-12) — Modus pro Produkt, siehe Backend
   * apps.boutique.reservierungen. */
  reservierung_modus: ReservierungsModus;
  reservierung_frist: string | null;
  reservierung_max_gesamt: number | null;
  reservierung_max_pro_mitglied: number | null;
  /** Release 6: Tage bis zur Zahlung (Modus „reservieren und bezahlen“); null = kein Verfall. */
  reservierung_zahlungsfrist_tage?: number | null;
  /** Release 6: günstigster Variantenpreis und ob die Varianten verschieden viel kosten. */
  prix_ab?: string;
  preise_unterschiedlich?: boolean;
  /** Restmenge laut Gesamtlimit; null = unbegrenzt / keine Reservierung. */
  reservierung_verfuegbar: number | null;
  /** Frist nicht abgelaufen und Gesamtlimit nicht erreicht (immer true bei Modus "aus"). */
  reservierung_offen: boolean;
  /** Was das angemeldete Mitglied bereits reserviert/bestellt hat (0 für Besucher). */
  reservierung_meine_menge: number;
  created_at: string;
  updated_at: string;
}

export type ReservierungsModus = "aus" | "nur_reservieren" | "reservieren_und_bezahlen";
export type StatutReservierung = "aktiv" | "abgeholt" | "storniert";

export interface Reservierung {
  id: string;
  produit: string;
  produit_nom: string;
  variante: string | null;
  variante_label: string;
  membre: string;
  membre_info: { id: string; prenom: string; nom: string; email: string };
  quantite: number;
  statut: StatutReservierung;
  bemerkung: string;
  created_at: string;
}

export interface ReservierungPayload {
  produit: string;
  variante?: string | null;
  quantite: number;
  bemerkung?: string;
}

/** Payload de POST/PATCH /boutique/produits/ (Bureau Admin+, CatalogueBoutiquePermission). */
export interface ProduitPayload {
  nom: string;
  categorie: CategorieProduit;
  description?: string;
  prix: string;
  pourcentage_reduction?: number | null;
  /** Voir Produit.prix_membre — optionnel, réservé aux produits "physique" (sans objet pour un
   * "bon_achat", voir GestionCatalogueTab). */
  prix_membre?: string | null;
  reservierung_modus?: ReservierungsModus;
  reservierung_frist?: string | null;
  reservierung_max_gesamt?: number | null;
  reservierung_max_pro_mitglied?: number | null;
  reservierung_zahlungsfrist_tage?: number | null;
  statut?: StatutProduit;
  nouveaute?: boolean;
  nur_mitglieder?: boolean;
  seuil_alerte_stock?: number;
  /** Écriture seule, à la création uniquement — crée une variante "unique" (taille/couleur
   * vides) avec ce stock. Ignoré par le backend en modification (PATCH), et pour un produit
   * "bon_achat" (variante sentinelle auto-créée, voir TypeProduit). */
  stock_initial?: number;
  /** Défaut "physique" côté serveur si omis. Voir TypeProduit — un produit "bon_achat" doit
   * porter categorie="bon_achat" (GestionCatalogueTab impose les deux ensemble). */
  type_produit?: TypeProduit;
}

/** Payload de POST/PATCH /boutique/variantes/ (Bureau Admin+). */
export interface VariantePayload {
  produit: string;
  taille?: string;
  couleur?: string;
  stock: number;
  prix?: string | null;
  prix_membre?: string | null;
}

export interface LigneCommande {
  id: string;
  variante: string;
  /** Lesbare Bezeichnung (2026-11-02): Artikelname und Variante (z. B. „M“ oder „M Rot“). */
  produit_nom?: string;
  variante_label?: string;
  quantite: number;
  prix_unitaire: string;
  sous_total: string;
  /** Réduction par quantité appliquée automatiquement à cette ligne (demande utilisateur du
   * 2026-09-23, voir RegleReduction/calculer_reduction_quantite côté backend) — toujours
   * recalculée côté serveur, jamais fait confiance au panier local (CLAUDE.md §8). */
  quantite_offerte: number;
  pourcentage_reduction_quantite: number | null;
  /** Montant déduit du sous-total brut par la réduction quantité (articles offerts + %), en €. */
  reduction_quantite: string;
  /** `sous_total - reduction_quantite` — c'est ce montant, jamais `sous_total` seul, qui doit
   * être affiché/sommé pour le total réellement facturé. */
  sous_total_net: string;
  /** Somme des retours déjà enregistrés sur cette ligne (lecture seule). */
  quantite_retournee: number;
  /** Quantité qu'il reste possible de retourner sur cette ligne (lecture seule) —
   * `quantite - quantite_retournee`, jamais négatif. */
  quantite_retournable: number;
}

/** Un retour partiel enregistré sur une ligne de commande — voir apps.boutique.models.Retour.
 * Registre append-only : pas d'update/destroy, uniquement create/list (Bureau Admin+). */
export interface Retour {
  id: string;
  commande: string;
  ligne_commande: string;
  quantite: number;
  motif: MotifRetour;
  commentaire: string;
  enregistre_par: string | null;
  created_at: string;
}

/** Entrée de POST /boutique/retours/ (Bureau Admin+). */
export interface RetourPayload {
  commande: string;
  ligne_commande: string;
  quantite: number;
  motif: MotifRetour;
  commentaire?: string;
}

/** Entrée de POST /boutique/retours/lot/ (Bureau Admin+) — demande utilisateur du 2026-09-29 :
 * "Bei Shop Verwaltung für Retoure soll es möglich sein, Mengen pro Varianten einzugeben".
 * Retour de PLUSIEURS lignes/variantes d'une même commande en un seul appel, un motif/
 * commentaire partagé pour tout le lot (voir RetourLotSerializer côté backend) — contrairement
 * à RetourPayload ci-dessus qui reste utilisé pour un retour à une seule ligne. */
export interface RetourLotPayload {
  commande: string;
  motif: MotifRetour;
  commentaire?: string;
  lignes: Array<{ ligne_commande: string; quantite: number }>;
}

export interface Commande {
  id: string;
  numero_commande: string;
  membre: string;
  nom_destinataire: string;
  adresse_livraison: string;
  code_postal_livraison: string;
  ville_livraison: string;
  pays_livraison: string;
  telephone_livraison: string;
  montant_total: string;
  /** Bon d'achat appliqué à cette commande (demande utilisateur du 2026-09-23), le cas échéant —
   * voir BonAchat/code_bon_achat côté PasserCommandePayload. */
  bon_achat: string | null;
  /** Montant du bon d'achat effectivement déduit sur CETTE commande (peut être < solde du bon,
   * voir modèle prépayé côté backend — un bon garde son solde restant pour de futurs achats). */
  montant_bon_achat: string;
  /** `max(montant_total - montant_bon_achat, 0)` — montant qu'il reste réellement à régler
   * (en ligne ou hors ligne) ; si 0, la commande est auto-confirmée sans étape de paiement
   * supplémentaire (voir mode_paiement="bon_achat"). Lecture seule, toujours recalculé côté
   * serveur (CLAUDE.md §8). */
  montant_du: string;
  statut: StatutCommande;
  /** Renseigné par `confirmer_paiement` (ou par `expedier` en nacherfassement) — vide tant
   * qu'aucun paiement n'a été confirmé. */
  mode_paiement: ModePaiementCommande | "";
  date_paiement_confirme: string | null;
  /** Zahlung noch zu bestätigen, auch bei verschickten, wieder geöffneten Bestellungen. */
  zahlung_offen?: boolean;
  teil_bezahlt?: string;
  korrektur_offen?: boolean;
  sofort_ruecksetzbar?: boolean;
  /** Release 6: Zahlungsfrist einer Reservierung; danach wird die unbezahlte Bestellung storniert. */
  zahlung_bis?: string | null;
  paiement_confirme_par: string | null;
  /** Référence externe du paiement PSP (ex. "STRIPE-pi_xxx" / "PAYPAL-xxx") — renseignée
   * uniquement pour un paiement confirmé automatiquement via webhook, jamais pour une
   * confirmation manuelle (voir apps.boutique.webhooks). */
  reference_paiement: string;
  numero_suivi: string;
  transporteur: string;
  date_expedition: string | null;
  lignes: LigneCommande[];
  retours: Retour[];
  created_at: string;
  updated_at: string;
}

/** Une ligne du panier envoyée à POST /boutique/commandes/passer/ — jamais de prix pour un
 * produit physique (CLAUDE.md §8, voir PasserCommandeSerializer/CommandeViewSet.passer côté
 * backend : prix entièrement recalculé côté serveur à partir du produit lié à la variante).
 * `montant` fait exception pour un produit "bon_achat" (demande utilisateur du 2026-09-23,
 * "Gutschein wird ein echtes Produkt im Katalog") : c'est le SEUL cas où le montant vient du
 * client — le serveur le revalide quand même contre bon_achat_montant_min()/max() (CLAUDE.md
 * §8), jamais fait confiance tel quel. Obligatoire pour une ligne "bon_achat", refusé sinon. */
export interface LigneCommandeEntree {
  variante: string;
  quantite: number;
  montant?: string;
}

export interface PasserCommandePayload {
  lignes: LigneCommandeEntree[];
  /** Adresse: Pflicht, außer der Warenkorb besteht nur aus Reservierungsartikeln (Abholung). */
  nom_destinataire?: string;
  adresse_livraison?: string;
  code_postal_livraison?: string;
  ville_livraison?: string;
  pays_livraison: string;
  telephone_livraison?: string;
  /** Code de bon d'achat optionnel (demande utilisateur du 2026-09-23) — déduit du total, la
   * validité réelle (existe, ACTIF, non expiré, solde>0) n'est vérifiée que côté serveur sous
   * verrou (CLAUDE.md §8) ; voir useVerifierBonAchat pour un aperçu non-consommant au checkout. */
  code_bon_achat?: string;
}

/**
 * Payload de POST /boutique/commandes/vendre-especes/ (ajouté le 2026-09-21, retour
 * utilisateur : "Shop-Artikel soll für Artikel aus Boutique sein", dans le formulaire
 * "Barzahlung eintragen" de CotisationsEnAttentePage) — vente au comptoir réservée au
 * Directeur Financier/Admin App, voir VendreEspecesCommandeSerializer côté backend.
 * Contrairement à PasserCommandePayload : `membre` explicite (saisie pour autrui, F-015), pas
 * d'adresse de livraison (retrait en main propre) et une seule ligne à la fois.
 */
export interface VendreEspecesCommandePayload {
  membre: string;
  variante: string;
  quantite: number;
  /** Voir LigneCommandeEntree.montant — même exception/revalidation serveur pour une vente au
   * comptoir d'un produit "bon_achat". */
  montant?: string;
}

/** Entrée de POST /boutique/commandes/{id}/changer-statut/ (Bureau Admin+). */
export interface ChangerStatutCommandePayload {
  statut: StatutCommande;
}

/** Entrée de POST /boutique/commandes/{id}/confirmer-paiement/ (Directeur Financier+ —
 * demande utilisateur du 2026-09-15). */
export interface ConfirmerPaiementCommandePayload {
  mode_paiement: ModePaiementCommande;
  /** Date de transaction backdatée (demande utilisateur du 2026-09-29 : "Bei
   * Zahlungsbestätigung Im Modul [...] 'Shop Verwaltung' das Transaktionsdatum bei der
   * Bestätigung hinzufügen") — format "YYYY-MM-DD" (`<input type="date">`), jamais dans le
   * futur (voir _valider_date_paiement_non_future côté backend). Absente ou vide ->
   * comportement inchangé (date/heure actuelles, voir CommandeViewSet.confirmer_paiement). */
  date_paiement?: string;
}

/** Entrée de POST /boutique/commandes/{id}/initier-paiement-en-ligne/ (ajouté le 2026-09-17,
 * même principe que Cotisation/AHM-46) — réservé au propriétaire de la commande. */
export interface InitierPaiementEnLigneCommandePayload {
  passerelle: PasserelleCommande;
}

/** Réponse de POST /boutique/commandes/{id}/initier-paiement-en-ligne/ — l'URL de redirection
 * Stripe Checkout ou PayPal Checkout vers laquelle le navigateur doit naviguer
 * (window.location.href), voir apps.cotisations.gateways (partagé avec apps.boutique). */
export interface PaiementEnLigneCommandeResponse {
  redirect_url: string;
}

/** Entrée de POST /boutique/commandes/{id}/expedier/ (Directeur Financier+).
 * `nacherfassement: true` saute directement à `expediee` pour une commande gérée hors flux
 * normal (paiement jamais confirmé dans le système) — `mode_paiement` devient alors
 * obligatoire, voir apps.boutique.serializers.ExpedierCommandeSerializer côté backend. */
export interface ExpedierCommandePayload {
  numero_suivi: string;
  transporteur?: string;
  /** ISO 8601, ne peut pas être dans le futur — pour une saisie rétroactive uniquement,
   * sinon la date de l'action est utilisée par défaut. */
  date_expedition?: string;
  nacherfassement?: boolean;
  mode_paiement?: ModePaiementCommande;
}

/**
 * Transitions valides pour l'action de gestion générale `changer_statut` — copie côté UI de
 * apps.boutique.models.TRANSITIONS_STATUT_COMMANDE, uniquement pour ne proposer que des
 * transitions cohérentes dans le sélecteur admin ; le backend reste seul juge (toute
 * incohérence ici ne ferait qu'afficher une option refusée par l'API, jamais un trou de
 * sécurité). Garder synchronisé en cas de changement du modèle.
 *
 * en_attente -> confirmee et {confirmee, en_preparation} -> expediee ne sont VOLONTAIREMENT
 * plus dans cette table (demande utilisateur du 2026-09-15) : ces deux transitions passent
 * désormais exclusivement par les actions dédiées `confirmer_paiement`/`expedier`
 * (Directeur Financier+), pour garantir qu'une commande n'est jamais expédiée sans paiement
 * confirmé au préalable.
 */
export const TRANSITIONS_STATUT_COMMANDE: Record<StatutCommande, StatutCommande[]> = {
  en_attente: ["annulee"],
  confirmee: ["en_preparation", "annulee"],
  en_preparation: ["annulee"],
  expediee: ["livree", "remboursee"],
  livree: ["remboursee"],
  annulee: [],
  remboursee: [],
};

export const STATUTS_ANNULABLES: StatutCommande[] = ["en_attente", "confirmee"];

/** Statuts depuis lesquels `confirmer_paiement` est possible. */
export const STATUTS_CONFIRMABLES_PAIEMENT: StatutCommande[] = ["en_attente"];

/** Statuts depuis lesquels `expedier` est possible en flux normal (paiement déjà confirmé). */
export const STATUTS_EXPEDIABLES_NORMAL: StatutCommande[] = ["confirmee", "en_preparation"];

/** Statuts depuis lesquels `expedier` est possible avec `nacherfassement: true`. */
export const STATUTS_EXPEDIABLES_NACERFASSEMENT: StatutCommande[] = [
  ...STATUTS_EXPEDIABLES_NORMAL,
  "en_attente",
];

/**
 * Statuts depuis lesquels une commande accepte encore des retours — "Nacherfassung von
 * Retouren" (demande utilisateur du 2026-09-15, précisée le 2026-09-16) : volontairement
 * indépendant du statut de la commande (symétrique à `expedier(nacherfassement)`), sauf
 * annulee/remboursee où le stock a déjà été intégralement restitué (double comptage sinon).
 */
export const STATUTS_RETOURNABLES: StatutCommande[] = [
  "en_attente",
  "confirmee",
  "en_preparation",
  "expediee",
  "livree",
];

// --- Bons d'achat (demande utilisateur du 2026-09-23, voir docstring de tête de
// apps.boutique.models côté backend : "Es soll möglich sein Gutscheine zu Kaufen" — achat
// intégré au catalogue depuis le 2026-09-23, "Gutschein soll als Kategorie im shop auftauchen
// und nicht als eigenes Modul" : un bon d'achat est désormais un Produit(type_produit=
// bon_achat) comme un autre, acheté via le panier/passer() normal.) ---

/** Voir apps.boutique.models.StatutBonAchat. Plus d'état "en_attente" depuis le 2026-09-23 :
 * un bon n'existe qu'à partir de la confirmation de la commande qui l'a acheté (paiement déjà
 * réglé à ce moment-là), donc toujours créé déjà `actif`. `actif` : utilisable, avec du
 * solde ; `epuise` : solde à 0 — redevient `actif` automatiquement si une commande qui
 * l'utilisait est annulée (voir _restituer_bon_achat côté backend). */
export type StatutBonAchat = "actif" | "epuise";

/** Voir apps.boutique.models.BonAchat / BonAchatSerializer — modèle "solde prépayé" :
 * `solde` (≠ `montant_initial`) peut être utilisé sur PLUSIEURS commandes tant qu'il en reste,
 * jusqu'à `date_expiration` (3 ans après activation). */
export interface BonAchat {
  id: string;
  /** Format "BON-XXXXXXXX", généré automatiquement côté serveur — c'est ce code qui est saisi
   * au checkout (PasserCommandePayload.code_bon_achat) et envoyé par email une fois actif. */
  code: string;
  montant_initial: string;
  solde: string;
  statut: StatutBonAchat;
  achete_par: string;
  mode_paiement: ModePaiementCommande | "";
  date_paiement_confirme: string | null;
  paiement_confirme_par: string | null;
  reference_paiement: string;
  date_expiration: string | null;
  /** `statut === "actif" && solde > 0 && !est_expire` — lecture seule. */
  utilisable: boolean;
  est_expire: boolean;
  created_at: string;
  updated_at: string;
}

/** Payload de POST /boutique/bons-achat/verifier/ — aperçu non-consommant d'un code au
 * checkout (PanierCommandePage), voir BonAchatVerification. */
export interface VerifierBonAchatPayload {
  code: string;
}

/** Sortie de POST /boutique/bons-achat/verifier/ — volontairement restreinte par rapport à
 * BonAchat : n'importe quel détenteur du code peut interroger cet endpoint (bon d'achat
 * transmissible par nature), jamais l'identité de l'acheteur d'origine ni les détails de
 * paiement (voir BonAchatVerificationSerializer côté backend). */
export interface BonAchatVerification {
  code: string;
  solde: string;
  statut: StatutBonAchat;
  date_expiration: string | null;
  utilisable: boolean;
}

/** Antwort von PUT/GET /boutique/panier/reservierung/ (Warenkorb-Reservierung, 2026-10-20). */
export interface PanierReservierungZeile {
  variante: string;
  reserviert: number;
  verfuegbar: number;
}

export interface PanierReservierungAntwort {
  expire_le: string | null;
  restzeit_sekunden: number;
  /** Wie oft die abgelaufene Reservierung erneuert werden darf (zentral einstellbar). */
  max_erneuerungen: number;
  zeilen: PanierReservierungZeile[];
}

// --- Shop-Verwaltung: Überblick (GET /boutique/verwaltung/ueberblick/, nur lesend) ---

export type Ton = "gruen" | "orange" | "rot";
export type Schwere = "rot" | "orange" | "info";
export type StapelName =
  "zahlung_offen" | "zu_versenden" | "unterwegs" | "erledigt" | "abgebrochen";
export type AufgabeArt = "zahlung" | "versand" | "reservierung" | "katalog" | "unterwegs";
export type HinweisCode =
  "frist_vorbei" | "ausverkauft" | "bestand_knapp" | "preis_null" | "name_lang" | "bild_fehlt";

export interface Kachel {
  anzahl: number;
  aeltest_tage: number | null;
  ton: Ton;
}

export interface Aufgabe {
  id: string;
  art: AufgabeArt;
  anzahl: number;
  tage: number | null;
  schwere: Schwere;
  rolle: "finanz" | "buero";
  /** Darf der angemeldete Nutzer diese Aufgabe erledigen? */
  darf: boolean;
  ziel: { tab: string; stapel?: StapelName; produit?: string; filter?: string };
  daten: { produkt?: string; namen?: string[] };
}

export interface ArtikelHinweis {
  code: HinweisCode;
  schwere: Schwere;
  detail: { varianten?: { variante: string; stock: number }[]; laenge?: number };
}

export interface VerwaltungUeberblick {
  stand: string;
  kann_finanz: boolean;
  kann_buero: boolean;
  schwellen: { zahlung_tage: number; versand_tage: number; unterwegs_tage: number };
  kacheln: {
    zahlung_offen: Kachel;
    zu_versenden: Kachel;
    reservierungen_offen: Kachel;
    katalog_hinweise: Kachel;
  };
  aufgaben: Aufgabe[];
  stapel: Record<StapelName, number>;
  /** Hinweise je Artikel-ID (nur Artikel mit mindestens einem Hinweis). */
  hinweise: Record<string, ArtikelHinweis[]>;
}

/** Welche technischen Bestell-Status zu welchem Stapel gehören (spiegelt
 * apps.boutique.verwaltung.STAPEL; der Bestell-Filter `statuts` nimmt eine kommagetrennte Liste). */
export const STAPEL_STATUTS: Record<StapelName, StatutCommande[]> = {
  zahlung_offen: ["en_attente"],
  zu_versenden: ["confirmee", "en_preparation"],
  unterwegs: ["expediee"],
  erledigt: ["livree"],
  abgebrochen: ["annulee", "remboursee"],
};
export const STAPEL_REIHENFOLGE: StapelName[] = [
  "zahlung_offen",
  "zu_versenden",
  "unterwegs",
  "erledigt",
  "abgebrochen",
];
