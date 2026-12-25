<template>
    <div class="order-detail-view">
        <div class="header-banner">
            <h1>订单详情</h1>
            <div class="order-status" :class="statusClass">{{ orderStatusText }}</div>
        </div>

        <div class="order-container" v-if="order">
            <div class="order-header">
                <div class="order-id">
                    <span class="label">订单编号:</span>
                    <span class="value">{{ order.orderNumber }}</span>
                </div>
                <div class="order-time">
                    <span class="label">下单时间:</span>
                    <span class="value">{{ formatDate(order.createdAt) }}</span>
                </div>
                <div class="actions">
                    <el-button type="primary" size="small" @click="printOrder">
                        <i class="el-icon-printer"></i> 打印订单
                    </el-button>
                    <el-button v-if="order.status === 'pending'" type="danger" plain size="small"
                        @click="showCancelDialog">
                        取消订单
                    </el-button>
                </div>
            </div>

            <div class="section-card">
                <div class="section-title">
                    <i class="el-icon-info"></i>
                    <span>订单状态</span>
                </div>
                <div class="status-timeline">
                    <el-alert v-if="['canceled', 'refunded'].includes(order.status)" :closable="false"
                        :title="'订单' + orderStatusText" :description="order.cancelReason" type="info" />
                    <el-steps v-else :active="getStatusStep()" finish-status="success" align-center>
                        <el-step title="订单提交" :description="formatDateTime(order.createdAt)"></el-step>
                        <el-step title="支付完成"
                            :description="order.paidAt ? formatDateTime(order.paidAt) : '等待支付'"></el-step>
                        <el-step title="出票完成"
                            :description="order.ticketedAt ? formatDateTime(order.ticketedAt) : (getStatusStep() >= 3 ? '已出票' : '等待出票')"></el-step>
                        <el-step title="行程完成"
                            :description="order.completedAt ? formatDateTime(order.completedAt) : (order.status === 'completed' ? '已完成' : '等待出行')"></el-step>
                    </el-steps>
                </div>
            </div>

            <div class="section-card">
                <div class="section-title">
                    <i class="el-icon-tickets"></i>
                    <span>航班信息</span>
                </div>
                <div class="flight-cards">
                    <div class="flight-card" v-for="(ticket, index) in order.tickets" :key="index">
                        <div class="flight-header">
                            <div class="airline">
                                <div class="airline-icon">
                                    <span class="plane-svg"></span>
                                </div>
                                <div class="airline-info">
                                    <div class="airline-name">{{ ticket.flight?.airlineName || '未知航空' }}</div>
                                    <div class="flight-number">{{ ticket.flight?.flightNumber || '未知航班' }}</div>
                                </div>
                            </div>
                            <div class="flight-status"
                                :class="getFlightStatusClass(ticket.flight?.status)">
                                {{ getFlightStatusText(ticket.flight?.status) }}
                            </div>
                        </div>

                        <div class="flight-journey">
                            <div class="departure">
                                <div class="time">{{ formatTime(ticket.flight?.departureTime) || '--:--' }}</div>
                                <div class="date">{{ formatDate(ticket.flight?.departureTime) || '未知日期' }}</div>
                                <div class="city">{{ ticket.flight?.departureCity || '未知城市' }}</div>
                                <div class="airport">{{ ticket.flight?.departureAirport || '机场待公布' }}</div>
                            </div>

                            <div class="flight-direction">
                                <div class="direction-line"></div>
                                <div class="duration">{{ formatDuration(ticket.flight?.duration) }}</div>
                                <div class="cabin-class">{{ getCabinLabel(ticket.cabinClass) }}</div>
                            </div>

                            <div class="arrival">
                                <div class="time">{{ formatTime(ticket.flight?.arrivalTime) || '--:--' }}</div>
                                <div class="date">{{ formatDate(ticket.flight?.arrivalTime) || '未知日期' }}</div>
                                <div class="city">{{ ticket.flight?.arrivalCity || '未知城市' }}</div>
                                <div class="airport">{{ ticket.flight?.arrivalAirport || '机场待公布' }}</div>
                            </div>
                        </div>

                        <div class="ticket-info">
                            <div class="seat">
                                <span class="label">座位:</span>
                                <span class="value">{{ ticket.seatNumber || '--' }}</span>
                            </div>
                            <div class="passenger">
                                <span class="label">乘客:</span>
                                <span class="value">{{ ticket.passenger?.name || '未知乘客' }}</span>
                            </div>
                            <div class="ticket-number">
                                <span class="label">票号:</span>
                                <span class="value">{{ ticket.ticketNumber || '--' }}</span>
                            </div>
                        </div>

                        <el-tag v-if="ticket.status === 'rescheduled'" type="info">已改签</el-tag>
                        <el-tag v-else-if="ticket.status === 'refunded'" type="info">已退票</el-tag>
                        <el-tag v-else-if="ticket.status === 'canceled'" type="info">已取消</el-tag>
                        <p v-if="ticket.refundedAmount != null">退票金额 ¥{{ ticket.refundedAmount.toFixed(2) }}</p>
                        <p v-if="ticket.refundReason">退票原因 {{ ticket.refundReason }}</p>

                        <!-- 值机状态展示 -->
                        <div class="checkin-status" v-if="ticket.checkedIn">
                            <div class="checkin-badge">
                                <el-tag type="success" size="small">
                                    <i class="el-icon-check"></i> 已值机
                                </el-tag>
                                <span class="checkin-time" v-if="ticket.checkedInAt">
                                    {{ formatDateTime(ticket.checkedInAt) }}
                                </span>
                            </div>
                            <div class="boarding-info">
                                <div class="boarding-item" v-if="ticket.gate">
                                    <span class="label">登机口:</span>
                                    <span class="value highlight">{{ ticket.gate }}</span>
                                </div>
                                <div class="boarding-item" v-if="ticket.boardingPassNumber">
                                    <span class="label">登机牌号:</span>
                                    <span class="value">{{ ticket.boardingPassNumber }}</span>
                                </div>
                            </div>
                        </div>

                        <div class="ticket-actions">
                            <el-button v-if="canReschedule(ticket)" type="warning" size="small" plain
                                @click="goToReschedule(ticket)">
                                改签
                            </el-button>
                            <el-button v-if="canRefund(ticket)" type="danger" size="small" plain
                                @click="showRefundDialog(ticket)">
                                申请退票
                            </el-button>
                            <el-button v-if="canCheckIn(ticket)" type="primary" size="small"
                                @click="goToCheckIn(ticket)">
                                在线值机
                            </el-button>
                            <el-button v-if="ticket.checkedIn" type="success" size="small"
                                @click="viewBoardingPass(ticket)">
                                查看登机牌
                            </el-button>
                            <el-button type="info" size="small" plain @click="showTicketDetail(ticket)">
                                查看详情
                            </el-button>
                        </div>
                    </div>

                    <!-- 如果没有机票数据，显示提示 -->
                    <div v-if="!order.tickets || order.tickets.length === 0" class="no-tickets-message">
                        <i class="el-icon-warning-outline"></i>
                        <p>未找到航班信息</p>
                    </div>
                </div>
            </div>

            <div class="section-card">
                <div class="section-title">
                    <i class="el-icon-user"></i>
                    <span>乘客信息</span>
                </div>
                <div class="passenger-list">
                    <p v-if="order.contactName || order.contactPhone">订单联系人 {{ order.contactName }} {{ order.contactPhone }}</p>
                    <el-table :data="order.passengers" stripe style="width: 100%">
                        <el-table-column prop="name" label="姓名"></el-table-column>
                        <el-table-column prop="idType" label="证件类型">
                            <template #default="scope">
                                {{ getIdTypeLabel(scope.row.idType) }}
                            </template>
                        </el-table-column>
                        <el-table-column prop="idNumber" label="证件号码"></el-table-column>
                        <template #empty>
                            <div class="empty-text">
                                <i class="el-icon-info"></i>
                                <p>暂无乘客信息</p>
                            </div>
                        </template>
                    </el-table>
                </div>
            </div>

            <div class="section-card">
                <div class="section-title">
                    <i class="el-icon-wallet"></i>
                    <span>支付信息</span>
                </div>
                <el-alert v-if="order.paymentMode === 'demo'" type="info" :closable="false"
                    title="演示环境的支付与退款仅更新系统记录，不发生真实收付款。" />
                <el-alert v-else-if="order.status === 'pending'" type="warning" :closable="false"
                    title="尚未接入支付渠道，当前无法付款。" />
                <div class="payment-info">
                    <div class="payment-row">
                        <span class="label">支付状态:</span>
                        <span class="value" :class="order.paidAt ? 'success-text' : 'warning-text'">
                            {{ orderStatusText }}
                        </span>
                    </div>
                    <div class="payment-row" v-if="order.status === 'pending' && remainingPaymentSeconds > 0">
                        <span class="label">剩余支付时间:</span>
                        <span class="value">
                            <CountdownTimer 
                                :remaining-seconds="remainingPaymentSeconds"
                                :warning-threshold="300"
                                @timeout="handlePaymentTimeout"
                            />
                        </span>
                    </div>
                    <div class="payment-row" v-if="order.paidAt">
                        <span class="label">支付时间:</span>
                        <span class="value">{{ formatDateTime(order.paidAt) }}</span>
                    </div>
                    <div class="payment-row">
                        <span class="label">支付方式:</span>
                        <span class="value">{{ getPaymentMethodLabel(order.paymentMethod) }}</span>
                    </div>
                    <div class="payment-row">
                        <span class="label">订单金额:</span>
                        <span class="value price">¥ {{ order.totalAmount.toFixed(2) }}</span>
                    </div>

                    <div v-if="order.priceDetail.length" class="price-detail">
                        <div class="price-item" v-for="(item, index) in order.priceDetail" :key="index">
                            <span class="item-name">{{ item.name }}</span>
                            <span class="item-value">¥ {{ item.amount.toFixed(2) }}</span>
                        </div>
                        <div class="price-total">
                            <span class="total-label">总计</span>
                            <span class="total-value">¥ {{ order.totalAmount.toFixed(2) }}</span>
                        </div>
                    </div>
                </div>

                <div class="payment-action" v-if="order.paymentMode === 'demo' && order.status === 'pending' && (!order.expiresAt || remainingPaymentSeconds > 0)">
                    <el-button type="primary" @click="goToPay">
                        演示支付 ¥{{ order.totalAmount.toFixed(2) }}
                    </el-button>
                </div>
            </div>

            <div class="section-card">
                <div class="section-title">
                    <i class="el-icon-document"></i>
                    <span>订单备注</span>
                </div>
                <div class="remarks">
                    <p v-if="order.remarks">{{ order.remarks }}</p>
                    <p v-else class="no-remarks">暂无备注</p>

                    <div class="add-remark" v-if="!isEditingRemark">
                        <el-button type="text" @click="startEditRemark">
                            {{ order.remarks ? '修改备注' : '添加备注' }}
                        </el-button>
                    </div>

                    <div v-else class="edit-remark">
                        <el-input type="textarea" v-model="remarkContent" :rows="3" maxlength="500" show-word-limit :disabled="savingRemark" placeholder="请输入备注内容"></el-input>
                        <div class="remark-actions">
                            <el-button size="small" :disabled="savingRemark" @click="cancelEditRemark">取消</el-button>
                            <el-button type="primary" size="small" :loading="savingRemark" @click="saveRemark">保存</el-button>
                        </div>
                    </div>
                </div>
            </div>

            <div class="related-actions">
                <el-button plain @click="goToOrderList">
                    <i class="el-icon-back"></i> 返回订单列表
                </el-button>
                <el-button plain @click="goToHomePage">
                    <i class="el-icon-s-home"></i> 返回首页
                </el-button>
            </div>
        </div>

        <div v-else-if="isLoading" class="loading-container">
            <div class="loading-spinner">
                <i class="el-icon-loading"></i>
            </div>
            <p>正在加载订单信息...</p>
        </div>

        <div v-else class="error-container">
            <i class="el-icon-warning-outline"></i>
            <h2>无法加载订单</h2>
            <p>{{ error }}</p>
            <el-button @click="fetchOrderDetail">重新加载</el-button>
            <el-button type="primary" @click="goToOrderList">返回订单列表</el-button>
        </div>

        <el-dialog v-model="ticketDetailVisible" title="机票详情" width="min(480px, 94vw)">
            <el-descriptions v-if="detailTicket" :column="1" border>
                <el-descriptions-item label="机票号">{{ detailTicket.ticketNumber }}</el-descriptions-item>
                <el-descriptions-item label="乘客">{{ detailTicket.passenger.name }} · {{ detailTicket.passenger.idNumber }}</el-descriptions-item>
                <el-descriptions-item label="航班">{{ detailTicket.flight.flightNumber }} · {{ detailTicket.flight.airlineName }}</el-descriptions-item>
                <el-descriptions-item label="起飞">{{ detailTicket.flight.departureCity }} · {{ formatDateTime(detailTicket.flight.departureTime) }}</el-descriptions-item>
                <el-descriptions-item label="到达">{{ detailTicket.flight.arrivalCity }} · {{ formatDateTime(detailTicket.flight.arrivalTime) }}</el-descriptions-item>
                <el-descriptions-item label="舱位及座位">{{ getCabinLabel(detailTicket.cabinClass) }} · {{ detailTicket.seatNumber }}</el-descriptions-item>
                <el-descriptions-item label="票价">¥{{ detailTicket.price.toFixed(2) }}</el-descriptions-item>
                <el-descriptions-item label="机票状态">{{ ({valid: '有效', used: '已使用', refunded: '已退票', canceled: '已取消', rescheduled: '已改签'})[detailTicket.status] }}</el-descriptions-item>
            </el-descriptions>
            <template #footer>
                <el-button @click="ticketDetailVisible = false">关闭</el-button>
                <el-button v-if="detailTicket" type="primary" @click="$router.push({ name: 'flightStatus', query: {
                    flightNo: detailTicket.flight.flightNumber, date: formatDate(detailTicket.flight.departureTime)
                } })">查看航班动态</el-button>
            </template>
        </el-dialog>

        <!-- 退票对话框 -->
        <el-dialog title="申请退票" v-model="refundDialogVisible" width="500px">
            <div class="refund-dialog-content">
                <div class="refund-info">
                    <p class="refund-notice">请确认是否要退票，退票可能会收取手续费。</p>

                    <div class="refund-ticket-info" v-if="selectedTicket">
                        <div class="info-row">
                            <span class="label">航班:</span>
                            <span class="value">{{ selectedTicket.flight.flightNumber }}</span>
                        </div>
                        <div class="info-row">
                            <span class="label">路线:</span>
                            <span class="value">{{ selectedTicket.flight.departureCity }} - {{
                                selectedTicket.flight.arrivalCity
                                }}</span>
                        </div>
                        <div class="info-row">
                            <span class="label">日期:</span>
                            <span class="value">{{ formatDate(selectedTicket.flight.departureTime) }}</span>
                        </div>
                        <div class="info-row">
                            <span class="label">乘客:</span>
                            <span class="value">{{ selectedTicket.passenger.name }}</span>
                        </div>
                        <div class="info-row">
                            <span class="label">座位:</span>
                            <span class="value">{{ selectedTicket.seatNumber }}</span>
                        </div>
                    </div>

                    <div class="refund-fee">
                        <div class="fee-row">
                            <span class="label">票价:</span>
                            <span class="value">¥ {{ selectedTicket ? selectedTicket.price.toFixed(2) : '0.00' }}</span>
                        </div>
                        <div class="fee-row">
                            <span class="label">退票手续费:</span>
                            <span class="value">¥ {{ calculateRefundFee().toFixed(2) }}</span>
                        </div>
                        <div class="fee-row total">
                            <span class="label">预计退款金额:</span>
                            <span class="value">¥ {{ calculateRefundAmount().toFixed(2) }}</span>
                        </div>
                    </div>

                    <div class="refund-reason">
                        <el-form :model="refundForm" label-width="100px">
                            <el-form-item label="退票原因:">
                                <el-select v-model="refundForm.reason" placeholder="请选择退票原因" style="width: 100%">
                                    <el-option label="行程变更" value="schedule_change"></el-option>
                                    <el-option label="个人原因" value="personal_reason"></el-option>
                                    <el-option label="航班延误/取消" value="flight_issue"></el-option>
                                    <el-option label="其他原因" value="other"></el-option>
                                </el-select>
                            </el-form-item>
                            <el-form-item label="备注:" v-if="refundForm.reason === 'other'">
                                <el-input type="textarea" v-model="refundForm.remark" :rows="2"
                                    maxlength="255" show-word-limit placeholder="请简述退票原因"></el-input>
                            </el-form-item>
                        </el-form>
                    </div>
                </div>
            </div>
            <template #footer>
                <span class="dialog-footer">
                    <el-button @click="refundDialogVisible = false">取消</el-button>
                    <el-button type="primary" @click="submitRefund" :loading="isRefunding">确认退票</el-button>
                </span>
            </template>
        </el-dialog>

        <!-- 取消订单对话框 -->
        <el-dialog title="取消订单" v-model="cancelOrderDialogVisible" width="500px">
            <div class="cancel-dialog-content">
                <p class="cancel-warning">
                    <i class="el-icon-warning"></i>
                    请确认是否要取消整个订单？订单取消后将不可恢复。
                </p>

                <div class="cancel-info">
                    <div class="info-row">
                        <span class="label">订单编号:</span>
                        <span class="value">{{ order ? order.orderNumber : '' }}</span>
                    </div>
                    <div class="info-row">
                        <span class="label">包含机票:</span>
                        <span class="value">{{ order ? order.tickets.length : 0 }}张</span>
                    </div>
                    <div class="info-row">
                        <span class="label">订单金额:</span>
                        <span class="value">¥ {{ order ? order.totalAmount.toFixed(2) : '0.00' }}</span>
                    </div>
                </div>

                <div class="cancel-reason">
                    <el-form :model="cancelForm" label-width="100px">
                        <el-form-item label="取消原因:">
                            <el-select v-model="cancelForm.reason" placeholder="请选择取消原因" style="width: 100%">
                                <el-option label="计划变更" value="plan_change"></el-option>
                                <el-option label="重新预订" value="rebook"></el-option>
                                <el-option label="价格原因" value="price_issue"></el-option>
                                <el-option label="其他原因" value="other"></el-option>
                            </el-select>
                        </el-form-item>
                        <el-form-item label="备注:" v-if="cancelForm.reason === 'other'">
                            <el-input type="textarea" v-model="cancelForm.remark" :rows="2"
                                maxlength="255" show-word-limit placeholder="请简述取消原因"></el-input>
                        </el-form-item>
                    </el-form>
                </div>
            </div>
            <template #footer>
                <span class="dialog-footer">
                    <el-button @click="cancelOrderDialogVisible = false">返回</el-button>
                    <el-button type="danger" @click="confirmCancelOrder" :loading="isCancelling">确认取消订单</el-button>
                </span>
            </template>
        </el-dialog>
    </div>
