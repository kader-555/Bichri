from django.shortcuts import render, get_object_or_404
from ..models import Product,Category, City, ProductImage
from rest_framework import status,generics,mixins,permissions,filters
from rest_framework.exceptions import PermissionDenied
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.response import Response
from rest_framework.views import APIView
from .serializers import ProductSerializer,CategorySerializer, CitySerializer, ProductImageSerializer
from .permissions import IsSellerOrReadOnly, IsImageOwner
from .filters import ProductFilter
from .pagination import ProductPagination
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

# List Products by Category 
class ProductListByCategoryAV(generics.ListAPIView):
    queryset = Product.objects.all()
    serializer_class = ProductSerializer 
    def get_queryset(self):
        category_id = self.kwargs['category_id']
        return Product.objects.filter(category_id = category_id)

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


# Delete an image (seller only)
class ProductImageDeleteAV(generics.DestroyAPIView):
    queryset = ProductImage.objects.all()
    permission_classes = [permissions.IsAuthenticated, IsImageOwner]
