from django.urls import path
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from .views import ListUserByRatingAV, RatingListAV, UserDetailAV, UserListAV,RegisterAV,MeAV,ChangePasswordAV

urlpatterns = [
    path('list/',UserListAV.as_view(),name = 'user-list'),
    path('users/<int:pk>/', UserDetailAV.as_view(), name='user-detail'),
    path('ratings/',RatingListAV.as_view(),name = 'rating-list'),
    path('ratings/<int:rating>/', ListUserByRatingAV.as_view(), name='list-users-by-rating'),

    # Authentication :
    path('register/', RegisterAV.as_view(),name='register'),
    path('login/', TokenObtainPairView.as_view(),name='login'),
    path('token/refresh/',TokenRefreshView.as_view(),name='token-refresh'),
    path('me/',MeAV.as_view(),name='me'),
    path('me/password/',ChangePasswordAV.as_view(),name='me-password'),

]