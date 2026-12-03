import math
from django.shortcuts import render, get_object_or_404
from django.db.models import Count, Exists, OuterRef, Min, Max
from ..models import Product,Category, City, ProductImage, Like
from rest_framework import status,generics,mixins,permissions,filters
from rest_framework.exceptions import PermissionDenied
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.response import Response
from rest_framework.views import APIView
from .serializers import ProductSerializer,CategorySerializer, CitySerializer, ProductImageSerializer, ProductImagePositionSerializer
from .permissions import IsSellerOrReadOnly, IsImageOwner
from .filters import ProductFilter
from .pagination import ProductPagination
def with_likes(queryset, user):
    """Add likes_total, and liked_by_me for a logged-in user, to each product."""
    queryset = queryset.annotate(likes_total=Count('likes', distinct=True))
    if user.is_authenticated:
        queryset = queryset.annotate(
            liked_by_me=Exists(Like.objects.filter(product=OuterRef('pk'), user=user))
        )
    return queryset

# Product 
class ProductAV(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    generics.GenericAPIView
):
    queryset = Product.objects.select_related('seller', 'category', 'city') \
                              .prefetch_related('images', 'seller__ratings_given', 'seller__ratings_received')
    serializer_class = ProductSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    # search / filter / sort / pages
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = ProductFilter
    search_fields = ['title', 'description']
    ordering_fields = ['price', 'created_at']
    ordering = ['-id']
    pagination_class = ProductPagination

    def get_queryset(self):
        return with_likes(super().get_queryset(), self.request.user)

    def perform_create(self, serializer):
        serializer.save(seller=self.request.user)

    def get(self,request):
        return self.list(request)
    def post(self,request):
        return self.create(request)

# Product Detail
class ProductDetailAV(generics.RetrieveUpdateDestroyAPIView):
    queryset = Product.objects.select_related('seller', 'category', 'city') \
                              .prefetch_related('images', 'seller__ratings_given', 'seller__ratings_received')
    serializer_class = ProductSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly, IsSellerOrReadOnly]

    def get_queryset(self):
        return with_likes(super().get_queryset(), self.request.user)

# List Products by Category 
class ProductListByCategoryAV(generics.ListAPIView):
    queryset = Product.objects.all()
    serializer_class = ProductSerializer 
    def get_queryset(self):
        category_id = self.kwargs['category_id']
        return Product.objects.filter(category_id__in=Category.ids_with_descendants(category_id))

# List Products by City 
class ProductListByCityAV(generics.ListAPIView):
    queryset = Product.objects.all()
    serializer_class = ProductSerializer

    def get_queryset(self):
        city_id = self.kwargs['city_id']
        return Product.objects.filter(city_id=city_id)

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
