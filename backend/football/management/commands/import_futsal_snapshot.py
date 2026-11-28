import json
from pathlib import Path

from django.core.exceptions import ValidationError as ModelValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError
from rest_framework.exceptions import ValidationError

from football.importing.service import import_bundle
from football.importing.uff import MAX_BYTES

DEFAULT_SNAPSHOT = Path(__file__).resolve().parents[2] / "data" / "futsal_2025.json"


class Command(BaseCommand):
    help = (
        "Import the verified historical futsal snapshot; no network access or invented statistics."
    )

    def add_arguments(self, parser):
        parser.add_argument("--file", type=Path, default=DEFAULT_SNAPSHOT)
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument(
            "--force-source",
            action="store_true",
            help="Allow overwriting local edits; domain validation still applies.",
        )

    def handle(self, *args, **options):
        try:
            with options["file"].open("rb") as stream:
                body = stream.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise CommandError("Snapshot exceeds 5 MiB.")
            result = import_bundle(
                json.loads(body), dry_run=options["dry_run"], force=options["force_source"]
            )
        except (OSError, ValueError, ValidationError, ModelValidationError, IntegrityError) as exc:
            raise CommandError(f"Snapshot import rolled back: {exc}") from exc
        self.stdout.write(json.dumps(result))
