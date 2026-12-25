<template>
    <div class="payment-view">
        <div class="header-banner">
            <h1>订单支付</h1>
            <div class="order-status" v-if="order" :class="statusClass">{{ orderStatusText }}</div>
        </div>

        <div class="payment-container">
            <div v-if="isLoading" class="loading-container">
                <div class="loading-spinner">
                    <i class="el-icon-loading"></i>
                </div>
                <p>正在加载订单信息...</p>
            </div>

            <div v-else-if="!order" class="error-container">
                <i class="el-icon-warning-outline"></i>
                <h2>未找到订单</h2>
                <p>抱歉，无法找到该订单信息或您没有权限查看。</p>
                <el-button type="primary" @click="goToOrderList">返回订单列表</el-button>
            </div>

            <div v-else class="payment-content">
                <div class="order-summary">
                    <h2>订单信息</h2>
                    <div class="order-info">
                        <div class="info-item">
                            <span class="label">订单号:</span>
                            <span class="value">{{ order.orderNumber }}</span>
                        </div>
                        <div class="info-item">
                            <span class="label">支付金额:</span>
                            <span class="value price">¥{{ order.totalAmount.toFixed(2) }}</span>
                        </div>
                    </div>
                </div>

                <el-alert v-if="order.status === 'pending' && expired" type="warning" show-icon
                    :closable="false" title="支付时间已过，请返回订单查看最新状态。" />
                <el-alert v-else-if="order.status === 'pending' && !demo" type="warning" show-icon
                    :closable="false" title="当前未接入在线支付渠道，请勿转账。" />
                <div v-if="canPay" class="payment-methods">
                    <el-alert type="info" title="仅用于演示，将更新本地订单和支付记录，不会发起真实扣款。" :closable="false" show-icon />
                    <h3>选择演示支付方式</h3>
                    <el-radio-group v-model="paymentMethod">
                        <el-radio value="alipay">
                            <div class="payment-option">
                                <el-icon><Wallet /></el-icon>
                                <span>支付宝</span>
                            </div>
                        </el-radio>
                        <el-radio value="wechat">
                            <div class="payment-option">
                                <el-icon><ChatDotRound /></el-icon>
                                <span>微信支付</span>
                            </div>
                        </el-radio>
                        <el-radio value="creditcard">
                            <div class="payment-option">
                                <el-icon><CreditCard /></el-icon>
                                <span>信用卡</span>
                            </div>
                        </el-radio>
                    </el-radio-group>
                </div>

                <div v-if="canPay" class="payment-tips">
                    <p v-if="order.deadline">剩余支付时间 {{ timeLeft }}</p>
                    <el-button type="primary" :loading="paying" :disabled="!paymentMethod"
                        @click="confirmDemo" class="payment-button">
                        确认演示支付 ¥{{ order.totalAmount.toFixed(2) }}
                    </el-button>
                </div>

                <div v-if="paymentSuccess" class="payment-success">
                    <i class="el-icon-success success-icon"></i>
                    <h2>{{ demo ? '演示支付已完成' : '订单已付款' }}</h2>
                    <p v-if="demo">订单状态已更新，未实际扣款。</p>
                    <div class="success-actions">
                        <el-button v-if="returnQuery" type="primary" @click="$router.push({ name: 'flights', query: returnQuery })">继续预订返程</el-button>
                        <el-button :type="returnQuery ? 'default' : 'primary'" @click="goToOrderDetail">查看订单详情</el-button>
                        <el-button @click="goToHome">返回首页</el-button>
                    </div>
                </div>

                <div v-if="!paymentSuccess" class="actions">
                    <el-button @click="goBack">返回</el-button>
                    <el-button v-if="!canPay" type="primary" @click="goToOrderDetail">
                        查看订单详情
                    </el-button>
                </div>
            </div>
        </div>
    </div>
</template>

<script>
import api from '@/services/api'
import { Wallet, ChatDotRound, CreditCard } from '@element-plus/icons-vue'

