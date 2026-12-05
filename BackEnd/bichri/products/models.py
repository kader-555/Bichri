from django.db import models
from accounts.models import User 


class Product(models.Model):
    # image= models.ImageField(, upload_to=None, height_field=None, width_field=None, max_length=None)
    title = models.CharField(max_length=200)
    price = models.DecimalField(max_digits=12,decimal_places=2)
    description = models.CharField( max_length=500)
    is_available = models.BooleanField(default=True)
    created_at = models.DateField(auto_now_add = True)
    seller = models.ForeignKey(User, on_delete=models.CASCADE, related_name='products')
    # PROTECT: a category or city that still has products cannot be deleted
    # (CASCADE silently deleted the products with it).
    category = models.ForeignKey('Category', on_delete=models.PROTECT, null=True, blank=True)
    city = models.ForeignKey('City', on_delete=models.PROTECT, null=True, blank=True)

    class Meta:
        constraints = [
            # Also enforced by ProductSerializer.validate_price; this covers the admin and scripts.
            models.CheckConstraint(condition=models.Q(price__gt=0), name='product_price_positive'),
        ]

    def __str__(self):
        return self.title
    
class Category(models.Model):
    name = models.CharField(max_length=200)
    # PROTECT: move or delete the subcategories first (CASCADE silently deleted them).
    parent_id = models.ForeignKey('self', on_delete=models.PROTECT, null=True, blank=True)
    icon = models.CharField(
        max_length=50, blank=True, default='',
        help_text="Bootstrap Icons name without the 'bi-' prefix, e.g. car-front",
    )
    def __str__(self):
        return self.name

    @staticmethod
    def ids_with_descendants(category_id):
        """The given category id plus the ids of all its subcategories (any depth)."""
        children = {}
        for cid, parent in Category.objects.values_list('id', 'parent_id'):
            children.setdefault(parent, []).append(cid)
        ids, stack = set(), [int(category_id)]
        while stack:
            cid = stack.pop()
            if cid not in ids:
                ids.add(cid)
                stack.extend(children.get(cid, []))
        return ids

class City(models.Model):
    name = models.CharField(unique = True, max_length=200)
    def __str__(self):
        return self.name

class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to='product_images/')
    position = models.PositiveIntegerField(default=0)
    def __str__(self):
        return f"Image for {self.product.title}"


class Like(models.Model):
    """A user likes a product (at most once)."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='likes')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='likes')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'product'], name='one_like_per_user_product')
        ]

    def __str__(self):
        return f"{self.user.username} likes {self.product.title}"
