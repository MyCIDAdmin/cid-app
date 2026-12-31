"""Stündlicher Lauf : CID-Zeichen in vorhandene Fotos einrechnen (wasserzeichen.py)."""

from django.db import migrations

TASK_NAME = "communaute.alte_bilder_markieren"


def planen(apps, schema_editor):
    CrontabSchedule = apps.get_model("django_celery_beat", "CrontabSchedule")
    PeriodicTask = apps.get_model("django_celery_beat", "PeriodicTask")
    schedule, _ = CrontabSchedule.objects.get_or_create(
        minute="20",
        hour="*",
        day_of_week="*",
        day_of_month="*",
        month_of_year="*",
        timezone="Europe/Berlin",
    )
    PeriodicTask.objects.get_or_create(
        name=TASK_NAME,
        defaults={
            "crontab": schedule,
            "task": "apps.communaute.tasks.alte_bilder_markieren",
            "description": "Rechnet das CID-Zeichen in Fotos ein, die es noch nicht haben.",
        },
    )


def entfernen(apps, schema_editor):
    apps.get_model("django_celery_beat", "PeriodicTask").objects.filter(name=TASK_NAME).delete()


class Migration(migrations.Migration):
    dependencies = [
        ("communaute", "0028_private_bilder"),
        ("django_celery_beat", "0019_alter_periodictasks_options"),
    ]

    operations = [migrations.RunPython(planen, entfernen)]
