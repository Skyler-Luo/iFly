"""模拟支付接口。"""
from django.shortcuts import get_object_or_404
from rest_framework import permissions, serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from booking.models import Order
from core.mixins import OrderOwnedQuerySetMixin
from .models import Payment
from .serializers import PaymentSerializer
from .services import cancel_order, initiate_payment, pay_order


class PaymentViewSet(OrderOwnedQuerySetMixin, viewsets.ReadOnlyModelViewSet):
    queryset = Payment.objects.select_related('order').order_by('-pk')
    serializer_class = PaymentSerializer
    permission_classes = [permissions.IsAuthenticated]

    @action(detail=False, methods=['post'])
    def initiate(self, request):
        order_id = serializers.IntegerField(min_value=1, max_value=2**63-1).run_validation(
            request.data.get('order')
        )
        method = serializers.ChoiceField(choices=Payment.PAY_METHOD_CHOICES).run_validation(
            request.data.get('method')
        )
        order = get_object_or_404(Order, id=order_id, user=request.user)
        payment = initiate_payment(order, method)
        return Response({'payment_id': payment.id, 'order_number': order.order_number})

    @action(detail=True, methods=['post'])
    def callback(self, request, pk=None):
        """模拟成功回调，仅允许已认证的订单所有者或管理员操作。"""
        payment = self.get_object()
        if request.data.get('status') != 'success':
            raise serializers.ValidationError({'detail': '回调状态无效'})
        tx_id = serializers.CharField(max_length=100).run_validation(
            request.data.get('transaction_id')
        )
        pay_order(payment.order, transaction_id=tx_id)
        return Response({'detail': 'callback processed'})

    @action(detail=True, methods=['post'])
    def refund(self, request, pk=None):
        payment = self.get_object()
        if payment.status != 'success':
            raise serializers.ValidationError({'detail': '支付未成功，无法退款'})
        cancel_order(payment.order, refund=True, amount=payment.amount)
        return Response({'detail': 'refund done'})
