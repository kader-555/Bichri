from rest_framework import permissions


class IsSellerOrReadOnly(permissions.BasePermission):
    """Anyone can read; only the product's seller can edit or delete it."""

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.seller == request.user

class IsImageOwner(permissions.BasePermission):
    """Only the seller of the image's product can delete it."""

    def has_object_permission(self,request,view,obj) : 
        return obj.product.seller == request.user

    