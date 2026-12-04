from django.utils import timezone
from rest_framework import generics, permissions

from ..models import Promotion
from .serializers import PromotionSerializer


class PromotionListAV(generics.ListAPIView):
    """Active banners whose date window contains "now", ordered by position, newest first."""

    serializer_class = PromotionSerializer
    permission_classes = [permissions.AllowAny]
    authentication_classes = []  # public: an expired token must not cause a 401
    pagination_class = None      # always a plain list, even if a default paginator is added later

    def get_queryset(self):
        now = timezone.now()
        return (
            Promotion.objects
            .filter(is_active=True, start_date__lte=now, end_date__gt=now)
            .select_related('seller')
            .order_by('position', '-created_at')
        )
