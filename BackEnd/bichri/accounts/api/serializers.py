import re

from rest_framework import serializers
from ..models import User,Rating
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import translation
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from products.models import Like

# Profile image rules.
AVATAR_MAX_SIZE = 3 * 1024 * 1024  # 3 MB
AVATAR_FORMATS = {'JPEG', 'PNG', 'WEBP'}  # formats detected by Pillow (not the file name)
PHONE_RE = re.compile(r'^\d{8}$')


class PhoneNumberField(serializers.CharField):
    """Mauritanian phone number: exactly 8 digits. Empty means "no number" (null)."""

    def __init__(self, **kwargs):
        kwargs.setdefault('required', False)
        kwargs.setdefault('allow_null', True)
        kwargs.setdefault('allow_blank', True)
        super().__init__(**kwargs)

    def run_validation(self, data=serializers.empty):
        # CharField returns '' for blank input without calling to_internal_value,
        # so turn it into None here: no number is stored as null, never ''.
        value = super().run_validation(data)
        return None if value == '' else value

    def to_internal_value(self, data):
        value = super().to_internal_value(data).replace(' ', '')
        if value == '':
            return None
        if not PHONE_RE.match(value):
            raise serializers.ValidationError('يجب أن يتكون الرقم من 8 أرقام.')
        return value
# from rest_framework.response import Response

class RatingSerializer(serializers.ModelSerializer):
    reviewer_id = serializers.PrimaryKeyRelatedField(read_only=True)
    seller_id = serializers.PrimaryKeyRelatedField(
        queryset = User.objects.all()
    )
    reviewer_name = serializers.SerializerMethodField()

    def get_reviewer_name(self, obj):
        # Shown under each comment. Falls back to the username when no name is set.
        full_name = f"{obj.reviewer_id.first_name} {obj.reviewer_id.last_name}".strip()
        return full_name or obj.reviewer_id.username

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
class PublicUserSerializer(serializers.ModelSerializer):
    """
    A user as anyone (even logged out) may see it: no phone or WhatsApp number.
    Contact numbers are only returned to their owner (MeSerializer).
    """
    ratings_given = RatingSerializer(many = True,read_only = True)
    ratings_received = RatingSerializer(many = True,read_only = True)
    class Meta : 
        model = User 
        fields = ['id', 'username', 'first_name', 'last_name', 'date_joined', 'image','ratings_given','ratings_received']


class SellerProfileSerializer(PublicUserSerializer):
    """Public profile page: the usual fields plus the totals shown in the stats."""
    likes_received = serializers.SerializerMethodField()
    products_count = serializers.SerializerMethodField()

    class Meta(PublicUserSerializer.Meta):
        fields = PublicUserSerializer.Meta.fields + ['likes_received', 'products_count']

    def get_likes_received(self, obj):
        return Like.objects.filter(product__seller=obj).count()

    def get_products_count(self, obj):
        return obj.products.count()


class RegisterSerializer(serializers.ModelSerializer) :
    password = serializers.CharField(write_only= True, min_length=8)
    phone_number = PhoneNumberField()
    whatsapp_number = PhoneNumberField()

    class Meta : 
        model = User
        fields = ['username', 'email', 'password', 'first_name', 'last_name', 'phone_number', 'whatsapp_number']

    def create(self, validated_data):
        return User.objects.create_user(**validated_data)

    def validate(self, attrs):
        # Django's password validators, with the user's data so the similarity check
        # (password too close to the username / email / name) runs. Arabic messages,
        # same as ChangePasswordSerializer.
        candidate = User(
            username=attrs.get('username', ''),
            email=attrs.get('email', ''),
            first_name=attrs.get('first_name', ''),
            last_name=attrs.get('last_name', ''),
        )
        with translation.override('ar'):
            try:
                validate_password(attrs['password'], candidate)
            except DjangoValidationError as error:
                raise serializers.ValidationError({'password': list(error.messages)})
        return attrs

class MeSerializer(serializers.ModelSerializer):
    # Total likes received on all of the user's products.
    likes_received = serializers.SerializerMethodField()
    phone_number = PhoneNumberField()
    whatsapp_number = PhoneNumberField()

    class Meta:
        model = User
        read_only_fields = ['id','username','date_joined']
        fields = ['id', 'username', 'email', 'first_name', 'last_name',
                  'phone_number', 'whatsapp_number', 'date_joined', 'image', 'likes_received']
        extra_kwargs = {
            'email': {'error_messages': {'invalid': 'أدخل بريدًا إلكترونيًا صحيحًا.'}},
            'image': {'error_messages': {
                'invalid': 'الملف المرسل ليس صورة.',
                'invalid_image': 'الملف المرسل ليس صورة صالحة.',
                'empty': 'الملف المرسل فارغ.',
            }},
        }

    def get_likes_received(self, obj):
        return Like.objects.filter(product__seller=obj).count()

    def validate_image(self, value):
        # null / empty = remove the image.
        if not value:
            return None
        if value.size > AVATAR_MAX_SIZE:
            raise serializers.ValidationError('حجم الصورة يجب ألا يتجاوز 3 ميغابايت.')
        # Django's ImageField has already opened the file with Pillow.
        image = getattr(value, 'image', None)
        if image is None or image.format not in AVATAR_FORMATS:
            raise serializers.ValidationError('صيغة الصورة غير مدعومة. استخدم JPG أو PNG أو WEBP.')
        return value

    def update(self, instance, validated_data):
        old_image = instance.image.name if instance.image else None
        instance = super().update(instance, validated_data)
        # Delete the old file from disk when the image was replaced or removed.
        if 'image' in validated_data and old_image and old_image != (instance.image.name or None):
            instance.image.storage.delete(old_image)
        return instance


class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_old_password(self, value):
        if not self.context['request'].user.check_password(value):
            raise serializers.ValidationError('كلمة المرور الحالية غير صحيحة.')
        return value

    def validate(self, attrs):
        user = self.context['request'].user
        if attrs['old_password'] == attrs['new_password']:
            raise serializers.ValidationError(
                {'new_password': 'كلمة المرور الجديدة يجب أن تختلف عن الحالية.'}
            )
        # Django's password validators, with their Arabic messages.
        with translation.override('ar'):
            try:
                validate_password(attrs['new_password'], user)
            except DjangoValidationError as error:
                raise serializers.ValidationError({'new_password': list(error.messages)})
        return attrs

    def save(self, **kwargs):
        user = self.context['request'].user
        user.set_password(self.validated_data['new_password'])
        user.save(update_fields=['password'])
        end_all_sessions(user)
        return user


def end_all_sessions(user):
    """
    Blacklists every refresh token of the user, so all sessions (other devices included)
    must log in again once their access token expires (30 min at most).
    Tokens issued before the blacklist app was installed are not tracked and expire on their own.
    """
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)
