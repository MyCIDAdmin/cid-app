"""Täglicher Lauf : Daten nach Ablauf ihrer Frist entfernen (apps.datenschutz.fristen)."""

from django.db import migrations

TASK_NAME = "datenschutz.fristen_anwenden"


def planen(apps, schema_editor):
    CrontabSchedule = apps.get_model("django_celery_beat", "CrontabSchedule")
    PeriodicTask = apps.get_model("django_celery_beat", "PeriodicTask")
    schedule, _ = CrontabSchedule.objects.get_or_create(
        minute="5",
        hour="4",
        day_of_week="*",
        day_of_month="*",
        month_of_year="*",
        timezone="Europe/Berlin",
    )
    PeriodicTask.objects.get_or_create(
        name=TASK_NAME,
        defaults={
            "crontab": schedule,
            "task": "apps.datenschutz.tasks.fristen_anwenden",
            "description": "Essenswünsche, Nachweise, Support-Anfragen und Namen alter Anmeldungen nach Fristablauf.",
        },
    )


def entfernen(apps, schema_editor):
    apps.get_model("django_celery_beat", "PeriodicTask").objects.filter(name=TASK_NAME).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("datenschutz", "0002_planifier_archive_loeschen"),
        ("django_celery_beat", "0019_alter_periodictasks_options"),
    ]

    operations = [migrations.RunPython(planen, entfernen)]
