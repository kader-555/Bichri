from rest_framework import serializers
from ..models import User,Rating
from django.contrib.auth.password_validation import validate_password
from products.models import Like
# from rest_framework.response import Response

class RatingSerializer(serializers.ModelSerializer):
    reviewer_id = serializers.PrimaryKeyRelatedField(read_only=True)
    seller_id = serializers.PrimaryKeyRelatedField(
        queryset = User.objects.all()
    )

    class Meta:
        model = Rating
        fields = '__all__'

    def validate(self, attrs):
        reviewer = self.context['request'].user
        seller = attrs.get('seller_id')
        if reviewer == seller:
            raise serializers.ValidationError(
                {"seller_id": "لا يمكنك تقييم نفسك"}
            )
        if Rating.objects.filter(reviewer_id=reviewer, seller_id=seller).exists():
            raise serializers.ValidationError(
                {"seller_id": "لقد قمت بتقييم هذا البائع من قبل"}
            )
        return attrs
class UserSerializer(serializers.ModelSerializer):
    ratings_given = RatingSerializer(many = True,read_only = True)
    ratings_received = RatingSerializer(many = True,read_only = True)
    class Meta : 
        model = User 
        fields = ['id', 'username', 'first_name', 'last_name', 'phone_number', 'whatsapp_number', 'date_joined', 'image','ratings_given','ratings_received']



class RegisterSerializer(serializers.ModelSerializer) :
    password = serializers.CharField(write_only= True, min_length=8)

    class Meta : 
        model = User
        fields = ['username', 'email', 'password', 'first_name', 'last_name', 'phone_number', 'whatsapp_number']

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)

    def validate_password(self,value):
        validate_password(value)
        return value 

class MeSerializer(serializers.ModelSerializer):
    # Total likes received on all of the user's products.
    likes_received = serializers.SerializerMethodField()

    class Meta:
        model = User
        read_only_fields = ['id','username','date_joined']
        fields = ['id', 'username', 'email', 'first_name', 'last_name',
                  'phone_number', 'whatsapp_number', 'date_joined', 'image', 'likes_received']

    def get_likes_received(self, obj):
        return Like.objects.filter(product__seller=obj).count()