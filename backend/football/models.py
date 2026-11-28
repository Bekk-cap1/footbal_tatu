import uuid

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q


class Record(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    source_url = models.URLField(max_length=500, blank=True)
    source_external_id = models.CharField(max_length=100, blank=True)
    source_retrieved_at = models.DateTimeField(null=True, blank=True)
    source_imported_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
        ordering = ["-created_at", "id"]

    def __str__(self):
        return getattr(self, "name", str(self.pk))


class League(Record):
    name = models.CharField(max_length=150, unique=True)
    icon_url = models.URLField(blank=True)


class Season(Record):
    league = models.ForeignKey(League, on_delete=models.PROTECT, related_name="seasons")
    name = models.CharField(max_length=100)
    starts_on = models.DateField()
    ends_on = models.DateField()

    class Meta(Record.Meta):
        constraints = [
            models.UniqueConstraint(fields=["league", "name"], name="unique_league_season"),
            models.CheckConstraint(
                condition=Q(ends_on__gte=F("starts_on")), name="season_dates_order"
            ),
        ]

    def clean(self):
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            raise ValidationError({"ends_on": "Must be on or after starts_on."})


class Team(Record):
    name = models.CharField(max_length=150, unique=True)
    icon_url = models.URLField(blank=True)
    city = models.CharField(max_length=100, blank=True)


class Person(Record):
    name = models.CharField(max_length=150, db_index=True)

    class Meta(Record.Meta):
        abstract = True


class Player(Person):
    team = models.ForeignKey(Team, on_delete=models.PROTECT, related_name="players")
    number = models.PositiveSmallIntegerField()
    position = models.CharField(max_length=30, blank=True)

    class Meta(Record.Meta):
        constraints = [
            models.UniqueConstraint(fields=["team", "number"], name="unique_team_number")
        ]


class Coach(Person):
    team = models.ForeignKey(Team, on_delete=models.PROTECT, related_name="coaches")


class Referee(Person):
    pass


class Match(Record):
    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        LIVE = "live", "Live"
        FINISHED = "finished", "Finished"
        CANCELLED = "cancelled", "Cancelled"

    season = models.ForeignKey(Season, on_delete=models.PROTECT, related_name="matches")
    home_team = models.ForeignKey(Team, on_delete=models.PROTECT, related_name="home_matches")
    away_team = models.ForeignKey(Team, on_delete=models.PROTECT, related_name="away_matches")
    referee = models.ForeignKey(
        Referee, null=True, blank=True, on_delete=models.PROTECT, related_name="matches"
    )
    kickoff = models.DateTimeField(db_index=True)
    venue = models.CharField(max_length=200, blank=True)
    group_name = models.CharField(max_length=100, blank=True, db_index=True)
    is_knockout = models.BooleanField(default=False)
    is_technical = models.BooleanField(default=False)
    round = models.PositiveSmallIntegerField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SCHEDULED)
    home_score = models.PositiveSmallIntegerField(null=True, blank=True)
    away_score = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta(Record.Meta):
        ordering = ["-kickoff", "id"]
        indexes = [
            models.Index(fields=["season", "status", "kickoff"]),
            models.Index(fields=["season", "-kickoff", "id"], name="match_season_calendar_idx"),
            models.Index(
                fields=["season", "group_name", "home_team", "status", "home_score", "away_score"],
                condition=Q(is_knockout=False),
                name="match_home_standings_idx",
            ),
            models.Index(
                fields=["season", "group_name", "away_team", "status", "home_score", "away_score"],
                condition=Q(is_knockout=False),
                name="match_away_standings_idx",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=~Q(home_team=F("away_team")), name="different_match_teams"
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        status__in=["scheduled", "cancelled"],
                        home_score__isnull=True,
                        away_score__isnull=True,
                    )
                    | Q(
                        status__in=["live", "finished"],
                        home_score__isnull=False,
                        away_score__isnull=False,
                    )
                ),
                name="match_status_scores",
            ),
        ]

    @classmethod
    def from_db(cls, db, field_names, values, *, fetch_mode=None):
        instance = super().from_db(db, field_names, values, fetch_mode=fetch_mode)
        if "season_id" in field_names:
            instance._previous_season_id = instance.season_id
        return instance

    def clean(self):
        errors = {}
        if self.home_team_id and self.home_team_id == self.away_team_id:
            errors["away_team"] = "A team cannot play itself."
        scored = self.status in [self.Status.LIVE, self.Status.FINISHED]
        if scored != (self.home_score is not None and self.away_score is not None):
            errors["status"] = "Live/finished matches require both scores."
        if not scored and (self.home_score is not None or self.away_score is not None):
            errors["status"] = "Scheduled/cancelled matches must have no scores."
        old = (
            Match.objects.filter(pk=self.pk)
            .values("home_team_id", "away_team_id", "season_id")
            .first()
        )
        if old:
            totals = dict(
                self.performances.order_by()
                .values("team_id")
                .annotate(goals=models.Sum("goals"))
                .values_list("team_id", "goals")
            )
            if totals and any(
                old[field] != getattr(self, field)
                for field in ["home_team_id", "away_team_id", "season_id"]
            ):
                errors["home_team"] = "Remove performances before changing participants or season."
            if totals and not scored:
                errors["status"] = "Remove performances before marking a match unplayed."
            for team_id, score in [
                (self.home_team_id, self.home_score),
                (self.away_team_id, self.away_score),
            ]:
                recorded = totals.get(team_id, 0)
                if recorded and (score is None or recorded > score):
                    errors["status"] = "Score cannot be below recorded player goals."
        if errors:
            raise ValidationError(errors)


