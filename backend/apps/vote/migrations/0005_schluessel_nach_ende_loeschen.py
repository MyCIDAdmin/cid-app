# Wahlgeheimnis : geheimer Schlüssel und Uhrzeit der Stimmen verschwinden für alle schon
# geschlossenen Abstimmungen (neue : VoteSession.save). Nicht umkehrbar.
from django.db import migrations


def leeren(apps, schema_editor):
    Sitzung = apps.get_model("vote", "VoteSession")
    Stimme = apps.get_model("vote", "VoteExprime")
    for s in Sitzung.objects.filter(statut="cloturee"):
        Stimme.objects.filter(session=s).update(created_at=s.date_ouverture)
        Sitzung.objects.filter(pk=s.pk).update(anonymat_sel="")


class Migration(migrations.Migration):
    dependencies = [("vote", "0004_renomme_quorum_pct_en_seuil_victoire_pct")]
    operations = [migrations.RunPython(leeren, migrations.RunPython.noop)]
