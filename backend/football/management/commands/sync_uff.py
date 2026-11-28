import json
from uuid import UUID

from django.core.exceptions import ValidationError as ModelValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError
from rest_framework.exceptions import ValidationError

from football.importing.service import import_bundle
from football.importing.uff import ProviderError, UffClient


class Command(BaseCommand):
    help = "Synchronize an explicitly selected tournament from the public federation API."

    def add_arguments(self, parser):
        selection = parser.add_mutually_exclusive_group(required=True)
        selection.add_argument("--list", action="store_true")
        selection.add_argument("--tournament", type=UUID)
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--force-source", action="store_true")

    def handle(self, *args, **options):
        try:
            # Fetch and validate remotely before acquiring any database write locks.
            with UffClient() as client:
                if options["list"]:
                    rows = [
                        {"id": row["uuid"], "name": row["name"], "season": row["season"]}
                        for row in client.tournaments()
                    ]
                    self.stdout.write(json.dumps(rows))
                    return
                payload = client.bundle(options["tournament"])
            result = import_bundle(
                payload, dry_run=options["dry_run"], force=options["force_source"]
            )
        except (
            ProviderError,
            ValueError,
            KeyError,
            ValidationError,
            ModelValidationError,
            IntegrityError,
        ) as exc:
            raise CommandError(f"Synchronization failed; no changes committed: {exc}") from exc
        self.stdout.write(json.dumps(result))
