from django.db import migrations

# Main marketplace categories and their Bootstrap Icons (without the "bi-" prefix).
CATEGORIES = [
    ('السيارات والمركبات', 'car-front'),
    ('العقارات', 'buildings'),
    ('الهواتف والأجهزة اللوحية', 'phone'),
    ('الإلكترونيات والكمبيوتر', 'laptop'),
    ('الأجهزة المنزلية', 'plug'),
    ('الأثاث والمنزل', 'lamp'),
    ('الملابس والأزياء', 'bag'),
    ('الجمال والعناية', 'stars'),
    ('المواشي والحيوانات', 'piggy-bank'),
    ('المواد الغذائية', 'basket'),
    ('الأدوات والمعدات', 'tools'),
    ('الرياضة والترفيه', 'bicycle'),
    ('الخدمات', 'briefcase'),
    ('أخرى', 'three-dots'),
]


def seed(apps, schema_editor):
    Category = apps.get_model('products', 'Category')
    for name, icon in CATEGORIES:
        category, created = Category.objects.get_or_create(
            name=name, parent_id=None, defaults={'icon': icon},
        )
        if not created and not category.icon:
            category.icon = icon
            category.save(update_fields=['icon'])


class Migration(migrations.Migration):

    dependencies = [
        ('products', '0006_category_icon'),
    ]

    operations = [
        migrations.RunPython(seed, migrations.RunPython.noop),
    ]
