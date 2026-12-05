"""
One-off: move the products of the old test categories into the real
categories, then delete the test categories.

    python manage.py cleanup_test_categories --dry-run
    python manage.py cleanup_test_categories
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from products.models import Category, Product

# Test category name -> real category name (created by migration 0007).
MAPPING = {
    'Phones': 'الهواتف والأجهزة اللوحية',
    'سيارات': 'السيارات والمركبات',
    'دراجات': 'السيارات والمركبات',
    'ماكلة': 'المواد الغذائية',
    'مشروبات': 'المواد الغذائية',
    'مشرب': 'المواد الغذائية',
    'كتب': 'أخرى',
}


class Command(BaseCommand):
    help = 'Move products out of the old test categories, then delete them.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true', help='Show what would change, change nothing.')

    @transaction.atomic
    def handle(self, *args, dry_run=False, **options):
        test_categories = list(Category.objects.filter(name__in=MAPPING))
        if not test_categories:
            self.stdout.write('No test categories found. Nothing to do.')
            return

        for category in test_categories:
            target_name = MAPPING[category.name]
            target = Category.objects.filter(name=target_name, parent_id=None).first()
            if target is None:
                raise CommandError(f'Target category "{target_name}" not found. Run migrate first.')
            moved = Product.objects.filter(category=category)
            count = moved.count()
            if not dry_run:
                moved.update(category=target)
            self.stdout.write(f'{category.name} -> {target.name}: {count} product(s)')

        # Product.category is PROTECT: deleting a category that still has products would
        # raise ProtectedError. Check first to give a clear message.
        ids = [c.id for c in test_categories]
        if not dry_run and Product.objects.filter(category_id__in=ids).exists():
            raise CommandError('Some products are still in test categories. Nothing deleted.')

        if dry_run:
            self.stdout.write(self.style.WARNING(f'Dry run: would delete {len(ids)} categories.'))
            transaction.set_rollback(True)
            return
        Category.objects.filter(id__in=ids).delete()
        self.stdout.write(self.style.SUCCESS(f'Deleted {len(ids)} test categories.'))
