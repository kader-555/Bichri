from django.db.models.signals import post_delete
from django.dispatch import receiver

from bichri.media_files import delete_file_if_unused
from .models import ProductImage


# Deleting a Product deletes its ProductImage rows (CASCADE), and Django sends
# post_delete for each of them, so this also cleans up when a whole product is deleted.
@receiver(post_delete, sender=ProductImage)
def delete_product_image_file(sender, instance, **kwargs):
    delete_file_if_unused(instance.image)
