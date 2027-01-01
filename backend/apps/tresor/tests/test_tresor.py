"""Tresor : Zugriff, Schlüsselwechsel, Wiederherstellung, Papierkorb, Erinnerungen.

Der Server sieht nur Chiffrat ; die Verschlüsselung prüft frontend/src/utils/tresorKrypto.test.ts.
"""

import hashlib
import uuid
from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import AuditLogEntry, Role, User
from apps.notifications.models import Notification
from apps.tresor.models import Tresor, TresorEintrag, TresorLesung, TresorVerlauf, TresorZugang
from apps.tresor.tasks import tresor_taeglich_task

pytestmark = pytest.mark.django_db
U = "/api/v1/tresor/"
IV = "A" * 16
NACHWEIS = "ab" * 32


def chiffrat(z="x"):
    return f"v1.{IV}.{z * 40}"


def rsa(z="r"):
    return f"v1.rsa.{z * 512}"


def paar(z="p"):
    return {
        "oeffentlicher_schluessel": z * 512,
        "privater_schluessel": f"v1.pbkdf2.600000.{'s' * 22}.{IV}.{z * 60}",
    }


def notfall(nachweis=NACHWEIS):
    return {
        "notfall_schluessel": chiffrat("n"),
        "notfall_hash": hashlib.sha256(bytes.fromhex(nachweis)).hexdigest(),
        "code_ort": "Umschlag beim Vorstand",
    }


def konto(name, role=Role.SUPER_ADMIN):
    user = User.objects.create_user(f"{name}@example.de", "Passwort-Test-1", role=role)
    user.is_active = True
    user.save()
    c = APIClient()
    c.force_authenticate(user)
    c.user = user
    return c


@pytest.fixture
def a():
    c = konto("a")
    r = c.post(
        f"{U}einrichten/", {**paar(), **notfall(), "tresor_schluessel": rsa()}, format="json"
    )
    assert r.status_code == 201, r.data
    return c


@pytest.fixture
def b(a):
    """Zweite Person, freigeschaltet."""
    c = konto("b")
    assert c.post(f"{U}zugang/", paar("b"), format="json").status_code == 201
    z = TresorZugang.objects.get(user=c.user)
    r = a.post(
        f"{U}zugaenge/{z.pk}/freischalten/",
        {"tresor_schluessel": rsa("b"), "version": 1, "oeffentlicher_schluessel": "b" * 512},
        format="json",
    )
    assert r.status_code == 204, r.data
    return c


def eintrag(c, **extra):
    daten = {
        "id": str(uuid.uuid4()),
        "titel": "Railway",
        "kategorie": "hosting",
        "inhalt": chiffrat(),
        "version": 1,
        "passwort_neu": True,
        **extra,
    }
    return c.post(f"{U}eintraege/", daten, format="json")


def rotation(c, **extra):
    alles = c.get(f"{U}alles/?zweck=rotieren").data
    ich = TresorZugang.objects.exclude(tresor_schluessel="")
    entfernt = extra.get("entfernt")
    return {
        **notfall("cd" * 32),
        "version": alles["version"],
        "entfernt": None,
        "zugaenge": [
            {"id": str(z.pk), "tresor_schluessel": rsa("N")} for z in ich if str(z.pk) != entfernt
        ],
        "eintraege": [
            {"id": e["id"], "revision": e["revision"], "inhalt": chiffrat("N")}
            for e in alles["eintraege"]
        ],
        "verlauf": [{"id": v["id"], "inhalt": chiffrat("V")} for v in alles["verlauf"]],
        **extra,
    }


@pytest.mark.parametrize("role", [r for r in Role if r != Role.SUPER_ADMIN])
def test_nur_app_administratoren(a, role):
    c = konto("x", role)
    pfade = ["status/", "zugaenge/", "eintraege/", "alles/?zweck=pruefung", "uebergabe/"]
    assert {c.get(U + p).status_code for p in pfade} == {403}
    for p in ["einrichten/", "zugang/", "wiederherstellen/", "rotieren/", "notfall/"]:
        assert c.post(U + p, {}, format="json").status_code == 403
    assert APIClient().get(f"{U}status/").status_code == 401


def test_admin_ohne_freischaltung_kommt_nicht_an_inhalte(a):
    pk = eintrag(a).data["id"]
    c = konto("c")
    c.post(f"{U}zugang/", paar("c"), format="json")
    for p in ["zugaenge/", "eintraege/", f"eintraege/{pk}/", "alles/?zweck=pruefung", "uebergabe/"]:
        assert c.get(U + p).status_code == 403, p
    eigen = TresorZugang.objects.get(user=c.user)
    r = c.post(
        f"{U}zugaenge/{eigen.pk}/freischalten/",
        {"tresor_schluessel": rsa(), "version": 1, "oeffentlicher_schluessel": "c" * 512},
        format="json",
    )
    assert r.status_code == 403
    status = c.get(f"{U}status/")
    assert status.data["notfall"] is None and status["Cache-Control"] == "no-store"
    assert Notification.objects.filter(destinataire=a.user, type_notification="tresor").exists()