class Performance(Record):
    match = models.ForeignKey(Match, on_delete=models.CASCADE, related_name="performances")
    player = models.ForeignKey(Player, on_delete=models.PROTECT, related_name="performances")
    # Snapshot team preserves historical statistics after a player transfers.
    team = models.ForeignKey(Team, on_delete=models.PROTECT, related_name="performances")
    goals = models.PositiveSmallIntegerField(default=0)
    assists = models.PositiveSmallIntegerField(default=0)
    yellow_cards = models.PositiveSmallIntegerField(default=0)
    red_cards = models.PositiveSmallIntegerField(default=0)

    class Meta(Record.Meta):
        constraints = [
            models.UniqueConstraint(fields=["match", "player"], name="unique_match_player")
        ]

    def clean(self):
        if not (self.match_id and self.player_id and self.team_id):
            return
        match = self.match
        errors = {}
        if match.status not in [Match.Status.LIVE, Match.Status.FINISHED]:
            errors["match"] = "Performances require a live or finished match."
        if self.team_id not in [match.home_team_id, match.away_team_id]:
            errors["team"] = "Team must participate in this match."
        old = Performance.objects.filter(pk=self.pk).first()
        if old and any(
            getattr(old, field) != getattr(self, field)
            for field in ["match_id", "player_id", "team_id"]
        ):
            errors["match"] = "Performance associations are immutable; delete and recreate instead."

        if (
            not old
            or old.player_id != self.player_id
            or old.team_id != self.team_id
            or old.match_id != self.match_id
        ) and self.player.team_id != self.team_id:
            errors["player"] = "Player must belong to the recorded team."
        score = match.home_score if self.team_id == match.home_team_id else match.away_score
        total = (
            Performance.objects.filter(match=match, team_id=self.team_id)
            .exclude(pk=self.pk)
            .aggregate(total=models.Sum("goals", default=0))["total"]
        )
        if score is not None and total + self.goals > score:
            errors["goals"] = "Recorded player goals cannot exceed the team score."
        if errors:
            raise ValidationError(errors)


class News(Record):
    title = models.CharField(max_length=250)
    body = models.TextField(max_length=50000)
    photo = models.URLField(blank=True)
    published = models.BooleanField(default=False)


class SourceDataset(Record):
    class Coverage(models.TextChoices):
        COMPLETE = "complete", "Complete results"
        PARTIAL = "partial", "Partial results"
        METADATA = "metadata", "Tournament metadata only"

    season = models.OneToOneField(Season, on_delete=models.CASCADE, related_name="dataset")
    provider = models.CharField(max_length=40)
    coverage = models.CharField(max_length=12, choices=Coverage.choices)
    method = models.CharField(max_length=30)
    checksum = models.CharField(max_length=64)
    match_count = models.PositiveIntegerField(default=0)
    reported_player_statistics = models.JSONField(default=list, blank=True)
    notes = models.TextField(blank=True)


class ImportState(models.Model):
    provider = models.CharField(max_length=40, primary_key=True)


class MatchEvent(models.Model):
    """Durable, at-least-once notification hints. REST remains authoritative."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    season_id = models.UUIDField()
    match_id = models.UUIDField(null=True)
    operation = models.CharField(max_length=40)
    created_at = models.DateTimeField(auto_now_add=True)
    published_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [
            models.Index(
                fields=["created_at", "id"],
                condition=Q(published_at__isnull=True),
                name="match_event_pending_idx",
            )
        ]
