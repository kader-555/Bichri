from rest_framework import serializers
from ..models import Category, City, Product,ProductImage
from accounts.api.serializers import PublicUserSerializer

# Product photo rules (the frontend has the same limits).
PRODUCT_IMAGE_MAX_SIZE = 5 * 1024 * 1024  # 5 MB
PRODUCT_IMAGE_FORMATS = {'JPEG', 'PNG', 'WEBP'}  # detected by Pillow, not from the file name
MAX_IMAGES_PER_PRODUCT = 8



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
        extra_kwargs = {
            'image': {'error_messages': {
                'required': 'اختر صورة.',
                'invalid': 'الملف المرسل ليس صورة.',
                'invalid_image': 'الملف المرسل ليس صورة صالحة.',
                'empty': 'الملف المرسل فارغ.',
            }},
        }

    def validate_image(self, value):
        if value.size > PRODUCT_IMAGE_MAX_SIZE:
            raise serializers.ValidationError('حجم الصورة يجب ألا يتجاوز 5 ميغابايت.')
        # Django's ImageField has already opened the file with Pillow.
        image = getattr(value, 'image', None)
        if image is None or image.format not in PRODUCT_IMAGE_FORMATS:
            raise serializers.ValidationError('صيغة الصورة غير مدعومة. استخدم JPG أو PNG أو WEBP.')
        return value

class ProductSellerSerializer(PublicUserSerializer):
    """
    The seller inside a product. Lighter than the public profile: no ratings_given (the
    frontend never reads it there), plus the average and count so a client does not
    have to compute them. ratings_received stays: the frontend still uses it.
    Uses the prefetched ratings (see products.api.views.product_queryset): no extra query.
    """
    ratings_average = serializers.SerializerMethodField()
    ratings_count = serializers.SerializerMethodField()

    class Meta(PublicUserSerializer.Meta):
        fields = [f for f in PublicUserSerializer.Meta.fields if f != 'ratings_given'] + [
            'ratings_average', 'ratings_count',
        ]

    def get_ratings_count(self, obj):
        return len(obj.ratings_received.all())

    def get_ratings_average(self, obj):
        scores = [rating.score for rating in obj.ratings_received.all()]
        return round(sum(scores) / len(scores), 2) if scores else None


class ProductImagePositionSerializer(serializers.ModelSerializer):
    """PATCH /products/images/<id>/: only the position can change."""
    class Meta:
        model = ProductImage
        fields = ['id', 'image', 'position']
        read_only_fields = ['id', 'image']

class ProductSerializer(serializers.ModelSerializer):
    seller = ProductSellerSerializer(read_only=True)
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