</template>

<script>
import api from '@/services/api'
import { shanghaiTime } from '@/utils/flightDisplay'
import { ElMessage } from 'element-plus'
import CountdownTimer from '@/components/CountdownTimer.vue'

export default {
    name: 'OrderDetail',
    components: {
        CountdownTimer
    },
    data() {
        return {
            isLoading: true,
            order: null,
            error: null,
            isEditingRemark: false,
            remarkContent: '',
            savingRemark: false,
            ticketDetailVisible: false,
            detailTicket: null,
            refundDialogVisible: false,
            cancelOrderDialogVisible: false,
            selectedTicket: null,
            isRefunding: false,
            isCancelling: false,
            remainingPaymentSeconds: 0,
            refundForm: {
                reason: 'personal_reason',
                remark: ''
            },
            cancelForm: {
                reason: 'plan_change',
                remark: ''
            }
        };
    },
    computed: {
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
        '$route.params.orderId': { immediate: true, handler: 'fetchOrderDetail' }
    },
    methods: {
        async fetchOrderDetail() {
            const orderId = this.$route.params.orderId;
            if (!orderId) return;
            this.isLoading = true;
            this.error = null;
            this.order = null;
            this.isEditingRemark = false;
            try {
                const data = await api.orders.getDetail(orderId);
                if (orderId !== this.$route.params.orderId) return;
                const total = data.total_amount ?? data.total_price;
                if (total == null || !Number.isFinite(Number(total)) || !Array.isArray(data.tickets)) {
                    throw new Error('订单金额或机票数据不完整');
                }
                const passengers = (data.passengers || []).map(p => ({
                    id: p.id, name: p.name, idType: p.id_type, idNumber: p.id_number
                }));
                const tickets = data.tickets.map(t => ({
                    id: t.id, ticketNumber: t.ticket_number, status: t.status,
                    passenger: passengers.find(p => p.id === t.id) || {
                        name: t.passenger_name, idType: t.passenger_id_type, idNumber: t.passenger_id_number
                    },
                    seatNumber: t.seat_number || '—', cabinClass: t.cabin_class,
                    price: Number(t.price), refundFee: Number(t.refund_fee),
                    refundReason: t.refund_reason,
                    refundedAmount: t.refunded_amount == null ? null : Number(t.refunded_amount),
                    checkinOpenTime: t.checkin_open_time, checkedIn: t.checked_in, checkedInAt: t.checked_in_at,
                    boardingPassNumber: t.boarding_pass_number, gate: t.gate,
                    flight: {
                        id: t.flight, flightNumber: t.flight_number, airlineName: t.airline_name,
                        departureCity: t.departure_city, arrivalCity: t.arrival_city,
                        departureAirport: t.departure_airport, arrivalAirport: t.arrival_airport,
                        departureTime: t.departure_time, arrivalTime: t.arrival_time,
                        duration: t.duration, status: t.flight_status
                    }
                }));
                this.order = {
                    id: data.id, orderNumber: data.order_number, status: data.status,
                    expiresAt: data.expires_at, createdAt: data.created_at, paidAt: data.paid_at,
                    ticketedAt: data.ticketed_at, completedAt: data.completed_at,
                    paymentMethod: data.payment_method, paymentMode: data.payment_mode,
                    totalAmount: Number(total), cancelReason: data.cancel_reason,
                    priceDetail: (data.price_details || []).map(item => ({ name: item.name, amount: Number(item.amount) })),
                    remarks: data.remarks || '', contactName: data.contact_name,
                    contactPhone: data.contact_phone, passengers, tickets
                };
                this.remarkContent = this.order.remarks;
                this.remainingPaymentSeconds = Number(data.remaining_time ?? 0);
            } catch (error) {
                if (orderId === this.$route.params.orderId) this.error = error.message || '请稍后重试';
            } finally {
                if (orderId === this.$route.params.orderId) this.isLoading = false;
            }
        },

        formatDate(date) { return shanghaiTime(date).slice(0, 10) },
        formatTime(date) { return shanghaiTime(date).slice(11, 16) },
        formatDateTime: shanghaiTime,

        formatDuration(minutes) {
            if (!minutes || isNaN(minutes)) {
                return '未知';
            }
            const hours = Math.floor(minutes / 60);
            const mins = minutes % 60;
            return `${hours}小时${mins > 0 ? ` ${mins}分钟` : ''}`;
        },

        getIdTypeLabel(idType) {
            const idTypeMap = {
                'idcard': '身份证',
                'passport': '护照',
                'military': '军官证'
            };
            return idTypeMap[idType] || idType || '—';
        },

        getCabinLabel(cabinClass) {
            const cabinMap = {
                'economy': '经济舱',
                'business': '商务舱',
                'first': '头等舱'
            };
            return cabinMap[cabinClass] || '—';
        },

        getPaymentMethodLabel(method) {
            const methodMap = {
                'alipay': '支付宝',
                'wechat': '微信支付',
                'creditcard': '信用卡'
            };
            return methodMap[method] || method || '—';
        },

        getFlightStatusText(status) {
            const statusMap = {
                'scheduled': '计划起飞',
                'full': '已满座',
                'boarding': '正在登机',
                'departed': '已起飞',
                'arrived': '已到达',
                'delayed': '延误',
                'canceled': '已取消'
            };
            return statusMap[status] || '未知状态';
        },

        getFlightStatusClass(status) {
            const classMap = {
                'scheduled': 'status-normal',
                'full': 'status-normal',
                'boarding': 'status-normal',
                'departed': 'status-success',
                'arrived': 'status-success',
                'delayed': 'status-warning',
                'canceled': 'status-danger'
            };
            return classMap[status] || '';
        },

        getStatusStep() {
            if (!this.order) return 0;

            if (this.order.status === 'completed' || this.order.completedAt) return 4;
            if (this.order.ticketedAt || (this.order.status === 'paid' && this.order.tickets.length)) return 3;
            if (this.order.paidAt) return 2;
            return 1;
        },

        canRefund(ticket) {
            if (!this.order || !ticket) return false;

            // 已支付、已出票且未退票的机票可以退票
            return this.order.paymentMode === 'demo' && Number.isFinite(ticket.refundFee) && !ticket.checkedIn && ['paid', 'completed', 'ticketed'].includes(this.order.status) &&
                ticket.status === 'valid';
        },

        canCheckIn(ticket) {
            if (!this.order || !ticket) return false;

            // 已值机的机票不显示值机按钮
            if (ticket.checkedIn) return false;

            const hours = (new Date(ticket.flight?.departureTime) - Date.now()) / 3600000;
            const open = ticket.checkinOpenTime && Date.now() >= new Date(ticket.checkinOpenTime);
            if (!(hours > 1 && open) || ['departed', 'canceled'].includes(ticket.flight?.status)) return false;
            return ['paid', 'completed', 'ticketed'].includes(this.order.status) &&
                ticket.status === 'valid';
        },

        canReschedule(ticket) {
            if (!this.order || !ticket) return false;

            // 机票状态必须为有效
            if (ticket.status !== 'valid') return false;

            // 订单状态必须为已支付或已出票
            if (ticket.checkedIn || !['paid', 'completed', 'ticketed'].includes(this.order.status)) return false;

            // 航班起飞时间必须距当前超过2小时
            const departureTime = new Date(ticket.flight?.departureTime);
            const now = new Date();
            const diffHours = (departureTime - now) / (1000 * 60 * 60);

            return diffHours > 2;
        },

        goToReschedule(ticket) {
            this.$router.push({
                path: `/reschedule/${ticket.id}`,
                query: { orderId: this.order.id }
            });
        },

        handlePaymentTimeout() {
            this.remainingPaymentSeconds = 0;
            ElMessage.warning('支付时间已过期，订单将自动取消');
            // 刷新订单详情
            this.fetchOrderDetail();
        },

        showRefundDialog(ticket) {
            this.selectedTicket = ticket;
            this.refundForm = { reason: 'personal_reason', remark: '' };
            this.refundDialogVisible = true;
        },

        calculateRefundFee() {
            return this.selectedTicket?.refundFee ?? 0;
        },

        calculateRefundAmount() {
            if (!this.selectedTicket) return 0;
            return this.selectedTicket.price - this.calculateRefundFee();
        },

        actionReason(form) {
            const reasons = {
                schedule_change: '行程变更', personal_reason: '个人原因', flight_issue: '航班延误或取消',
                plan_change: '计划变更', rebook: '重新预订', price_issue: '价格原因'
            };
            return form.reason === 'other' ? form.remark.trim() : reasons[form.reason];
        },

        submitRefund() {
            if (this.isRefunding || !this.selectedTicket) return;
            const reason = this.actionReason(this.refundForm);
            if (!reason) return this.$message.warning('请填写退票原因');
            this.isRefunding = true;

            api.tickets.refund(this.selectedTicket.id, { reason })
                .then(() => {
                    this.isRefunding = false;
                    this.refundDialogVisible = false;
                    this.$message.success('已退票，演示退款金额可在订单详情查看');
                    // 重新加载订单详情
                    this.fetchOrderDetail();
                })
                .catch(error => {
                    this.isRefunding = false;
                    console.error('退票失败:', error);
                    this.$message.error(error.message || '退票失败，请稍后重试');
                });
        },

        showCancelDialog() {
            this.cancelForm = { reason: 'plan_change', remark: '' };
            this.cancelOrderDialogVisible = true;
        },

        confirmCancelOrder() {
            if (this.isCancelling) return;
            const reason = this.actionReason(this.cancelForm);
            if (!reason) return this.$message.warning('请填写取消原因');
            this.isCancelling = true;

            api.orders.cancel(this.order.id, { reason })
                .then(() => {
                    this.isCancelling = false;
                    this.cancelOrderDialogVisible = false;
                    this.$message.success('订单已取消');
                    // 重新加载订单详情
                    this.fetchOrderDetail();
                })
                .catch(error => {
                    this.isCancelling = false;
                    console.error('取消订单失败:', error);
                    this.$message.error(error.message || '取消订单失败，请稍后重试');
                });
        },

        startEditRemark() {
            this.remarkContent = this.order.remarks || '';
            this.isEditingRemark = true;
        },

        cancelEditRemark() {
            this.remarkContent = this.order.remarks || '';
            this.isEditingRemark = false;
        },

        async saveRemark() {
            if (this.savingRemark) return;
            this.savingRemark = true;
            try {
                const data = await api.orders.saveRemarks(this.order.id, this.remarkContent);
                this.order.remarks = data.remarks;
                this.isEditingRemark = false;
                this.$message.success('备注已保存');
            } catch {
                // 接口报错时保留未保存的草稿。
            } finally {
                this.savingRemark = false;
            }
        },

        showTicketDetail(ticket) {
            this.detailTicket = ticket;
            this.ticketDetailVisible = true;
        },

        goToCheckIn(ticket) {
            // 导航到值机页面
            this.$router.push({
                name: 'checkin',
                params: { ticketId: ticket.id }
            });
        },

        viewBoardingPass(ticket) {
            // 导航到值机页面查看登机牌（已值机状态会直接显示登机牌）
            this.$router.push({
                name: 'checkin',
                params: { ticketId: ticket.id },
                query: { boarding: '1' }
            });
        },

        goToPay() {
            // 导航到支付页面
            this.$router.push({
                name: 'payment',
                params: { orderId: this.order.id },
                query: { returnDate: this.$route.query.returnDate }
            });
        },

        printOrder() {
            window.print();
        },

        goToOrderList() {
            if (/^\/admin\/(orders|users\/\d+\/orders|flights\/\d+\/passengers)$/.test(window.history.state?.back)) {
                this.$router.back();
                return;
            }
            this.$router.push('/orders');
        },

        goToHomePage() {
            this.$router.push('/');
        }
    }
};
</script>

