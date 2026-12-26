# from django.shortcuts import render

from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import IsAdminRole, errors

from . import services
from .models import PolicyKey
from .serializers import (CustomPolicySerializer, CustomPolicyUpdateSerializer,
                          PolicySerializer, PolicyUpdateSerializer,
                          PolicyValueSerializer)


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


class CustomPolicyListView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    @extend_schema(tags=["Admin - Policies"], summary="List admin-created rules",
                   responses={200: CustomPolicySerializer(many=True), **errors(401, 403)})
    def get(self, request):
        policies = services.list_custom_policies(actor=request.user)
        return Response(CustomPolicySerializer(policies, many=True).data)

    @extend_schema(tags=["Admin - Policies"], summary="Create a rule",
                   request=CustomPolicySerializer,
                   responses={201: CustomPolicySerializer, **errors(400, 401, 403)})
    def post(self, request):
        serializer = CustomPolicySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        policy = services.create_custom_policy(
            actor=request.user, **serializer.validated_data)
        return Response(CustomPolicySerializer(policy).data, status=201)


class CustomPolicyDetailView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    @extend_schema(tags=["Admin - Policies"], summary="Change or switch off a rule",
                   request=CustomPolicyUpdateSerializer,
                   responses={200: CustomPolicySerializer, **errors(400, 401, 403)})
    def patch(self, request, policy_id):
        serializer = CustomPolicyUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        policy = services.update_custom_policy(
            actor=request.user, policy_id=policy_id, **serializer.validated_data)
        return Response(CustomPolicySerializer(policy).data)
