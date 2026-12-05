"""
Keeps media/ in step with the database: files are removed from storage when the row
that used them is deleted (or, for banners and avatars, when the file is replaced).
"""
from django.apps import apps
from django.db import models, transaction


def file_fields():
    """(model, field name) for every FileField / ImageField in the project."""
    for model in apps.get_models():
        for field in model._meta.get_fields():
            if isinstance(field, models.FileField):
                yield model, field.name


def referenced_names():
    """Every file name (relative to MEDIA_ROOT) stored in the database."""
    names = set()
    for model, field in file_fields():
        names.update(
            model._default_manager.exclude(**{field: ''}).exclude(**{f'{field}__isnull': True})
            .values_list(field, flat=True)
        )
    return names


def is_referenced(name):
    return any(model._default_manager.filter(**{field: name}).exists() for model, field in file_fields())


def delete_file_if_unused(field_file):
    """
    Deletes the file from storage after the transaction commits (a rolled-back delete keeps
    its file), and only if no row still points to the same path.
    """
    if not field_file:
        return
    name, storage = field_file.name, field_file.storage

    def delete():
        if not is_referenced(name):
            storage.delete(name)

    transaction.on_commit(delete)
