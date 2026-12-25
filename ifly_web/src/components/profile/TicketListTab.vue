<template>
    <div class="ticket-list-tab">
        <div class="ticket-header">
            <h3>我的机票</h3>
            <el-select v-model="ticketStatus" placeholder="机票状态" style="width: 150px" @change="handleFilterChange">
                <el-option label="全部机票" value="" />
                <el-option label="未使用" value="UNUSED" />
                <el-option label="待支付" value="PENDING" />
                <el-option label="已改签" value="RESCHEDULED" />
                <el-option label="已取消" value="CANCELED" />
                <el-option label="航班取消" value="FLIGHT_CANCELED" />
                <el-option label="已使用" value="USED" />
                <el-option label="已退票" value="REFUNDED" />
                <el-option label="已过期" value="EXPIRED" />
            </el-select>
        </div>

        <div v-if="loading" class="loading-container">
            <el-skeleton :rows="3" animated />
            <el-divider />
            <el-skeleton :rows="3" animated />
        </div>

        <div v-else-if="tickets.length === 0" class="empty-container">
            <el-empty description="暂无机票记录" />
        </div>

        <div v-else class="ticket-list">
            <el-card v-for="ticket in tickets" :key="ticket.id" class="ticket-card" shadow="hover">
                <div class="ticket-card-header">
                    <div class="ticket-info">
                        <span class="ticket-number">票号: {{ ticket.ticket_number }}</span>
                        <span class="order-date">订单号: {{ ticket.order_number }}</span>
                    </div>
                    <el-tag :type="getStatusType(ticket.frontend_status)">{{ getStatusText(ticket.frontend_status) }}</el-tag>
                </div>

                <div class="flight-info">
                    <div class="route-info">
                        <div class="departure">
                            <div class="city">{{ ticket.flight_info.departure_city }}</div>
                            <div class="airport">{{ ticket.flight_info.departure_airport }}</div>
                            <div class="time">{{ formatTime(ticket.flight_info.departure_time) }}</div>
                            <div class="date">{{ formatDate(ticket.flight_info.departure_time, 'YYYY-MM-DD') }}</div>
                        </div>

                        <div class="flight-arrow">
                            <el-icon>
                                <ArrowRight />
                            </el-icon>
                        </div>

                        <div class="arrival">
                            <div class="city">{{ ticket.flight_info.arrival_city }}</div>
                            <div class="airport">{{ ticket.flight_info.arrival_airport }}</div>
                            <div class="time">{{ formatTime(ticket.flight_info.arrival_time) }}</div>
                            <div class="date">{{ formatDate(ticket.flight_info.arrival_time, 'YYYY-MM-DD') }}</div>
                        </div>
                    </div>
                </div>

                <div class="ticket-detail">
                    <div class="flight-detail">
                        <div class="detail-item">
                            <span class="detail-label">航班:</span>
                            <span class="detail-value">{{ ticket.flight_info.airline }} {{
                                ticket.flight_info.flight_number }}</span>
                        </div>
                        <div class="detail-item">
                            <span class="detail-label">座位:</span>
                            <span class="detail-value">{{ ticket.seat_info.cabin_class }} {{
                                ticket.seat_info.seat_number }}</span>
                        </div>
                    </div>

                    <div class="passenger-detail">
                        <div class="detail-item">
                            <span class="detail-label">乘客:</span>
                            <span class="detail-value">{{ ticket.passenger_info.name }}</span>
                        </div>
                        <div class="detail-item">
                            <span class="detail-label">证件:</span>
                            <span class="detail-value">{{ ticket.passenger_info.id_card }}</span>
                        </div>
                    </div>
                </div>

                <div class="ticket-footer">
                    <div class="flight-status" v-if="ticket.frontend_status === 'UNUSED'">
                        <div class="countdown" v-if="getFlightCountdown(ticket.flight_info.departure_time)">
                            距离起飞还有: {{ getFlightCountdown(ticket.flight_info.departure_time) }}
                        </div>
                    </div>

                    <div class="actions">
                        <el-button v-if="ticket.checked_in && ticket.frontend_status === 'UNUSED'"
                            type="success" size="small" @click="goToCheckin(ticket.id, true)">查看登机牌</el-button>
                        <el-button v-else-if="canCheckin(ticket)" type="primary" size="small" @click="goToCheckin(ticket.id)">
                            在线值机
                        </el-button>

                        <el-button v-if="['UNUSED', 'FLIGHT_CANCELED'].includes(ticket.frontend_status) && !ticket.checked_in && ticket.payment_mode === 'demo'" type="danger" size="small"
                            @click="handleRefund(ticket)" plain>
                            申请退票
                        </el-button>

                        <el-button type="primary" size="small" @click="viewOrderDetail(ticket.order_id)" plain>
                            查看订单
                        </el-button>
                    </div>
                </div>
            </el-card>
        </div>

        <!-- 分页 -->
        <div class="pagination-container" v-if="totalTickets > 0">
            <el-pagination v-model:current-page="currentPage" v-model:page-size="pageSize" :page-sizes="[5, 10, 20]"
                layout="total, sizes, prev, pager, next" :total="totalTickets" @size-change="handleSizeChange"
                @current-change="handleCurrentChange" />
        </div>

        <!-- 退票确认对话框 -->
        <el-dialog v-model="refundDialogVisible" title="申请退票" width="400px">
            <div>
                <p>确定要申请退票吗？</p>
                <p class="refund-info">票号: {{ currentTicket?.ticket_number || '' }}</p>
                <p class="refund-info">航班: {{ currentTicket?.flight_info?.airline || '' }} {{
                    currentTicket?.flight_info?.flight_number || '' }}</p>
                <p class="refund-info">
                    航线: {{ currentTicket?.flight_info?.departure_city || '' }} - {{
                        currentTicket?.flight_info?.arrival_city || '' }}
                </p>
                <p class="refund-warning" v-if="currentTicket">
                    手续费 ¥{{ Number(currentTicket.refund_fee).toFixed(2) }}，
                    演示退款 ¥{{ (Number(currentTicket.price) - Number(currentTicket.refund_fee)).toFixed(2) }}，不发生真实转账。
                </p>
            </div>
            <template #footer>
                <span class="dialog-footer">
                    <el-button @click="refundDialogVisible = false">取消</el-button>
                    <el-button type="danger" @click="confirmRefund" :loading="refunding">
                        确认退票
                    </el-button>
                </span>
            </template>
        </el-dialog>
    </div>
