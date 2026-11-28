"""Atomic, repeatable ingestion with explicit protection for local editorial changes."""

import hashlib
import json
from uuid import NAMESPACE_URL, uuid5

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from football.models import ImportState, League, Match, Season, SourceDataset, Team

from .schema import BundleInput


def identity(provider, entity, external_id):
    return uuid5(NAMESPACE_URL, f"tatu:{provider}:{entity}:{external_id}")


def upsert(model, provider, entity, external_id, values, force):
    pk = identity(provider, entity, external_id)
    instance = model.objects.select_for_update().filter(pk=pk).first()
    existing = instance is not None
    if instance is None:
        instance = model(pk=pk)
    elif (
        instance.source_imported_at
        and instance.updated_at > instance.source_imported_at
        and not force
    ):
        raise ValidationError(f"{entity} {external_id} was edited locally after its last import.")
    values = {**values, "source_external_id": external_id}
    unchanged = existing and all(
        getattr(instance, model._meta.get_field(key).attname) == getattr(value, "pk", value)
        for key, value in values.items()
        if key != "source_retrieved_at"
    )
    if unchanged:
        # Refresh provenance without revalidating unchanged facts or firing result events.
        instance.source_retrieved_at = values["source_retrieved_at"]
        instance.source_imported_at = timezone.now()
        model.objects.filter(pk=pk).update(
            source_retrieved_at=instance.source_retrieved_at,
            source_imported_at=instance.source_imported_at,
        )
        return instance
    for key, value in values.items():
        setattr(instance, key, value)
    instance.full_clean()
    instance.save()
    instance.source_imported_at = timezone.now()
    model.objects.filter(pk=pk).update(source_imported_at=instance.source_imported_at)
    return instance


@transaction.atomic
def import_bundle(payload, *, dry_run=False, force=False):
    validator = BundleInput(data=payload)
    validator.is_valid(raise_exception=True)
    data = validator.validated_data
    provider, retrieved_at = data["provider"], data["retrieved_at"]
    if retrieved_at is None:
        raise ValidationError("Source retrieval timestamp is required.")
    ImportState.objects.get_or_create(provider=provider)
    ImportState.objects.select_for_update().get(provider=provider)
    # Lock affected match rows before teams, consistent with performance writers.
    match_ids = [
        identity(provider, "match", game["id"])
        for tournament in data["tournaments"]
        for game in tournament["matches"]
    ]
    list(Match.objects.filter(pk__in=match_ids).order_by("pk").select_for_update())
    teams = {}
    for row in data["teams"]:
        teams[row["id"]] = upsert(
            Team,
            provider,
            "team",
            row["id"],
            {
                "name": row["name"],
                "icon_url": row["icon_url"],
                "source_url": row["source_url"],
                "source_retrieved_at": retrieved_at,
            },
            force,
        )
    count = 0
    seasons = []
    for row in data["tournaments"]:
        dataset_id = identity(provider, "dataset", row["id"])
        old = SourceDataset.objects.filter(pk=dataset_id).first()
        if old and old.source_retrieved_at > retrieved_at:
            raise ValidationError("Refusing to replace a newer dataset with an older snapshot.")
        provenance = {"source_url": row["source_url"], "source_retrieved_at": retrieved_at}
        league = upsert(
            League,
            provider,
            "league",
            row["id"],
            {
                "name": row["name"],
                **provenance,
            },
            force,
        )
        season = upsert(
            Season,
            provider,
            "season",
            row["id"],
            {
                "league": league,
                "name": row["season_name"],
                "starts_on": row["starts_on"],
                "ends_on": row["ends_on"],
                **provenance,
            },
            force,
        )
        for game in sorted(row["matches"], key=lambda m: m["id"]):
            values = {
                key: value
                for key, value in game.items()
                if key not in ["id", "home_team", "away_team"]
            }
            values.update(
                season=season,
                home_team=teams[game["home_team"]],
                away_team=teams[game["away_team"]],
                source_retrieved_at=retrieved_at,
            )
            upsert(Match, provider, "match", game["id"], values, force)
            count += 1
        checksum = hashlib.sha256(json.dumps(row, sort_keys=True, default=str).encode()).hexdigest()
        SourceDataset.objects.update_or_create(
            pk=dataset_id,
            defaults={
                "source_external_id": row["id"],
                "season": season,
                "provider": provider,
                "coverage": row["coverage"],
                "method": data["method"],
                "checksum": checksum,
                "match_count": len(row["matches"]),
                "notes": row["notes"],
                "source_url": row["source_url"],
                "source_retrieved_at": retrieved_at,
                "reported_player_statistics": json.loads(
                    json.dumps(row["reported_player_statistics"], default=str)
                ),
            },
        )
        seasons.append(str(season.pk))
    if dry_run:
        transaction.set_rollback(True)
    return {
        "provider": provider,
        "tournaments": len(seasons),
        "teams": len(teams),
        "matches": count,
        "seasons": seasons,
        "dry_run": dry_run,
    }
