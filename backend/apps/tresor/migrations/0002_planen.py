"""Tägliche Pflege des Tresors (django-celery-beat), idempotent."""

from django.db import migrations

TASK_NAME = "tresor.taeglich"


def anlegen(apps, schema_editor):
    CrontabSchedule = apps.get_model("django_celery_beat", "CrontabSchedule")
    PeriodicTask = apps.get_model("django_celery_beat", "PeriodicTask")
    zeiten, _neu = CrontabSchedule.objects.get_or_create(
        minute="40",
        hour="8",
        day_of_week="*",
        day_of_month="*",
        month_of_year="*",
        timezone="Europe/Berlin",
    )
    PeriodicTask.objects.get_or_create(
        name=TASK_NAME,
        defaults={
            "task": "apps.tresor.tasks.tresor_taeglich_task",
            "crontab": zeiten,
            "enabled": True,
            "description": "Tresor : Papierkorb leeren, an Abläufe und Notfallkopie erinnern.",
        },
    )


def entfernen(apps, schema_editor):
    apps.get_model("django_celery_beat", "PeriodicTask").objects.filter(name=TASK_NAME).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("tresor", "0001_initial"),
        ("django_celery_beat", "0019_alter_periodictasks_options"),
    ]
    operations = [migrations.RunPython(anlegen, entfernen)]
