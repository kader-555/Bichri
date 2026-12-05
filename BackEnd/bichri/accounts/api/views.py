from rest_framework_simplejwt.views import TokenObtainPairView
from .serializers import RatingSerializer, SellerProfileSerializer, PublicUserSerializer, RegisterSerializer, MeSerializer, ChangePasswordSerializer
from ..models import Rating, User 
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import generics, permissions, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.throttling import ScopedRateThrottle


class UserListAV(APIView):
    # Not used by the frontend. Logged-in users only, and without contact numbers.
    permission_classes = [permissions.IsAuthenticated]

    def get(self,request):
        users = User.objects.all()
        serializer = PublicUserSerializer(users, many= True)
        return Response(serializer.data)

class RatingListAV(generics.ListCreateAPIView):
    queryset = Rating.objects.all()
    serializer_class = RatingSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]

    def perform_create(self, serializer):
        serializer.save(reviewer_id=self.request.user)
        
class ListUserByRatingAV(APIView):
    def get(self, request, rating):
        if rating < 1 or rating > 5:
            return Response({"error": "Rating must be between 1 and 5."}, status=400)
        users = User.objects.filter(ratings_received__score=rating).distinct()
        serializer = PublicUserSerializer(users, many=True)
        return Response(serializer.data)

class UserDetailAV(generics.RetrieveAPIView):
    """GET /accounts/users/<id>/: public seller profile with its ratings."""
    queryset = User.objects.all()
    serializer_class = SellerProfileSerializer

class LoginAV(TokenObtainPairView):
    """POST /accounts/login/: JWT login, limited per client IP (see DEFAULT_THROTTLE_RATES['login'])."""
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'login'


class RegisterAV(generics.CreateAPIView):
    serializer_class = RegisterSerializer 
    permission_classes = [permissions.AllowAny]


class MeAV(APIView):
    permission_classes = [permissions.IsAuthenticated]
    # JSON for the profile fields, multipart for the image upload.
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get(self,request):
        serializer = MeSerializer(request.user, context={'request' : request})
        return Response(serializer.data)

    def patch(self,request):
        serializer = MeSerializer(request.user, data=request.data, partial= True, context={'request' : request})
        serializer.is_valid(raise_exception = True)
        serializer.save()
        return Response(serializer.data)


class ChangePasswordAV(APIView):
    """POST /accounts/me/password/ {old_password, new_password}."""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'detail': 'تم تغيير كلمة المرور بنجاح.'}, status=status.HTTP_200_OK)
