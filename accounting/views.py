# from django.shortcuts import render

from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.api import IsAdminRole, errors

from . import services
from .models import ReconciliationRun
from .serializers import ReconciliationRunSerializer, TrialBalanceSerializer


class TrialBalanceView(APIView):
    permission_classes = [IsAuthenticated, IsAdminRole]

    @extend_schema(tags=["Admin - Accounting"], summary="Trial balance (total debits must equal total credits)",
                   responses={200: TrialBalanceSerializer, **errors(401, 403)})
    def get(self, request):
        return Response(TrialBalanceSerializer(services.trial_balance(actor=request.user)).data)


@extend_schema_view(
    get=extend_schema(tags=["Admin - Accounting"], summary="List past reconciliation runs",
                      responses={200: ReconciliationRunSerializer(many=True), **errors(401, 403)}),
    post=extend_schema(
        tags=["Admin - Accounting"], summary="Run a reconciliation now",
        description="Checks that the wallet sub-ledger and the general ledger agree. Result: passed or failed.",
        request=None, responses={201: OpenApiResponse(ReconciliationRunSerializer), **errors(401, 403)}),
)
class ReconciliationListCreateView(ListAPIView):
    permission_classes = [IsAuthenticated, IsAdminRole]
    serializer_class = ReconciliationRunSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return ReconciliationRun.objects.none()
        return services.list_reconciliation_runs(actor=self.request.user)

    def post(self, request):
        run = services.run_reconciliation(actor=request.user)
        return Response(ReconciliationRunSerializer(run).data, status=status.HTTP_201_CREATED)
