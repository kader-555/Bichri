from django.urls import path

from .views import PromotionListAV

urlpatterns = [
    path('', PromotionListAV.as_view(), name='promotion-list'),
]
