import django_filters 
from ..models import Category, Product 


class ProductFilter(django_filters.FilterSet):
    min_price = django_filters.NumberFilter(field_name='price',lookup_expr='gte')
    max_price = django_filters.NumberFilter(field_name='price',lookup_expr='lte')
    # A parent category also returns the products of all its subcategories.
    category = django_filters.NumberFilter(method='filter_category')

    class Meta : 
        model = Product 
        fields = ['seller', 'category', 'city', 'is_available']

    def filter_category(self, queryset, name, value):
        return queryset.filter(category_id__in=Category.ids_with_descendants(value))
