from django.db.models.signals import post_save
from django.dispatch import receiver

from .geofences import finish_trip_visits
from .models import Trip


@receiver(post_save, sender=Trip)
def close_visits_on_trip_finish(sender, instance, raw=False, update_fields=None, **kwargs):
    if not raw and instance.finished_at is not None and (
        update_fields is None or "finished_at" in update_fields
    ):
        finish_trip_visits(instance)
