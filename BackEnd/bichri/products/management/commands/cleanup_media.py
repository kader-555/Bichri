"""
Lists media files that no database row uses (left behind by old deletes).

    python manage.py cleanup_media            # dry run: only prints
    python manage.py cleanup_media --delete   # deletes the listed files
"""
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from bichri.media_files import referenced_names


class Command(BaseCommand):
    help = 'List (or with --delete, remove) files under MEDIA_ROOT that no database row references.'

    def add_arguments(self, parser):
        parser.add_argument('--delete', action='store_true', help='Delete the unused files (default: only list them).')

    def handle(self, *args, delete=False, **options):
        root = Path(settings.MEDIA_ROOT)
        if not root.is_dir():
            self.stdout.write(f'No media folder at {root}. Nothing to do.')
            return

        used = referenced_names()
        orphans = sorted(
            path for path in root.rglob('*')
            if path.is_file() and path.relative_to(root).as_posix() not in used
        )

        total = sum(path.stat().st_size for path in orphans)
        for path in orphans:
            self.stdout.write(f'  {path.relative_to(root).as_posix()}  ({path.stat().st_size // 1024} KB)')
        self.stdout.write(f'{len(orphans)} unused file(s), {total / (1024 * 1024):.1f} MB, under {root}')

        if not delete:
            self.stdout.write(self.style.WARNING('Dry run: nothing deleted. Use --delete to remove them.'))
            return
        for path in orphans:
            path.unlink()
        self.stdout.write(self.style.SUCCESS(f'Deleted {len(orphans)} file(s).'))
