# Unser Verein (30.12.2026) : getrennte Rechte. Personal bearbeitet das Organigramm, der Vorstand
# (Bureau Admin) bearbeitet, veröffentlicht und pflegt die Texte, der Finanzdirektor liest.
# `page_organigramm` gibt es seit 0016 : geändert wird nur, was noch auf dem alten Startwert steht.
from django.db import migrations

SCHREIBEN, LESEN, AUCUN = "lecture_ecriture", "lecture", "aucun"
ORGANIGRAMM = {  # Rolle : (Startwert aus 0016, neuer Startwert)
    "rh": (AUCUN, SCHREIBEN),
    "dir_financier": (SCHREIBEN, LESEN),
}
NEUE_SEITEN = {
    "page_organigramm_veroeffentlichen": {"bureau_admin", "super_admin"},
    "page_ueber_uns": {"bureau_admin", "super_admin"},
}
ROLLEN = ("membre", "rh", "bureau_admin", "dir_financier", "super_admin")


def seed(apps, schema_editor):
    Rolle = apps.get_model("rbac", "RoleDefinition")
    Recht = apps.get_model("rbac", "RoleModulePermission")
    for slug in ROLLEN:
        rolle = Rolle.objects.filter(slug=slug, is_system=True).first()
        if rolle is None:
            continue
        if slug in ORGANIGRAMM:
            alt, neu = ORGANIGRAMM[slug]
            Recht.objects.filter(role=rolle, module="page_organigramm", niveau_acces=alt).update(
                niveau_acces=neu
            )
        for seite, schreibende in NEUE_SEITEN.items():
            Recht.objects.get_or_create(
                role=rolle,
                module=seite,
                defaults={"niveau_acces": SCHREIBEN if slug in schreibende else AUCUN},
            )


class Migration(migrations.Migration):
    dependencies = [("rbac", "0016_seed_seite_organigramm")]
    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