<style scoped>
.order-detail-view {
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

.order-container {
    width: 100%;
    padding: 20px 40px;
    box-sizing: border-box;
}

.order-header {
    background-color: white;
    border-radius: 8px;
    padding: 20px;
    margin-bottom: 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
    box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.05);
}

.order-id,
.order-time {
    display: flex;
    align-items: center;
}

.label {
    color: #666;
    margin-right: 8px;
    font-size: 14px;
}

.value {
    font-weight: 500;
    color: #333;
}

.actions {
    display: flex;
    gap: 10px;
}

.section-card {
    background-color: white;
    border-radius: 8px;
    padding: 20px;
    margin-bottom: 20px;
    box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.05);
}

.section-title {
    display: flex;
    align-items: center;
    margin-bottom: 20px;
    padding-bottom: 10px;
    border-bottom: 1px solid #eee;
}

.section-title i {
    color: #0076c6;
    margin-right: 8px;
    font-size: 18px;
}

.section-title span {
    font-size: 18px;
    font-weight: 600;
    color: #333;
}

.status-timeline {
    padding: 20px 0;
}

.flight-cards {
    display: flex;
    flex-direction: column;
    gap: 20px;
}

.flight-card {
    border: 1px solid #eee;
    border-radius: 8px;
    padding: 20px;
    background-color: #fafafa;
    transition: all 0.3s ease;
}

