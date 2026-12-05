from django.db.models.signals import post_delete
from django.dispatch import receiver

from bichri.media_files import delete_file_if_unused
from .models import User


# Replacing or removing the avatar is handled in MeSerializer.update; this covers
# a user deleted from the admin.
@receiver(post_delete, sender=User)
def delete_avatar_file(sender, instance, **kwargs):
    delete_file_if_unused(instance.image)
