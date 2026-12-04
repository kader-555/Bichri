from django.contrib import admin
from django.utils.html import format_html

from .models import Promotion


@admin.register(Promotion)
class PromotionAdmin(admin.ModelAdmin):
    list_display = ('thumbnail', 'seller', 'is_active', 'start_date', 'end_date', 'position')
    list_display_links = ('thumbnail', 'seller')
    list_editable = ('is_active', 'position')
    list_filter = ('is_active', 'start_date', 'end_date')
    search_fields = ('seller__username', 'seller__first_name', 'seller__last_name')
    autocomplete_fields = ('seller',)
    date_hierarchy = 'start_date'
    readonly_fields = ('image_preview', 'mobile_image_preview', 'created_at')
    fields = (
        'seller', 'button_text',
        'image', 'image_preview',
        'mobile_image', 'mobile_image_preview',
        ('start_date', 'end_date'), 'is_active', 'position', 'created_at',
    )

    @admin.display(description='صورة')
    def thumbnail(self, obj):
        return _img(obj.image, height=40)

    @admin.display(description='معاينة صورة الحاسوب')
    def image_preview(self, obj):
        return _img(obj.image, height=120)

    @admin.display(description='معاينة صورة الهاتف')
    def mobile_image_preview(self, obj):
        return _img(obj.mobile_image, height=120)


def _img(file, height):
    if not file:
        return '—'
    return format_html(
        '<img src="{}" style="height:{}px;border-radius:6px;object-fit:cover">', file.url, height
    )
