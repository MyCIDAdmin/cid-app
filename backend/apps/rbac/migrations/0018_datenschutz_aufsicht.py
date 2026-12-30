# Datenschutz-Aufsicht (30.12.2026) : Lesezugang zu „Aktivität“ und „Datenschutz“, dazu eine eigene
# Rolle „Datenschutzbeauftragter“. Zugewiesen wird sie von Hand in der Rollenverwaltung.
from django.db import migrations

SEITE = "page_datenschutz_aufsicht"


def seed(apps, schema_editor):
    Rolle = apps.get_model("rbac", "RoleDefinition")
    Recht = apps.get_model("rbac", "RoleModulePermission")
    for rolle in Rolle.objects.filter(is_system=True):
        niveau = "lecture_ecriture" if rolle.slug == "super_admin" else "aucun"
        Recht.objects.get_or_create(role=rolle, module=SEITE, defaults={"niveau_acces": niveau})
    rolle, _ = Rolle.objects.get_or_create(
        slug="datenschutzbeauftragter",
        defaults={
            "nom": "Datenschutzbeauftragter",
            "description": "Sieht Aktivität und Löschanträge, kann dort nichts ändern.",
            "ordre": 60,
        },
    )
    Recht.objects.get_or_create(role=rolle, module=SEITE, defaults={"niveau_acces": "lecture"})


class Migration(migrations.Migration):
    dependencies = [("rbac", "0017_seed_rechte_unser_verein")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
