from django.db.models.signals import post_delete, pre_save
from django.dispatch import receiver

from bichri.media_files import delete_file_if_unused
from .models import Promotion

FILE_FIELDS = ('image', 'mobile_image')


@receiver(post_delete, sender=Promotion)
def delete_promotion_files(sender, instance, **kwargs):
    for field in FILE_FIELDS:
        delete_file_if_unused(getattr(instance, field))


@receiver(pre_save, sender=Promotion)
def delete_replaced_promotion_files(sender, instance, **kwargs):
    """A banner image replaced (or cleared) in the admin: remove the old file."""
    if not instance.pk:
        return
    old = Promotion.objects.filter(pk=instance.pk).first()
    if old is None:
        return
    for field in FILE_FIELDS:
        old_file = getattr(old, field)
        if old_file and old_file.name != getattr(instance, field).name:
            delete_file_if_unused(old_file)
