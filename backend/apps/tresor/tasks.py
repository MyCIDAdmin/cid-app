from celery import shared_task


@shared_task
def tresor_taeglich_task() -> dict:
    from .services import taeglich

    return taeglich()