def test_herabgestufter_admin_verliert_zugriff_sofort(a, b):
    User.objects.filter(pk=b.user.pk).update(role=Role.MEMBRE)
    b.force_authenticate(User.objects.get(pk=b.user.pk))
    assert b.get(f"{U}eintraege/").status_code == 403
    zeile = [z for z in a.get(f"{U}zugaenge/").data if z["email"] == "b@example.de"][0]
    assert zeile["ohne_recht"] is True


def test_klartext_wird_abgelehnt(a):
    r = eintrag(a, inhalt='{"passwort": "geheim"}')
    assert r.status_code == 400 and not TresorEintrag.objects.exists()


def test_einrichten_nur_einmal(a):
    r = konto("c").post(
        f"{U}einrichten/", {**paar(), **notfall(), "tresor_schluessel": rsa()}, format="json"
    )
    assert r.status_code == 409 and Tresor.objects.count() == 1


def test_liste_ohne_inhalt_oeffnen_mit_protokoll(a):
    pk = eintrag(a).data["id"]
    assert "inhalt" not in a.get(f"{U}eintraege/").data[0]
    assert a.get(f"{U}eintraege/{pk}/").data["inhalt"] == chiffrat()
    log = AuditLogEntry.objects.get(action="tresor_eintrag_geoeffnet")
    assert log.user == a.user and log.metadata == {"titel": "Railway"}


def test_aendern_mit_verlauf_und_konflikt(a, b):
    e = eintrag(a).data
    neu = {"id": e["id"], "titel": "Railway PROD", "inhalt": chiffrat("y"), "version": 1}
    r = a.put(f"{U}eintraege/{e['id']}/", {**neu, "revision": 1}, format="json")
    assert r.status_code == 200 and r.data["revision"] == 2
    assert (
        b.put(f"{U}eintraege/{e['id']}/", {**neu, "revision": 1}, format="json").status_code == 409
    )
    verlauf = b.get(f"{U}eintraege/{e['id']}/verlauf/").data
    assert [v["inhalt"] for v in verlauf] == [chiffrat()]
    # Nur Übergabedaten geändert : kein neuer Verlauf. Höchstens zehn Fassungen.
    for i in range(2, 15):
        daten = {**neu, "revision": i, "inhalt": chiffrat("y" if i == 2 else chr(97 + i))}
        assert a.put(f"{U}eintraege/{e['id']}/", daten, format="json").status_code == 200
    assert TresorVerlauf.objects.count() == 10


def test_entziehen_wechselt_schluessel_und_nennt_bekannte_passwoerter(a, b):
    e1, e2 = eintrag(a).data, eintrag(a, titel="Brevo").data
    b.get(f"{U}eintraege/{e1['id']}/")
    z = str(TresorZugang.objects.get(user=b.user).pk)
    assert [x["titel"] for x in a.get(f"{U}zugaenge/{z}/bekannt/").data] == ["Railway"]
    assert a.delete(f"{U}zugaenge/{z}/").status_code == 403  # nie ohne neuen Schlüssel

    # Inzwischen kam ein Eintrag dazu : der wäre sonst unlesbar.
    daten = rotation(a, entfernt=z)
    e3 = eintrag(a, titel="DeepL").data
    assert a.post(f"{U}rotieren/", daten, format="json").status_code == 409
    assert TresorEintrag.objects.get(pk=e2["id"]).inhalt == chiffrat()

    r = a.post(f"{U}rotieren/", rotation(a, entfernt=z), format="json")
    assert r.status_code == 200 and r.data["version"] == 2
    assert set(TresorEintrag.objects.values_list("inhalt", flat=True)) == {chiffrat("N")}
    assert TresorZugang.objects.get().tresor_schluessel == rsa("N")
    assert b.get(f"{U}eintraege/{e3['id']}/").status_code == 403
    # Mit dem alten Schlüssel wird nichts mehr gespeichert.
    assert eintrag(a).status_code == 409


def test_eigener_zugriff_nicht_selbst_entziehbar(a, b):
    z = str(TresorZugang.objects.get(user=a.user).pk)
    assert a.post(f"{U}rotieren/", rotation(a, entfernt=z), format="json").status_code == 400