</template>

<script>
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { ArrowRight } from '@element-plus/icons-vue'
import api from '@/services/api'
import { shanghaiTime } from '@/utils/flightDisplay'

export default {
    name: 'TicketListTab',
    components: {
        ArrowRight
    },
    setup() {
        const router = useRouter()
        const loading = ref(false)
        const refunding = ref(false)
        const tickets = ref([])
        const totalTickets = ref(0)
        const currentPage = ref(1)
        const pageSize = ref(5)
        const ticketStatus = ref('')
        const refundDialogVisible = ref(false)
        const currentTicket = ref(null)
        const updateInterval = ref(null)
        // 获取机票列表
        const fetchTickets = async () => {
            loading.value = true
            try {
                const params = {
                    mine: 1,
                    page: currentPage.value,
                    page_size: pageSize.value
                }

                if (ticketStatus.value) {
                    params.status = ticketStatus.value
                }

                const response = await api.tickets.getAll(params)
                
                // 处理分页响应数据
                if (response.results) {
                    // DRF 分页格式
                    tickets.value = response.results
                    totalTickets.value = response.count || 0
                } else if (Array.isArray(response)) {
                    // 非分页格式
                    tickets.value = response
                    totalTickets.value = response.length
                }
            } catch (error) {
                console.error('获取机票列表失败:', error)
                ElMessage.error('获取机票列表失败，请稍后重试')
                tickets.value = []
                totalTickets.value = 0
            } finally {
                loading.value = false
            }
        }

        const formatDate = (value, format) => format === 'YYYY-MM-DD'
            ? shanghaiTime(value).slice(0, 10) : shanghaiTime(value)
        const formatTime = value => shanghaiTime(value).slice(11)

        // 获取状态显示文本
        const getStatusText = (status) => {
            const statusMap = {
                'UNUSED': '未使用', 'PENDING': '待支付', 'RESCHEDULED': '已改签',
                'CANCELED': '已取消', 'FLIGHT_CANCELED': '航班取消',
                'USED': '已使用',
                'REFUNDED': '已退票',
                'EXPIRED': '已过期'
            }
            return statusMap[status] || status
        }

        // 获取状态标签类型
        const getStatusType = (status) => {
            const typeMap = {
                'UNUSED': 'success',
                'USED': 'info',
                'REFUNDED': 'warning',
                'EXPIRED': 'danger'
            }
            return typeMap[status] || ''
        }

        // 获取航班倒计时
        const getFlightCountdown = (departureTime) => {
            if (!departureTime) return null

            const departure = new Date(departureTime)
            const now = new Date()
            const diffTime = departure - now

            // 如果已经过了起飞时间
            if (diffTime <= 0) return null

            const diffDays = Math.floor(diffTime / (1000 * 60 * 60 * 24))
            const diffHours = Math.floor((diffTime % (1000 * 60 * 60 * 24)) / (1000 * 60 * 60))
            const diffMinutes = Math.floor((diffTime % (1000 * 60 * 60)) / (1000 * 60))

            if (diffDays > 0) {
                return `${diffDays}天 ${diffHours}小时`
            } else {
                return `${diffHours}小时 ${diffMinutes}分钟`
            }
        }

        // 判断是否可以在线值机
        const canCheckin = ticket => {
            const now = Date.now()
            return ticket.frontend_status === 'UNUSED' && !ticket.checked_in && ticket.checkin_open_time &&
                now >= new Date(ticket.checkin_open_time) && new Date(ticket.departure_time) - now > 3600000
        }

        // 处理页码变化
        const handleCurrentChange = (page) => {
            currentPage.value = page
            fetchTickets()
        }

        // 处理每页数量变化
        const handleSizeChange = (size) => {
            pageSize.value = size
            currentPage.value = 1
            fetchTickets()
        }

        // 处理筛选变化
        const handleFilterChange = () => {
            currentPage.value = 1
            fetchTickets()
        }

        // 查看订单详情
        const viewOrderDetail = (orderId) => {
            router.push(`/orders/${orderId}`)
        }

        // 前往值机页面
        const goToCheckin = (ticketId, boarding = false) => {
            router.push({ name: 'checkin', params: { ticketId }, query: boarding ? { boarding: '1' } : {} })
        }

        // 处理退票
        const handleRefund = (ticket) => {
            currentTicket.value = ticket
            refundDialogVisible.value = true
        }

        // 确认退票
        const confirmRefund = async () => {
            if (refunding.value || !currentTicket.value?.id) return

            refunding.value = true
            try {
                await api.tickets.refund(currentTicket.value.id)
                ElMessage.success('已完成演示退票，请在订单详情查看金额')
                refundDialogVisible.value = false
                // 重新获取机票列表
                fetchTickets()
            } catch (error) {
                console.error('退票申请失败:', error)
                ElMessage.error(error.message || '退票申请失败，请稍后重试')
            } finally {
                refunding.value = false
            }
        }

        // 定时刷新倒计时
        onMounted(() => {
            fetchTickets()

            // 每分钟更新一次倒计时
            updateInterval.value = setInterval(() => {
                // 强制组件重新渲染
                tickets.value = [...tickets.value]
            }, 60000)
        })

        onBeforeUnmount(() => {
            // 清除定时器
            if (updateInterval.value) {
                clearInterval(updateInterval.value)
            }
        })

        return {
            loading,
            tickets,
            totalTickets,
            currentPage,
            pageSize,
            ticketStatus,
            refundDialogVisible,
            refunding,
            currentTicket,
            formatDate,
            formatTime,
            getStatusText,
            getStatusType,
            getFlightCountdown,
            canCheckin,
            handleCurrentChange,
            handleSizeChange,
            handleFilterChange,
            viewOrderDetail,
            goToCheckin,
            handleRefund,
            confirmRefund
        }
    }
}
</script>

