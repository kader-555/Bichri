from rest_framework import serializers

from accounts.models import User
from ..models import Promotion


class PromotionSellerSerializer(serializers.ModelSerializer):
    """Public seller chip on a banner. Deliberately minimal: no phone or WhatsApp numbers."""

    class Meta:
        model = User
        fields = ['id', 'username', 'first_name', 'last_name', 'image']


class PromotionSerializer(serializers.ModelSerializer):
    seller = PromotionSellerSerializer(read_only=True)

    class Meta:
        model = Promotion
        fields = ['id', 'image', 'mobile_image', 'button_text', 'seller']
