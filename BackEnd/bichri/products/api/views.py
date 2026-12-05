import math
from django.shortcuts import render, get_object_or_404
from django.db.models import Count, Exists, OuterRef, Min, Max
from ..models import Product,Category, City, ProductImage, Like
from rest_framework import status,generics,mixins,permissions,filters
from rest_framework.exceptions import PermissionDenied, ValidationError
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.response import Response
from rest_framework.views import APIView
from .serializers import ProductSerializer,CategorySerializer, CitySerializer, ProductImageSerializer, ProductImagePositionSerializer, MAX_IMAGES_PER_PRODUCT
from .permissions import IsSellerOrReadOnly, IsImageOwner
from .filters import ProductFilter
from .pagination import ProductPagination


def product_queryset():
    """
    Products with everything ProductSerializer reads, loaded in a fixed number of queries
    (none per product): seller, category, city, images, and the seller's ratings with
    their reviewers (for reviewer_name).
    """
    return Product.objects.select_related('seller', 'category', 'city').prefetch_related(
        'images', 'seller__ratings_received__reviewer_id',
    )


def with_likes(queryset, user):
    """Add likes_total, and liked_by_me for a logged-in user, to each product."""
    queryset = queryset.annotate(likes_total=Count('likes', distinct=True))
    if user.is_authenticated:
        queryset = queryset.annotate(
            liked_by_me=Exists(Like.objects.filter(product=OuterRef('pk'), user=user))
        )
    return queryset

class ProductListMixin:
    """Shared by every product list: same filters, search, ordering, pages and like fields."""
    serializer_class = ProductSerializer
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = ProductFilter
    search_fields = ['title', 'description']
    ordering_fields = ['price', 'created_at']
    ordering = ['-id']
    pagination_class = ProductPagination

    def base_queryset(self):
        return product_queryset()

    def get_queryset(self):
        return with_likes(self.base_queryset(), self.request.user)


# Product
class ProductAV(
    ProductListMixin,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    generics.GenericAPIView
):
    """GET /products/list/: paginated, filtered list. POST creates a product (logged in)."""
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def perform_create(self, serializer):
        serializer.save(seller=self.request.user)

    def get(self,request):
        return self.list(request)
    def post(self,request):
        return self.create(request)

# Product Detail
class ProductDetailAV(generics.RetrieveUpdateDestroyAPIView):
    queryset = product_queryset()
    serializer_class = ProductSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly, IsSellerOrReadOnly]

    def get_queryset(self):
        return with_likes(super().get_queryset(), self.request.user)

# List Products by Category 
class ProductListByCategoryAV(ProductListMixin, generics.ListAPIView):
    """
    GET /products/category/<id>/: products of the category and all its subcategories.
    Same response as /products/list/ (paginated {count, next, previous, results}) and the
    same query params (is_available, city, min_price, max_price, search, ordering, page).
    Not used by the frontend, which calls /products/list/?category=<id>.
    """
    def base_queryset(self):
        ids = Category.ids_with_descendants(self.kwargs['category_id'])
        return product_queryset().filter(category_id__in=ids)

# List Products by City
class ProductListByCityAV(ProductListMixin, generics.ListAPIView):
    """
    GET /products/city/<id>/: products of one city. Same response and query params as
    /products/list/. Not used by the frontend, which calls /products/list/?city=<id>.
    """
    def base_queryset(self):
        return product_queryset().filter(city_id=self.kwargs['city_id'])

# List Categories 
class CategoryListAV(generics.ListAPIView):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer


# List Cities 
class CityListAV(generics.ListAPIView):
    queryset = City.objects.all()
    serializer_class = CitySerializer

# Add an image to a product (seller only) 

class ProductImageCreateAV(generics.CreateAPIView):
    serializer_class = ProductImageSerializer 
    permission_classes = [permissions.IsAuthenticated]

    def perform_create(self,serializer):
        product = get_object_or_404(Product,pk  = self.kwargs['pk'])

        if product.seller != self.request.user : 
            raise PermissionDenied("You can only add images to your own products.")
        if product.images.count() >= MAX_IMAGES_PER_PRODUCT:
            raise ValidationError({'image': [f'لا يمكن إضافة أكثر من {MAX_IMAGES_PER_PRODUCT} صور للمنتج.']})
        serializer.save(product=product)


# Change an image's position, or delete it (seller only)
class ProductImageDetailAV(generics.UpdateAPIView, generics.DestroyAPIView):
    queryset = ProductImage.objects.all()
    serializer_class = ProductImagePositionSerializer
    permission_classes = [permissions.IsAuthenticated, IsImageOwner]
    http_method_names = ['patch', 'delete', 'options']


# Like / unlike a product (logged-in users)
class ProductLikeAV(APIView):
    """POST likes the product, DELETE removes the like. Both return the new state."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, pk):
        product = get_object_or_404(Product, pk=pk)
        if product.seller == request.user:
            return Response(
                {'detail': 'لا يمكنك الإعجاب بمنتجك'},
                status=status.HTTP_400_BAD_REQUEST,
            )
        Like.objects.get_or_create(user=request.user, product=product)
        return Response(self._state(product, request.user))

    def delete(self, request, pk):
        product = get_object_or_404(Product, pk=pk)
        Like.objects.filter(user=request.user, product=product).delete()
        return Response(self._state(product, request.user))

    def _state(self, product, user):
        return {
            'is_liked': product.likes.filter(user=user).exists(),
            'likes_count': product.likes.count(),
        }


# Lowest / highest product price, for the price slider
class PriceRangeAV(APIView):
    def get(self, request):
        result = Product.objects.aggregate(min=Min('price'), max=Max('price'))
        return Response({
            'min': math.floor(result['min'] or 0),
            'max': math.ceil(result['max'] or 0),
        })