<style scoped>
.ticket-list-tab {
    padding: 10px;
}

.ticket-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 20px;
}

.ticket-header h3 {
    margin: 0;
}

.loading-container,
.empty-container {
    padding: 20px;
}

.ticket-list {
    margin-bottom: 20px;
}

.ticket-card {
    margin-bottom: 15px;
    border-radius: 8px;
    overflow: hidden;
}

.ticket-card-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 15px;
}

.ticket-number {
    font-weight: bold;
    margin-right: 15px;
}

.flight-info {
    margin-bottom: 15px;
    padding: 15px;
    background-color: #f8f9fa;
    border-radius: 8px;
}

.route-info {
    display: flex;
    justify-content: space-between;
    align-items: center;
}

.departure,
.arrival {
    text-align: center;
}

.city {
    font-size: 20px;
    font-weight: bold;
}

.airport {
    font-size: 12px;
    color: #909399;
}

.time {
    font-size: 18px;
    font-weight: bold;
    margin-top: 5px;
}

.date {
    font-size: 12px;
    color: #606266;
}

.flight-arrow {
    margin: 0 30px;
    color: #909399;
}

.ticket-detail {
    display: flex;
    justify-content: space-between;
    margin-bottom: 15px;
}

.detail-item {
    margin-bottom: 5px;
}

.detail-label {
    color: #909399;
    margin-right: 5px;
}

.ticket-footer {
    display: flex;
    justify-content: space-between;
    align-items: center;
}

.countdown {
    font-weight: bold;
    color: #409eff;
}

.actions {
    display: flex;
    gap: 10px;
}

.pagination-container {
    display: flex;
    justify-content: center;
    margin-top: 20px;
}

.refund-info {
    margin: 5px 0;
}

.refund-warning {
    margin-top: 10px;
    color: #f56c6c;
    font-size: 12px;
}
</style>
