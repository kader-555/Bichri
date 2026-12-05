# Database check: price > 0. Fails to apply if a product has price <= 0
# (none in the data of 2026-12-05).

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('products', '0008_protect_category_city'),
    ]

    operations = [
        migrations.AddConstraint(
            model_name='product',
            constraint=models.CheckConstraint(condition=models.Q(('price__gt', 0)), name='product_price_positive'),
        ),
    ]
