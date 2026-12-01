from django.shortcuts import render
from .serializers import RatingSerializer, UserSerializer, RegisterSerializer, MeSerializer
from ..models import Rating, User 
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import generics, permissions


class UserListAV(APIView):
    def get(self,request):
        users = User.objects.all()
        serializer = UserSerializer(users, many= True)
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
        serializer = UserSerializer(users, many=True)
        return Response(serializer.data)

class RegisterAV(generics.CreateAPIView):
    serializer_class = RegisterSerializer 
    permission_classes = [permissions.AllowAny]


class MeAV(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self,request):
        serializer = MeSerializer(request.user, context={'request' : request})
        return Response(serializer.data)

    def patch(self,request):
        serializer = MeSerializer(request.user, data=request.data, partial= True, context={'request' : request})
        serializer.is_valid(raise_exception = True)
        serializer.save()
        return Response(serializer.data)