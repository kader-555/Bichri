from django.contrib import admin
from .models import City, Product, ProductImage,Category, Like
# Register your models here.
admin.site.register(Product)
admin.site.register(ProductImage)
admin.site.register(City)
admin.site.register(Like)


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'parent_id', 'icon')
    list_editable = ('icon',)
    list_filter = ('parent_id',)
    search_fields = ('name',)
