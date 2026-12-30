"""Tägliche Erinnerung an endende Amtszeiten (django-celery-beat), idempotent."""

from django.db import migrations

TASK_NAME = "verein.erinnere_amtszeiten"


def anlegen(apps, schema_editor):
    CrontabSchedule = apps.get_model("django_celery_beat", "CrontabSchedule")
    PeriodicTask = apps.get_model("django_celery_beat", "PeriodicTask")
    schedule, _neu = CrontabSchedule.objects.get_or_create(
        minute="15",
        hour="9",
        day_of_week="*",
        day_of_month="*",
        month_of_year="*",
        timezone="Europe/Berlin",
    )
    PeriodicTask.objects.get_or_create(
        name=TASK_NAME,
        defaults={
            "task": "apps.verein.tasks.erinnere_amtszeiten_task",
            "crontab": schedule,
            "enabled": True,
            "description": "Erinnert das Büro 60 Tage vor dem Ende einer Amtszeit (Organigramm).",
        },
    )


def entfernen(apps, schema_editor):
    apps.get_model("django_celery_beat", "PeriodicTask").objects.filter(name=TASK_NAME).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("verein", "0001_initial"),
        ("django_celery_beat", "0019_alter_periodictasks_options"),
    ]
    operations = [migrations.RunPython(anlegen, entfernen)]
