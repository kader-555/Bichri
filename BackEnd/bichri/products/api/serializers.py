from rest_framework import serializers
from ..models import Category, City, Product,ProductImage
from accounts.api.serializers import UserSerializer



class CategorySerializer(serializers.ModelSerializer):
    class Meta: 
        model = Category 
        fields = '__all__'

class CitySerializer(serializers.ModelSerializer):
    class Meta: 
        model = City
        fields = '__all__'
        
class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        exclude = ['product']

class ProductImagePositionSerializer(serializers.ModelSerializer):
    """PATCH /products/images/<id>/: only the position can change."""
    class Meta:
        model = ProductImage
        fields = ['id', 'image', 'position']
        read_only_fields = ['id', 'image']

class ProductSerializer(serializers.ModelSerializer):
    seller = UserSerializer(read_only=True)
    category = CategorySerializer(read_only=True)
    city = CitySerializer(read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)
    likes_count = serializers.SerializerMethodField()
    is_liked = serializers.SerializerMethodField()

    category_id = serializers.PrimaryKeyRelatedField(
        queryset = Category.objects.all(),
        source='category',
        write_only= True 
    )
    city_id = serializers.PrimaryKeyRelatedField(
        queryset = City.objects.all(),
        source = 'city',
        write_only = True 
    )

    class Meta : 
        model = Product
        fields = '__all__'
        
    def get_likes_count(self, obj):
        # Annotated by the product views (one query); counted here otherwise.
        if hasattr(obj, 'likes_total'):
            return obj.likes_total
        return obj.likes.count()

    def get_is_liked(self, obj):
        if hasattr(obj, 'liked_by_me'):
            return obj.liked_by_me
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        return bool(user and user.is_authenticated and obj.likes.filter(user=user).exists())

    def validate_price(self,value):
        if value <= 0:
            raise serializers.ValidationError("Price must be greater than zero.")
        return value