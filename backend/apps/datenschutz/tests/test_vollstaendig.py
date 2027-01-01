"""Jede Beziehung zu Konto oder Mitglied ist bewusst eingeordnet.

Schlägt dieser Test nach einem neuen Modell fehl : in `anonymisierung.py` entscheiden, ob die
Zeile gelöscht, geleert oder ohne Namen behalten wird, und das Feld unten eintragen.
"""

from apps.accounts.models import User
from apps.membres.models import Membre

# Wird gelöscht oder geleert (siehe anonymisierung.py).
BEHANDELT = {
    "accounts.AuditLogEntry.user",
    "accounts.DeviceSession.user",
    "accounts.EmailOTP.user",
    "accounts.Passkey.user",
    "admin.LogEntry.user",
    "adhesions.FamilienErwachsener.membre",
    "adhesions.FamilienErwachsener.registrierung_user",
    "adhesions.FamilienKind.einwilligung_von",
    "adhesions.Mitgliedskarte.membre",
    "adhesions.MitgliedschaftsAntrag.einwilligung_von",
    "aktivitaet.Auffaelligkeit.user",
    "aktivitaet.Nutzung.user",
    "aktivitaet.RechtePosition.user",
    "aktivitaet.Sperre.user",
    "boutique.Commande.membre",
    "boutique.PanierReservierung.membre",
    "boutique.Reservierung.membre",
    "communaute.ChatEinstellung.membre",
    "communaute.MessageGroupe.auteur",
    "communaute.MessagePrive.expediteur",
    "cotisations.Cotisation.membre",
    "cotisations.Zahlungseingang.membre",
    "cotisations.Zahlungshinweis.membre",
    "cotisations.Zahlungskorrektur.membre",
    "eintritt.EinlassHelfer.user",
    "evenements.Covoiturage.conducteur",
    "evenements.Inscription.membre",
    "evenements.ReservationCovoiturage.membre",
    "finances.FinanzProtokoll.benutzer",
    "kalender.TerminEinladung.user",
    "membres.Membre.user",
    "membres.MembreFaehigkeit.membre",
    "notifications.Geburtstagsgruss.user",
    "notifications.Notification.destinataire",
    "notifications.PushAbo.user",
    "notifications.PushEinstellung.user",
    "notifications.TelegramVerknuepfung.user",
    "otp_totp.TOTPDevice.user",
    "projets.HilfeAngebot.membre",
    "projets.ProjetAktivitaet.akteur",
    "projets.ProjetBewerbung.membre",
    "rbac.UserRoleAssignment.user",
    "regionen.Beitrag.autor",
    "regionen.FanProfil.user",
    "regionen.Veranstaltung.erstellt_von",
    "regionen.Verantwortlicher.user",
    "reisen.ChecklistePunkt.besitzer",
    "reisen.ReiseTeilnehmer.user",
    "support.Ticket.user",
    "support.TicketNachricht.autor",
    "tresor.TresorLesung.user",
    "tresor.TresorZugang.user",
    "token_blacklist.OutstandingToken.user",
    "verein.OrgaPerson.membre",
    "wahlen.KandidatPerson.membre",
    "wahlen.Kandidatur.einreicher",
}
# Bleibt für Historie und Berichte ; zeigt danach „Ehemaliges Mitglied“.
BLEIBT = set(
    """
verein.OrgaPerson.bestaetigt_von
verein.OrgaStand.veroeffentlicht_von
verein.UeberUnsText.geaendert_von
adhesions.CampagneAdhesion.created_by
cotisations.Teilzahlung.erfasst_von
cotisations.Zahlungsbestaetigung.von
cotisations.Zahlungskorrektur.beantragt_von
cotisations.Zahlungskorrektur.entschieden_von
adhesions.JustificatifRabais.valide_par
adhesions.MitgliedschaftsAntrag.entschieden_von
adhesions.Souscription.membre
aktivitaet.Auffaelligkeit.erledigt_von
aktivitaet.Pflegeeinstellung.letzter_lauf_von
aktivitaet.RechtePosition.entschieden_von
aktivitaet.RechteReview.abgeschlossen_von
aktivitaet.Sperre.aufgehoben_von
boutique.BonAchat.achete_par
boutique.BonAchat.paiement_confirme_par
boutique.Commande.paiement_confirme_par
boutique.ProduitImage.uploaded_by
boutique.Retour.enregistre_par
communaute.Album.createur
communaute.ArrierePlanModule.modifie_par
communaute.ChatReaktion.membre
communaute.Commentaire.auteur
communaute.ConfigurationSitePublic.modifie_par
communaute.Conversation.membre_a
communaute.Conversation.membre_b
communaute.EquipeLogo.modifie_par
communaute.GroupeChat.createur
communaute.Match.created_by
communaute.MatchCommentaire.auteur
communaute.MatchEvenement.created_by
communaute.MatchReaction.membre
communaute.MembreGroupe.membre
communaute.MessageGroupeLike.membre
communaute.MessagePriveLike.membre
communaute.ParticipationQuiz.membre
communaute.Photo.masquee_par
communaute.Photo.membre
communaute.PhotoCommentaire.auteur
communaute.PhotoLike.membre
communaute.Publication.auteur
communaute.Publication.masquee_par
communaute.PublicationLike.membre
communaute.PublicationPartage.membre
communaute.Quiz.created_by
communaute.Reaktion.membre
communaute.RencontreCalendrier.modifie_par
communaute.ReponseForum.auteur
communaute.SpielerStimme.membre
communaute.Sujet.auteur
communaute.Sujet.masque_par
communaute.Tippspiel.created_by
communaute.TippspielTeilnahme.confirmee_par
communaute.TippspielTeilnahme.membre
communaute.UmfrageStimme.membre
cotisations.AktionsErinnerung.membre
cotisations.ConfigurationRelance.modifie_par
cotisations.Cotisation.saisie_par
cotisations.ErinnerungsRegel.modifie_par
cotisations.HistoriqueStatutCotisation.modifie_par
cotisations.RelanceCotisation.membre
cotisations.Zahlungseingang.importiert_von
cotisations.Zahlungshinweis.gesendet_von
cotisations.Zahlungsverbindung.modifie_par
datenschutz.Loeschvorgang.entschieden_von
datenschutz.Loeschvorgang.membre
datenschutz.Loeschvorgang.user
eintritt.Einlass.geprueft_von
eintritt.Einlass.zurueckgenommen_von
eintritt.EinlassHelfer.benannt_von
evenements.Evenement.created_by
evenements.Evenement.organisateur
finances.Depense.decide_par
finances.Depense.saisie_par
finances.Jahresabschluss.abgeschlossen_durch
finances.Jahresabschluss.wiedergeoeffnet_durch
kalender.Ausblendung.ausgeblendet_von
kalender.Beschluss.verantwortlich
kalender.Dienst.erstellt_von
kalender.DienstEintragung.user
kalender.DienstEintragung.zugewiesen_von
kalender.Protokoll.geaendert_von
kalender.Termin.erstellt_von
kalender.Termin.freigegeben_von
kalender.Terminstimme.user
kalender.Terminumfrage.erstellt_von
kalender.Terminumfrage.teilnehmer
membres.Faehigkeit.erstellt_von
membres.HistoriqueStatutMembre.membre
notifications.ParametresNotification.modifie_par
partenaires.Angebot.created_by
partenaires.Partner.created_by
partenaires.PartnerBewertung.bewerter
partenaires.PartnerDokument.hochgeladen_von
partenaires.PartnerEinnahme.created_by
partenaires.PartnerVerknuepfung.created_by
projets.Aufgabe.created_by
projets.Aufgabe.verantwortlich
projets.AufgabeKommentar.autor
projets.HilfeAngebot.entschieden_von
projets.Projet.created_by
projets.Projet.responsable
projets.ProjetBewerbung.empfohlen_von
projets.ProjetBewerbung.entschieden_von
projets.ProjetImage.uploaded_by
projets.ProjetMiseAJour.created_by
projets.ProjetMitglied.membre
projets.ProjetStelle.created_by
rbac.ModuleVisibiliteMembre.modifie_par
rbac.RoleModulePermission.modifie_par
rbac.UserRoleAssignment.assigned_by
regionen.PunkteEintrag.erstellt_von
regionen.Reaktion.user
regionen.Teilnahme.user
regionen.Veranstaltung.entschieden_von
reisen.Aufgabe.verantwortlich
reisen.ChecklisteErledigt.user
reisen.Entscheidung.beschlossen_von
reisen.Entscheidung.erstellt_von
reisen.KostenAnteil.user
reisen.Kostenposten.bezahlt_von
reisen.Laenderprofil.aktualisiert_von
reisen.Option.vorgeschlagen_von
reisen.Reise.erstellt_von
reisen.ReiseErinnerung.user
reisen.ReiseInfo.erstellt_von
reisen.ReiseInfoGelesen.user
reisen.ReiseTeilnehmer.entschieden_von
reisen.Stimme.user
support.Ticket.bearbeiter
tresor.TresorEintrag.geaendert_von
tresor.TresorVerlauf.ersetzt_von
tresor.TresorZugang.freigeschaltet_von
umfragen.Umfrage.created_by
umfragen.UmfrageEinreichung.user
umfragen.UmfrageTeilnahme.user
vote.ParticipationVote.membre
vote.VoteSession.created_by
vote.VoteSession.membres_selectionnes
wahlen.AusschussMitglied.membre
wahlen.BekanntmachungFreigabe.user
wahlen.Einspruch.einreicher
wahlen.Einspruch.vorgeschlagen_von
wahlen.EinspruchZustimmung.user
wahlen.Entscheidung.vorgeschlagen_von
wahlen.EntscheidungZustimmung.user
wahlen.ProtokollUnterschrift.user
wahlen.Pruefpunkt.geprueft_von
wahlen.ReglementGelesen.membre
wahlen.UebergabePunkt.erledigt_von
wahlen.Unterstuetzung.membre
wahlen.Wahl.created_by
wahlen.WahlFreigabe.user
wahlen.WahlTermin.created_by
zentral.ZentraleEinstellungen.modifie_par
""".split()
)


def _beziehungen():
    for modell in (User, Membre):
        for feld in modell._meta.get_fields(include_hidden=True):
            if feld.auto_created and not feld.concrete and feld.is_relation:
                quelle = feld.related_model
                if not quelle._meta.auto_created:
                    yield f"{quelle._meta.label}.{feld.field.name}"


def test_alle_beziehungen_sind_eingeordnet():
    gefunden = set(_beziehungen())
    assert gefunden - BEHANDELT - BLEIBT == set(), "neu : in anonymisierung.py einordnen"
    assert (BEHANDELT | BLEIBT) - gefunden == set(), "gibt es nicht mehr"
