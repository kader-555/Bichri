from django.apps import AppConfig


class PromotionsConfig(AppConfig):
    name = 'promotions'
    verbose_name = 'عروض مميزة'

    def ready(self):
        from . import signals  # noqa: F401  (connects the file clean-up handlers)