.flight-card:hover {
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.08);
    transform: translateY(-2px);
}

.flight-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 20px;
}

.airline {
    display: flex;
    align-items: center;
}

.airline-icon {
    width: 44px;
    height: 44px;
    border-radius: 50%;
    margin-right: 12px;
    background: linear-gradient(135deg, #409eff 0%, #337ecc 100%);
    display: flex;
    align-items: center;
    justify-content: center;
}

.plane-svg {
    width: 24px;
    height: 24px;
    display: block;
    background-image: url('data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="%23ffffff" d="M21 16v-2l-8-5V3.5c0-.83-.67-1.5-1.5-1.5S10 2.67 10 3.5V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5l8 2.5z"/></svg>');
    background-size: contain;
    background-repeat: no-repeat;
    background-position: center;
}

.airline-info {
    display: flex;
    flex-direction: column;
}

.airline-name {
    font-weight: 600;
    color: #333;
}

.flight-number {
    font-size: 14px;
    color: #666;
}

.flight-status {
    padding: 4px 8px;
    border-radius: 4px;
    font-size: 12px;
    font-weight: 500;
}

.status-normal {
    background-color: #e3f2fd;
    color: #1976d2;
}

.status-success {
    background-color: #e8f5e9;
    color: #2e7d32;
}

.status-warning {
    background-color: #fff8e1;
    color: #f57c00;
}

.status-danger {
    background-color: #ffebee;
    color: #c62828;
}

.flight-journey {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 20px;
    padding: 15px;
    background-color: white;
    border-radius: 8px;
}

.departure,
.arrival {
    display: flex;
    flex-direction: column;
    align-items: center;
    width: 30%;
}

.time {
    font-size: 22px;
    font-weight: 700;
    color: #0076c6;
    margin-bottom: 5px;
}

.date {
    font-size: 14px;
    color: #666;
    margin-bottom: 10px;
}

.city {
    font-size: 16px;
    font-weight: 600;
    margin-bottom: 5px;
}

.airport {
    font-size: 12px;
    color: #666;
}

.flight-direction {
    display: flex;
    flex-direction: column;
    align-items: center;
    flex: 1;
    position: relative;
}

.direction-line {
    height: 2px;
    width: 100%;
    background-color: #e0e0e0;
    position: relative;
}

.direction-line::before {
    content: '';
    position: absolute;
    right: 0;
    top: 50%;
    transform: translateY(-50%);
    width: 0;
    height: 0;
    border-top: 5px solid transparent;
    border-bottom: 5px solid transparent;
    border-left: 8px solid #e0e0e0;
}

.duration {
    font-size: 14px;
    color: #666;
    margin-top: 8px;
}

.cabin-class {
    font-size: 12px;
    color: #0076c6;
    padding: 2px 8px;
    background-color: #e3f2fd;
    border-radius: 10px;
    margin-top: 5px;
}

.ticket-info {
    display: flex;
    justify-content: space-between;
    padding: 15px 0;
    border-top: 1px dashed #eee;
    border-bottom: 1px dashed #eee;
    margin-bottom: 15px;
}

.seat,
.passenger,
.ticket-number {
    display: flex;
    align-items: center;
}

/* 值机状态展示样式 */
.checkin-status {
    background: linear-gradient(135deg, #e8f5e9 0%, #c8e6c9 100%);
    border: 1px solid #a5d6a7;
    border-radius: 8px;
    padding: 12px 16px;
    margin: 12px 0;
}

.checkin-badge {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-bottom: 8px;
}

.checkin-badge .el-tag {
    font-weight: 500;
}

.checkin-time {
    font-size: 12px;
    color: #666;
}

.boarding-info {
    display: flex;
    gap: 24px;
    flex-wrap: wrap;
}

.boarding-item {
    display: flex;
    align-items: center;
    gap: 6px;
}

.boarding-item .label {
    font-size: 13px;
    color: #666;
}

.boarding-item .value {
    font-size: 14px;
    font-weight: 500;
    color: #333;
}

.boarding-item .value.highlight {
    font-size: 18px;
    font-weight: 700;
    color: #1976d2;
}

.ticket-actions {
    display: flex;
    justify-content: flex-end;
    gap: 10px;
}

.passenger-list {
    margin-top: 10px;
}

.payment-info {
    padding: 10px 0;
}

.payment-row {
    display: flex;
    padding: 10px 0;
}

.payment-row .label {
    width: 100px;
}

.success-text {
    color: #2e7d32;
}

.warning-text {
    color: #f57c00;
}

.price {
    font-size: 18px;
    font-weight: 600;
    color: #f44336;
}

.price-detail {
    margin-top: 20px;
    border-top: 1px dashed #eee;
    padding-top: 15px;
}

.price-item {
    display: flex;
    justify-content: space-between;
    padding: 8px 0;
}

.price-total {
    display: flex;
    justify-content: space-between;
    padding: 12px 0;
    margin-top: 10px;
    border-top: 1px solid #eee;
    font-weight: 600;
}

.total-value {
    font-size: 18px;
    color: #f44336;
}

.payment-action {
    margin-top: 20px;
    text-align: center;
}

.remarks {
    padding: 10px 0;
}

.remarks p { white-space: pre-wrap; overflow-wrap: anywhere; }

.no-remarks {
    color: #999;
    font-style: italic;
}

.add-remark {
    margin-top: 10px;
}

.edit-remark {
    margin-top: 15px;
}

.remark-actions {
    display: flex;
    justify-content: flex-end;
    margin-top: 10px;
    gap: 10px;
}

.related-actions {
    display: flex;
    justify-content: center;
    gap: 20px;
    margin-top: 30px;
    margin-bottom: 40px;
}

.loading-container {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 100px 0;
}

.loading-spinner {
    font-size: 40px;
    color: #0076c6;
    margin-bottom: 20px;
}

.error-container {
    text-align: center;
    padding: 100px 0;
}

.error-container i {
    font-size: 60px;
    color: #f44336;
    margin-bottom: 20px;
}

.refund-dialog-content,
.cancel-dialog-content {
    padding: 10px 0;
}

.refund-notice,
.cancel-warning {
    margin-bottom: 20px;
    padding: 10px;
    background-color: #fff8e1;
    border-radius: 4px;
    color: #f57c00;
}

.cancel-warning i {
    margin-right: 5px;
}

.refund-ticket-info,
.cancel-info {
    margin-bottom: 20px;
    padding: 15px;
    background-color: #f5f5f5;
    border-radius: 4px;
}

.info-row {
    display: flex;
    margin-bottom: 8px;
}

.info-row .label {
    width: 60px;
}

.refund-fee,
.fee-row {
    margin-bottom: 15px;
}

.fee-row {
    display: flex;
    justify-content: space-between;
    padding: 5px 0;
}

.fee-row.total {
    font-weight: 600;
    border-top: 1px solid #eee;
    padding-top: 10px;
    margin-top: 10px;
}

.refund-reason,
.cancel-reason {
    margin-top: 20px;
}

/* 响应式调整 */
@media screen and (max-width: 768px) {
    .order-header {
        flex-direction: column;
        align-items: flex-start;
    }

    .order-id,
    .order-time {
        margin-bottom: 10px;
    }

    .actions {
        margin-top: 10px;
        width: 100%;
        justify-content: space-between;
    }

    .flight-journey {
        flex-direction: column;
        gap: 15px;
    }

    .departure,
    .arrival {
        width: 100%;
    }

    .flight-direction {
        margin: 10px 0;
    }

    .direction-line {
        transform: rotate(90deg);
        width: 100px;
    }

    .ticket-info {
        flex-direction: column;
        gap: 10px;
    }

    .related-actions {
        flex-direction: column;
        gap: 10px;
    }
}

/* 打印样式 */
@media print {

    .header-banner,
    .actions,
    .ticket-actions,
    .add-remark,
    .edit-remark,
    .remark-actions,
    .related-actions {
        display: none;
    }

    .order-detail-view {
        background-color: white;
        padding: 0;
    }

    .section-card {
        box-shadow: none;
        border: 1px solid #eee;
        page-break-inside: avoid;
    }
}

.no-tickets-message {
    text-align: center;
    padding: 30px;
    background-color: #f8f9fa;
    border-radius: 8px;
    margin: 20px 0;
}

.no-tickets-message i {
    font-size: 40px;
    color: #909399;
    margin-bottom: 10px;
}

.no-tickets-message p {
    color: #606266;
    font-size: 16px;
}

.empty-text {
    text-align: center;
    padding: 20px 0;
    color: #909399;
}

.empty-text i {
    font-size: 24px;
    margin-bottom: 10px;
}

.empty-text p {
    margin: 5px 0 0;
}
</style>