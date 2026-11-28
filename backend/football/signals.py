from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Match, MatchEvent, Performance


@receiver(post_save, sender=Match)
def match_saved(sender, instance, created, raw=False, **kwargs):
    if not raw:
        MatchEvent.objects.create(
            season_id=instance.season_id,
            match_id=instance.pk,
            operation="match.created" if created else "match.updated",
        )


@receiver(post_delete, sender=Match)
def match_deleted(sender, instance, **kwargs):
    MatchEvent.objects.create(
        season_id=instance.season_id, match_id=instance.pk, operation="match.deleted"
    )


@receiver(post_save, sender=Performance)
@receiver(post_delete, sender=Performance)
def performance_changed(sender, instance, raw=False, **kwargs):
    if raw:
        return
    season_id = (
        Match.objects.filter(pk=instance.match_id).values_list("season_id", flat=True).first()
    )
    if season_id:
        MatchEvent.objects.create(
            season_id=season_id, match_id=instance.match_id, operation="performance.changed"
        )