export default {
    name: 'PaymentView',
    components: {
        Wallet,
        ChatDotRound,
        CreditCard
    },
    data() {
        return {
            isLoading: true,
            order: null,
            paymentMethod: '',
            paying: false,
            timer: null,
            now: Date.now(),
            returnQuery: null
        };
    },
    computed: {
        demo() { return this.order?.mode === 'demo' },
        expired() { return this.order?.deadline != null && this.now >= this.order.deadline },
        canPay() { return this.demo && this.order?.status === 'pending' && !this.expired },
        paymentSuccess() { return ['paid', 'completed'].includes(this.order?.status) },
        timeLeft() {
            const seconds = Math.max(0, Math.ceil((this.order.deadline - this.now) / 1000))
            return Math.floor(seconds / 60) + ' 分 ' + seconds % 60 + ' 秒'
        },
        orderStatusText() {
            if (!this.order) return '';

            const statusMap = {
                'pending': '待支付',
                'paid': '已支付',
                'ticketed': '已出票',
                'completed': '已完成',
                'canceled': '已取消',
                'refunded': '已退款'
            };

            if (this.order.status === 'pending' && this.expired) return '支付已超时';
            return statusMap[this.order.status] || '未知状态';
        },
        statusClass() {
            if (!this.order) return '';

            const classMap = {
                'pending': 'status-pending',
                'paid': 'status-paid',
                'ticketed': 'status-ticketed',
                'completed': 'status-completed',
                'canceled': 'status-cancelled',
                'refunded': 'status-refunded'
            };

            return classMap[this.order.status] || '';
        }
    },
    watch: {
        '$route.params.orderId': { immediate: true, handler() { this.fetchOrderDetail() } }
    },
    beforeUnmount() { clearInterval(this.timer) },
    methods: {
        async fetchOrderDetail() {
            const orderId = this.$route.params.orderId
            if (!orderId) return
            clearInterval(this.timer)
            this.order = null
            this.paymentMethod = ''
            this.returnQuery = null
            this.isLoading = true
            try {
                const data = await api.orders.getDetail(orderId)
                if (this.$route.params.orderId !== orderId) return
                this.now = Date.now()
                this.order = {
                    id: data.id, orderNumber: data.order_number, mode: data.payment_mode,
                    totalAmount: Number(data.total_amount ?? data.total_price),
                    deadline: data.expires_at ? this.now + Number(data.remaining_time) * 1000 : null,
                    status: data.status
                }
                if (this.canPay && this.order.deadline) {
                    this.timer = setInterval(() => {
                        this.now = Date.now()
                        if (!this.canPay) {
                            clearInterval(this.timer)
                            if (this.expired && this.order?.status === 'pending' && !this.paying) this.fetchOrderDetail()
                        }
                    }, 1000)
                }
                const valid = data.tickets.filter(item => item.status === 'valid')
                const ticket = valid[0]
                if (this.$route.query.returnDate && ticket) {
                    this.returnQuery = {
                        from: ticket.arrival_city, to: ticket.departure_city,
                        date: this.$route.query.returnDate, after: ticket.arrival_time,
                        passengers: valid.length, cabin: ticket.cabin_class
                    }
                }
            } catch { /* 错误由拦截器及页面显示 */ }
            finally { if (this.$route.params.orderId === orderId) this.isLoading = false }
        },

        async confirmDemo() {
            if (this.paying || !this.canPay || !this.paymentMethod) return
            this.paying = true
            const order = this.order
            try {
                const result = await api.orders.pay(order.id, { payment_method: this.paymentMethod })
                if (this.order === order) order.status = result.status
            } catch {
                if (this.order === order) await this.fetchOrderDetail()
            } finally { this.paying = false }
        },

        goToOrderDetail() {
            this.$router.push({
                name: 'orderDetail',
                params: { orderId: this.order.id }
            });
        },

        goBack() {
            this.$router.go(-1);
        },

        goToOrderList() {
            this.$router.push('/orders');
        },

        goToHome() {
            this.$router.push('/');
        }
    }
};
</script>

<style scoped>
.payment-view {
    padding: 20px 40px;
    background-color: #f5f7fa;
    width: 100%;
    box-sizing: border-box;
}

.header-banner {
    background: linear-gradient(135deg, #00468c, #0076c6);
    color: white;
    padding: 25px;
    border-radius: 8px;
    margin-bottom: 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    box-shadow: 0 4px 12px rgba(0, 71, 140, 0.15);
}

.header-banner h1 {
    margin: 0;
    font-size: 24px;
    font-weight: 600;
}

.order-status {
    padding: 6px 12px;
    border-radius: 20px;
    font-size: 14px;
    font-weight: 500;
}

.status-pending {
    background-color: #fff8e1;
    color: #f57c00;
}

.status-paid {
    background-color: #e3f2fd;
    color: #1976d2;
}

.status-ticketed {
    background-color: #e8f5e9;
    color: #2e7d32;
}

.status-completed {
    background-color: #e8f5e9;
    color: #2e7d32;
}

.status-cancelled {
    background-color: #fafafa;
    color: #757575;
}

.status-refunded {
    background-color: #ffebee;
    color: #c62828;
}

.payment-container {
    width: 100%;
    padding: 20px 40px;
    background-color: white;
    box-sizing: border-box;
    border-radius: 8px;
    padding: 30px;
    box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
}

.loading-container,
.error-container {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 50px 0;
    text-align: center;
}

.loading-spinner {
    font-size: 40px;
    color: #0076c6;
    margin-bottom: 20px;
}

.error-container i {
    font-size: 60px;
    color: #f44336;
    margin-bottom: 20px;
}

.payment-content {
    padding: 20px 0;
}

.order-summary {
    margin-bottom: 30px;
}

.order-summary h2 {
    margin-top: 0;
    margin-bottom: 20px;
    font-size: 20px;
    color: #333;
}

.order-info {
    background-color: #f9f9f9;
    border-radius: 8px;
    padding: 20px;
}

.info-item {
    display: flex;
    justify-content: space-between;
    margin-bottom: 10px;
}

.info-item:last-child {
    margin-bottom: 0;
}

.label {
    color: #666;
}

.value {
    font-weight: 500;
    color: #333;
}

.price {
    color: #f44336;
    font-weight: 600;
}

.payment-methods {
    margin: 30px 0;
    padding: 20px;
    background-color: #f5f5f5;
    border-radius: 8px;
}

.payment-methods h3 {
    margin-top: 0;
    margin-bottom: 20px;
    font-size: 16px;
}

.payment-option {
    display: flex;
    align-items: center;
    gap: 8px;
}

.payment-option img {
    border-radius: 4px;
}

.payment-methods h3 { margin-top: 18px; }

.payment-tips {
    color: #666;
    margin-bottom: 20px;
}

.payment-button {
    margin-top: 20px;
}

.payment-success {
    text-align: center;
    padding: 40px 0;
}

.success-icon {
    font-size: 60px;
    color: #4caf50;
    margin-bottom: 20px;
}

.success-actions {
    flex-wrap: wrap;
    margin-top: 30px;
    display: flex;
    justify-content: center;
    gap: 20px;
}

.actions {
    margin-top: 30px;
    display: flex;
    justify-content: center;
    gap: 20px;
}

@media (max-width: 768px) {
    .payment-container {
        padding: 20px;
    }

    .header-banner {
        flex-direction: column;
        align-items: flex-start;
    }

    .order-status {
        margin-top: 10px;
    }

    .success-actions {
        flex-direction: column;
        gap: 10px;
    }
}
</style>