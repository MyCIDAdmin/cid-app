"""Legt je Zahlungsart eine (ausgeschaltete) Erinnerungsregel mit sinnvollen Vorgaben an und plant
den täglichen Versand um 9:45 Uhr."""

from django.db import migrations

TASK_NAME = "cotisations.sende_zahlungserinnerungen"
# Art → (fällig nach Tagen, Erinnerungen vor, Erinnerungen nach)
VORGABEN = {
    "adhesion": (14, [3], [3, 14]),
    "evenement": (7, [2], [2, 7]),
    "projet": (14, [], [3, 14]),
    "autre": (14, [], [3, 14]),
    "autre_libre": (14, [3], [3, 14]),
    "don": (14, [], [7]),
    "boutique": (7, [2], [2, 7]),
    "tippspiel": (7, [2], [2]),
}


def anlegen(apps, schema_editor):
    Regel = apps.get_model("cotisations", "ErinnerungsRegel")
    for art, (tage, vor, nach) in VORGABEN.items():
        Regel.objects.get_or_create(
            art=art, defaults={"faellig_tage": tage, "tage_vor": vor, "tage_nach": nach}
        )
    CrontabSchedule = apps.get_model("django_celery_beat", "CrontabSchedule")
    PeriodicTask = apps.get_model("django_celery_beat", "PeriodicTask")
    schedule, _neu = CrontabSchedule.objects.get_or_create(
        minute="45",
        hour="9",
        day_of_week="*",
        day_of_month="*",
        month_of_year="*",
        timezone="Europe/Berlin",
    )
    PeriodicTask.objects.get_or_create(
        name=TASK_NAME,
        defaults={
            "task": "apps.cotisations.tasks.sende_zahlungserinnerungen_task",
            "crontab": schedule,
            "enabled": True,
            "description": "Erinnerungen an offene Zahlungen nach den Regeln je Zahlungsart.",
        },
    )


def entfernen(apps, schema_editor):
    apps.get_model("django_celery_beat", "PeriodicTask").objects.filter(name=TASK_NAME).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("cotisations", "0017_zahlungshinweise_verbindung"),
        ("django_celery_beat", "0019_alter_periodictasks_options"),
    ]

    operations = [migrations.RunPython(anlegen, entfernen)]