def test_neuer_antrag_entwertet_freischaltung(a, b):
    """Zwischen Anzeige und Freischaltung ausgetauschter Schlüssel wird nicht freigeschaltet."""
    c = konto("c")
    c.post(f"{U}zugang/", paar("c"), format="json")
    z = TresorZugang.objects.get(user=c.user)
    c.post(f"{U}zugang/", paar("d"), format="json")
    r = a.post(
        f"{U}zugaenge/{z.pk}/freischalten/",
        {"tresor_schluessel": rsa(), "version": 1, "oeffentlicher_schluessel": "c" * 512},
        format="json",
    )
    assert r.status_code == 409


def test_letzte_person_kann_sich_nicht_aussperren(a):
    assert a.post(f"{U}zugang/", paar("z"), format="json").status_code == 400
    assert a.get(f"{U}status/").data["zugang"]["freigeschaltet"] is True


def test_passwort_aendern_behaelt_schluesselpaar(a):
    neu = {**paar(), "privater_schluessel": paar("q")["privater_schluessel"]}
    assert a.put(f"{U}zugang/", neu, format="json").status_code == 204
    assert a.put(f"{U}zugang/", paar("q"), format="json").status_code == 409


def test_wiederherstellen(a):
    c = konto("c")
    falsch = c.post(f"{U}wiederherstellen/", {"nachweis": "00" * 32}, format="json")
    assert falsch.status_code == 400
    assert AuditLogEntry.objects.filter(action="tresor_code_falsch", user=c.user).exists()
    r = c.post(f"{U}wiederherstellen/", {"nachweis": NACHWEIS}, format="json")
    assert r.data == {"notfall_schluessel": chiffrat("n"), "version": 1}
    fertig = {"nachweis": NACHWEIS, **paar("c"), "tresor_schluessel": rsa("c"), "version": 1}
    ohne = c.post(f"{U}wiederherstellen/", {**fertig, "nachweis": "00" * 32}, format="json")
    assert ohne.status_code == 400 and not TresorZugang.objects.filter(user=c.user).exists()
    assert c.post(f"{U}wiederherstellen/", fertig, format="json").status_code == 201
    assert c.get(f"{U}eintraege/").status_code == 200
    assert any("a@example.de" in m.to for m in mail.outbox)


def test_notfallkopie_stand(a):
    eintrag(a)
    assert a.get(f"{U}status/").data["notfall"]["kopie_veraltet"] is True
    alles = a.get(f"{U}alles/?zweck=notfallkopie").json()
    gemeldet = {"version": alles["version"], "stand": alles["stand"]}
    assert a.post(f"{U}notfall/", gemeldet, format="json").status_code == 204
    assert a.get(f"{U}status/").data["notfall"]["kopie_veraltet"] is False
    eintrag(a, titel="Neu")
    assert a.get(f"{U}status/").data["notfall"]["kopie_veraltet"] is True


def test_papierkorb(a):
    pk = eintrag(a).data["id"]
    assert a.delete(f"{U}eintraege/{pk}/").status_code == 204
    assert a.post(f"{U}eintraege/{pk}/zurueckholen/").status_code == 204
    assert TresorEintrag.objects.get().geloescht_am is None
    a.delete(f"{U}eintraege/{pk}/")
    TresorEintrag.objects.update(geloescht_am=timezone.now() - timedelta(days=29))
    assert tresor_taeglich_task()["papierkorb"] == 0
    TresorEintrag.objects.update(geloescht_am=timezone.now() - timedelta(days=31))
    assert tresor_taeglich_task()["papierkorb"] == 1 and not TresorLesung.objects.exists()


def test_erinnerungen(a):
    eintrag(a, titel="mycid.org", ablauf_am=str(timezone.localdate() + timedelta(days=20)))
    mail.outbox.clear()
    assert tresor_taeglich_task()["ablauf"] == 1
    assert tresor_taeglich_task()["ablauf"] == 0
    assert len(mail.outbox) == 1 and "mycid.org" not in mail.outbox[0].body
    TresorEintrag.objects.update(ablauf_am=timezone.localdate() + timedelta(days=5))
    assert tresor_taeglich_task()["ablauf"] == 1
    Tresor.objects.update(inhalt_geaendert_am=timezone.now() - timedelta(days=8))
    assert tresor_taeglich_task()["hinweis"] is True
    assert tresor_taeglich_task()["hinweis"] is False


@pytest.mark.parametrize("sprache", ["de", "fr"])
def test_uebergabeliste(a, sprache):
    eintrag(a, verantwortlich="Vorstand")
    r = a.get(f"{U}uebergabe/?sprache={sprache}")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
