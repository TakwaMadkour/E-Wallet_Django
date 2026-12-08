# from django.shortcuts import render

from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import IsAdminRole, errors

from . import services
from .models import PolicyKey
from .serializers import PolicySerializer, PolicyUpdateSerializer, PolicyValueSerializer


class PolicyListView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    @extend_schema(tags=["Admin - Policies"], summary="List transaction limits and fees",
                   responses={200: PolicySerializer(many=True), **errors(401, 403)})
    def get(self, request):
        return Response(PolicySerializer(services.list_policies(actor=request.user), many=True).data)


class PolicyDetailView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    @extend_schema(
        tags=["Admin - Policies"], summary="Change a limit or fee",
        description="Valid keys: " +
        ", ".join(k.value for k in PolicyKey) + ". Every change is audited.",
        request=PolicyUpdateSerializer, responses={
            200: PolicyValueSerializer, **errors(400, 401, 403)},
    )
    def put(self, request, key):
        serializer = PolicyUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        policy = services.set_policy(
            actor=request.user, key=key, value=serializer.validated_data["value"],
            reason=serializer.validated_data.get("reason") or "Policy update")
        return Response(PolicyValueSerializer(policy).data)
