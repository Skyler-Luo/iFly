<template>
    <div class="booking-view">
        <div class="booking-header">
            <h1>预订航班</h1>
            <p>完成以下信息以预订您的航班</p>
            <div class="steps-container">
                <el-steps :active="currentStep" finish-status="success" simple>
                    <el-step title="确认航班" icon="el-icon-plane"></el-step>
                    <el-step title="乘客信息" icon="el-icon-user"></el-step>
                    <el-step title="确认订单" icon="el-icon-document-checked"></el-step>
                </el-steps>
            </div>
        </div>

        <div class="booking-container">
            <!-- 加载中状态 -->
            <div v-if="isLoading" class="loading-container">
                <div class="loading-animation">
                    <div class="loading-plane"></div>
                </div>
                <p>正在加载航班信息...</p>
            </div>

            <div v-else>
                <!-- 步骤1: 确认航班信息 -->
                <div v-show="currentStep === 0">
                    <div class="section-title">
                        <h2>航班信息</h2>
                        <el-button link icon="el-icon-back" @click="goBack">返回选择其他航班</el-button>
                    </div>

                    <flight-summary v-if="flight" :flight="flight" :cabin-class="cabinClass" />
                    <el-alert v-if="isNextDisabled" :closable="false" type="warning" show-icon
                        :title="capacityMessage" />

                    <div class="section-action">
                        <el-button type="primary" @click="nextStep" :disabled="isNextDisabled">
                            继续填写乘客信息 <i class="el-icon-arrow-right"></i>
                        </el-button>
                    </div>
                </div>

                <!-- 步骤2: 乘客信息 -->
                <div v-show="currentStep === 1">
                    <passenger-list :passengers="passengers" :has-saved-passengers="hasSavedPassengers"
                        @passenger-save="updatePassenger" @use-existing="useExistingPassenger" ref="passengerList" />

                    <contact-form :contact="contactInfo" ref="contactForm" />

                    <div class="section-action">
                        <el-button @click="prevStep" icon="el-icon-arrow-left">返回</el-button>
                        <el-button type="primary" @click="validateAndNextStep">
                            继续确认订单 <i class="el-icon-arrow-right"></i>
                        </el-button>
                    </div>
                </div>

                <!-- 步骤3: 确认订单 -->
                <div v-show="currentStep === 2">
                    <div class="section-title">
                        <h2>确认订单信息</h2>
                    </div>

                    <div class="order-summary">
                        <h3>订单摘要</h3>

                        <div class="summary-card" v-if="flight">
                            <div class="summary-flight">
                                <div class="summary-route">{{ flight.departure_city }} → {{ flight.arrival_city }}</div>
                                <div class="summary-date">{{ formatDate(flight.departure_time) }}</div>
                                <div class="summary-time">{{ formatTime(flight.departure_time) }} - {{
                                    formatTime(flight.arrival_time) }}
                                </div>
                                <div class="summary-flight-number">{{ flight.flight_number }} · {{ cabinLabel }}</div>
                            </div>

                            <div class="summary-passengers">
                                <h4>乘客信息</h4>
                                <div v-for="(passenger, index) in passengers" :key="index" class="summary-passenger">
                                    <div class="passenger-details">
                                        <div class="passenger-name">{{ passenger.name }}</div>
                                        <div class="passenger-id">{{ getIdTypeLabel(passenger.idType) }}: {{
                                            mask(passenger.idNumber) }}</div>
                                    </div>
                                    <div class="passenger-note">座位将在值机时分配</div>
                                </div>
                            </div>

                            <div class="summary-contact">
                                <h4>联系人信息</h4>
                                <div class="contact-details">
                                    <div>{{ contactInfo.name }}</div>
                                    <div>{{ contactInfo.phone }}</div>
                                    <div>{{ contactInfo.email }}</div>
                                </div>
                            </div>
                        </div>
                        <div v-else class="error-message">
                            <el-alert title="无法加载航班信息" type="error" description="请返回首页重新选择航班" show-icon>
                            </el-alert>
                        </div>

                        <div class="price-breakdown">
                            <h3>费用明细</h3>
                            <div class="price-item" v-if="flight">
                                <div class="price-desc">{{ cabinLabel }} × {{ passengerCount }}</div>
                                <div class="price-amount">¥{{ cabinPrice }} × {{ passengerCount }}</div>
                            </div>
                            <div class="price-item" v-if="flight">
                                <div class="price-desc">机场建设费</div>
                                <div class="price-amount">¥{{ flight.airport_fee }} × {{ passengerCount }}</div>
                            </div>
                            <div class="price-item" v-if="flight">
                                <div class="price-desc">燃油附加费</div>
                                <div class="price-amount">¥{{ flight.fuel_fee }} × {{ passengerCount }}</div>
                            </div>
                            <div class="price-total" v-if="flight">
                                <div class="total-label">总计</div>
                                <div class="total-amount">¥{{ totalPrice }}</div>
                            </div>
                            <div v-else class="error-message">
                                <p>无法计算价格，航班信息不完整</p>
                            </div>
                        </div>
                    </div>

                    <el-alert v-if="flight" :closable="false" show-icon
                        :type="flight.payment_mode === 'demo' ? 'info' : 'warning'"
                        :title="flight.payment_mode === 'demo' ? '演示环境下单、支付和退款均不涉及真实资金。' :
                            '当前未接入支付渠道。提交后订单将保持待付款状态，到期自动取消。'" />
                    <div class="booking-agreement">
                        <el-checkbox v-model="agreementChecked">我已阅读并同意</el-checkbox>
                        <el-button link @click="terms = true">《服务条款》</el-button>和
                        <el-button link @click="privacy = true">《隐私政策》</el-button>
                    </div>

                    <div class="section-action">
                        <el-button @click="prevStep"><i class="el-icon-arrow-left"></i> 返回</el-button>
                        <el-button type="primary" @click="submitOrder" :loading="isSubmitting"
                            :disabled="!agreementChecked || isNextDisabled">
                            提交订单 ¥{{ totalPrice }}
                        </el-button>
                    </div>
                </div>
            </div>
        </div>

        <TermsOfService v-model:visible="terms" />
        <PrivacyPolicy v-model:visible="privacy" />
        <el-dialog v-model="choosing" title="选择常用乘客" width="min(470px, 95vw)">
            <div v-loading="loadingSaved" class="saved-list">
                <p v-if="!loadingSaved && !saved.length">暂无常用乘客，可前往个人中心添加。</p>
                <div v-for="row in saved" :key="row.id" class="saved-row">
                    <strong>{{ row.name }}</strong>
                    <el-button type="primary" link @click="pick(row, 'idcard')">
                        身份证 {{ mask(row.id_card) }}
                    </el-button>
                    <el-button v-if="row.passport_number" type="primary" link @click="pick(row, 'passport')">
                        护照 {{ mask(row.passport_number) }}
                    </el-button>
                </div>
                <el-pagination v-if="savedTotal > 10" :total="savedTotal" :page-size="10" layout="prev, pager, next"
                    :current-page="savedPage" @current-change="loadSaved" />
            </div>
        </el-dialog>

        <!-- 订单成功弹窗 -->
        <el-dialog title="订单创建成功" v-model="orderSuccessVisible" width="400px" :show-close="false"
            :close-on-click-modal="false" :close-on-press-escape="false">
            <div class="success-dialog">
                <div class="success-icon">
                    <i class="el-icon-success"></i>
                </div>
                <h2>订单创建成功</h2>
                <p>您的订单号: {{ orderNumber }}</p>
                <p v-if="flight?.payment_mode === 'demo'">可继续完成演示支付，不会实际扣款。</p>
                <p v-else>当前未接入支付渠道，请在订单详情查看状态。</p>
                <p v-if="returnQuery">去程与返程分别出票。支付后可继续预订返程。</p>
                <div class="dialog-footer">
                    <el-button v-if="returnQuery" @click="$router.push({ name: 'flights', query: returnQuery })">先选返程</el-button>
                    <el-button v-if="flight?.payment_mode === 'demo'" type="primary" @click="goToPayment">演示支付</el-button>
                    <el-button @click="goToOrderDetail">查看订单</el-button>
                </div>
            </div>
        </el-dialog>
    </div>
</template>

<script>
import FlightSummary from '@/components/flights/FlightSummary.vue'
import PassengerList from '@/components/booking/PassengerList.vue'
import ContactForm from '@/components/ContactForm.vue'
import TermsOfService from '@/components/TermsOfService.vue'
import PrivacyPolicy from '@/components/PrivacyPolicy.vue'
import api from '@/services/api'
import { site } from '@/services/site'
import tokenManager from '@/utils/tokenManager'
import { maskIdNumber } from '@/utils/idMasking'
import { cabinNames, shanghaiTime } from '@/utils/flightDisplay'

const blankPassenger = () => ({
    name: '', gender: '', idType: 'idcard', idNumber: '', birthDate: '', phone: '', isComplete: false
})

export default {
    name: 'BookingView',
    components: { FlightSummary, PassengerList, ContactForm, TermsOfService, PrivacyPolicy },
    data: () => ({
        isLoading: true, currentStep: 0, flight: null, cabinClass: 'economy', passengerCount: 1,
        passengers: [], contactInfo: { name: '', phone: '', email: '' },
        agreementChecked: false, isSubmitting: false, orderSuccessVisible: false, orderNumber: '',
        terms: false, privacy: false, choosing: false, chosenIndex: 0, loadingSaved: false,
        saved: [], savedPage: 1, savedTotal: 0
    }),
    computed: {
        capacityMessage() {
            if (this.passengerCount > site.max_passengers_per_order) {
                return '每单最多预订 ' + site.max_passengers_per_order + ' 位乘客，请重新选择人数'
            }
            return this.flight ? '当前航班或舱位余票不足，请重新选择航班' : '无法加载航班，请重新选择航班'
        },
        cabinLabel() { return cabinNames[this.cabinClass] },
        cabinPrice() { return Number(this.flight?.cabin_price ?? 0) },
        totalPrice() {
            if (!this.flight) return '0.00'
            const cents = [this.cabinPrice, this.flight.airport_fee, this.flight.fuel_fee]
                .reduce((sum, price) => sum + Math.round(Number(price) * 100), 0)
            return (cents * this.passengerCount / 100).toFixed(2)
        },
        hasSavedPassengers() { return tokenManager.isAuthenticated() },
        isNextDisabled() {
            return this.passengerCount > site.max_passengers_per_order || !this.flight || this.flight.status !== 'scheduled' ||
                this.flight.available_seats < this.passengerCount || new Date(this.flight.departure_time) <= new Date()
        },
        returnQuery() {
            const date = this.$route.query.returnDate
            if (!date || !this.flight) return null
            return {
                from: this.flight.arrival_city, to: this.flight.departure_city, date,
                passengers: this.passengerCount, cabin: this.cabinClass, after: this.flight.arrival_time
            }
        }
    },
    async created() {
        const count = Number(this.$route.query.passengers)
        this.passengerCount = Number.isInteger(count) && count > 0 && count <= 9 ? count : 1
        this.cabinClass = this.$route.query.class || 'economy'
        this.passengers = Array.from({ length: this.passengerCount }, blankPassenger)
        try {
            this.flight = await api.flights.getBookingInfo(this.$route.params.flightId, { cabin_class: this.cabinClass })
            if (!this.isNextDisabled && tokenManager.isAuthenticated()) this.restoreBookingState()
        } catch { /* 接口错误由页面和拦截器提示。 */ }
        finally { this.isLoading = false }
    },
    methods: {
        mask: maskIdNumber,
        formatDate: date => shanghaiTime(date).slice(0, 10),
        formatTime: date => shanghaiTime(date).slice(11),
        getIdTypeLabel: type => ({ idcard: '身份证', passport: '护照', military: '军官证' })[type],
        restoreBookingState() {
            const saved = sessionStorage.getItem('bookingState')
            if (!saved) return
            sessionStorage.removeItem('bookingState')
            try {
                const state = JSON.parse(saved)
                if (String(state.flightId) !== String(this.flight.id) || state.cabinClass !== this.cabinClass ||
                    state.passengers?.length !== this.passengerCount || !state.contactInfo ||
                    (state.userId && state.userId !== tokenManager.getUser()?.id)) return
                this.passengers = state.passengers
                this.contactInfo = state.contactInfo
                this.currentStep = 2
            } catch { /* 无效草稿不影响重新填写。 */ }
        },
        saveDraft(userId) {
            sessionStorage.setItem('bookingState', JSON.stringify({
                flightId: this.flight.id, cabinClass: this.cabinClass, passengers: this.passengers,
                contactInfo: this.contactInfo, userId
            }))
        },
        updatePassenger(passenger, index) {
            this.passengers[index] = passenger
        },
        useExistingPassenger(index) {
            this.chosenIndex = index
            this.choosing = true
            this.loadSaved(1)
        },
        async loadSaved(page) {
            this.loadingSaved = true
            this.saved = []
            try {
                const response = await api.passengers.getAll({ page, page_size: 10 })
                this.saved = response.results || response
                this.savedTotal = response.count ?? this.saved.length
                this.savedPage = page
            } catch { this.choosing = false }
            finally { this.loadingSaved = false }
        },
        pick(row, type) {
            this.passengers[this.chosenIndex] = {
                ...blankPassenger(), name: row.name, gender: row.gender, birthDate: row.birth_date,
                idType: type, idNumber: type === 'idcard' ? row.id_card : row.passport_number
            }
            this.choosing = false
        },
        async validateAndNextStep() {
            try {
                const [complete, contact] = await Promise.all([
                    this.$refs.passengerList.validateAllPassengers(), this.$refs.contactForm.validate()
                ])
                if (!complete) return this.$message.warning('请补全乘客信息')
                const ids = this.passengers.map(p => p.idType + '-' + p.idNumber.toUpperCase())
                if (new Set(ids).size !== ids.length) return this.$message.warning('同一乘客不能重复购票')
                this.contactInfo = { ...contact }
                this.agreementChecked = false
                this.currentStep = 2
            } catch { this.$message.warning('请检查乘客和联系人信息') }
        },
        async submitOrder() {
            if (this.isSubmitting || !this.agreementChecked || this.isNextDisabled || this.orderNumber) return
            if (!tokenManager.isAuthenticated()) {
                this.saveDraft()
                this.$message.info('登录后可继续确认订单')
                this.$router.push({ name: 'login', query: { redirect: this.$route.fullPath } })
                return
            }
            this.isSubmitting = true
            const userId = tokenManager.getUser()?.id
            try {
                const data = await api.orders.create({
                    flight_id: this.flight.id, cabin_class: this.cabinClass,
                    passengers: this.passengers.map(p => ({
                        name: p.name, gender: p.gender, id_type: p.idType, id_number: p.idNumber,
                        birth_date: p.birthDate, phone: p.phone
                    })),
                    contact_info: this.contactInfo
                })
                this.orderNumber = data.order_number
                this.orderSuccessVisible = true
            } catch (error) {
                if (error.status === 401) this.saveDraft(userId)
                if (error.status === 0) this.$message.warning('提交结果未确认，请先在我的订单中核对，避免重复下单')
                if (error.status === 400 && /余票|座位不足|无法预订|不可预订|起飞时间/.test(error.message)) {
                    this.flight = null
                    this.currentStep = 0
                }
            } finally { this.isSubmitting = false }
        },
        goToOrderDetail() {
            this.$router.push({ name: 'orderDetail', params: { orderId: this.orderNumber },
                query: { returnDate: this.$route.query.returnDate } })
        },
        goToPayment() {
            this.$router.push({ name: 'payment', params: { orderId: this.orderNumber },
                query: { returnDate: this.$route.query.returnDate } })
        },
        goBack() {
            if (window.history.state?.back?.startsWith('/flights')) this.$router.back()
            else this.$router.push({ name: 'home' })
        },
        prevStep() { this.currentStep = Math.max(0, this.currentStep - 1) },
        nextStep() { if (!this.isNextDisabled) this.currentStep = 1 }
    }
}
</script>

<style scoped>
.booking-view {
    padding: 0;
    background: linear-gradient(135deg, #f5f7fa 0%, #c3cfe2 100%);
    width: 100%;
    box-sizing: border-box;
    display: flex;
    flex-direction: column;
}

.booking-header {
    background: linear-gradient(135deg, #00468c, #0076c6);
    color: white;
    padding: 30px 40px;
    text-align: center;
    margin-bottom: 0;
    border-radius: 0;
    box-shadow: 0 4px 20px rgba(0, 0, 0, 0.1);
    width: 100%;
    box-sizing: border-box;
}

.booking-header h1 {
    margin: 0;
    font-size: 28px;
    font-weight: 600;
}

.booking-header p {
    margin: 10px 0 20px;
    font-size: 16px;
    opacity: 0.9;
}

.steps-container {
    width: 100%;
    padding: 20px 40px 0;
    box-sizing: border-box;
}

.booking-container {
    width: 100%;
    padding: 30px 40px 40px;
    background: white;
    border-radius: 0;
    box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
    margin-bottom: 0;
    box-sizing: border-box;
    flex: 1;
}

.loading-container {
    text-align: center;
    padding: 40px 0;
}

.loading-animation {
    display: inline-block;
    width: 80px;
    height: 80px;
    position: relative;
    margin-bottom: 20px;
}

.loading-plane {
    position: absolute;
    width: 60px;
    height: 60px;
    background-image: url('data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="%230076c6"><path d="M22,16.5L12,7.5L2,16.5H5L12,10.5L19,16.5H22Z"/></svg>');
    background-size: contain;
    background-repeat: no-repeat;
    animation: loading-plane-anim 1.5s infinite ease-in-out;
}

@keyframes loading-plane-anim {
    0% {
        transform: translateY(0) rotate(0);
    }

    50% {
        transform: translateY(-15px) rotate(5deg);
    }

    100% {
        transform: translateY(0) rotate(0);
    }
}

.section-title {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 20px;
    padding-bottom: 10px;
    border-bottom: 1px solid #eee;
}

.section-title h2 {
    margin: 0;
    font-size: 22px;
    color: #333;
}

.flight-detail-card {
    background-color: #f9f9f9;
    border-radius: 8px;
    padding: 20px;
    margin-bottom: 20px;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
    transition: all 0.3s ease;
}

.flight-detail-card:hover {
    transform: translateY(-3px);
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.1);
}

.flight-info-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 20px;
}

.airline-info {
    display: flex;
    align-items: center;
}

.airline-logo {
    width: 40px;
    height: 40px;
    background-size: cover;
    border-radius: 50%;
    margin-right: 10px;
}

.airline-name {
    font-weight: 600;
    color: #333;
}

.flight-number {
    color: #666;
    font-size: 14px;
}

.cabin-badge {
    display: inline-block;
    padding: 5px 10px;
    border-radius: 20px;
    font-size: 14px;
    font-weight: 500;
}

.cabin-badge.economy {
    background-color: #e8f5e9;
    color: #43a047;
}

.cabin-badge.business {
    background-color: #e3f2fd;
    color: #1976d2;
}

.cabin-badge.first {
    background-color: #fff8e1;
    color: #ffb300;
}

.flight-main-info {
    display: flex;
    justify-content: space-between;
    margin-bottom: 20px;
}

.flight-route {
    display: flex;
    align-items: center;
    flex: 1;
}

.departure,
.arrival {
    text-align: center;
    padding: 0 10px;
}

.city {
    font-size: 18px;
    font-weight: 600;
    margin-bottom: 5px;
}

.time {
    font-size: 24px;
    font-weight: 700;
    color: #0076c6;
    margin-bottom: 5px;
}

.airport {
    font-size: 14px;
    color: #666;
}

.flight-duration {
    display: flex;
    flex-direction: column;
    align-items: center;
    padding: 0 20px;
}

.duration-line {
    position: relative;
    width: 100px;
    height: 2px;
    background-color: #ddd;
    margin: 15px 0 5px;
}

.plane-icon {
    position: absolute;
    top: 50%;
    left: 50%;
    transform: translate(-50%, -50%);
    width: 20px;
    height: 20px;
    background-image: url('data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="%230076c6"><path d="M21,16.5C21,16.88 20.79,17.21 20.47,17.38L12.57,21.82C12.41,21.94 12.21,22 12,22C11.79,22 11.59,21.94 11.43,21.82L3.53,17.38C3.21,17.21 3,16.88 3,16.5V7.5C3,7.12 3.21,6.79 3.53,6.62L11.43,2.18C11.59,2.06 11.79,2 12,2C12.21,2 12.41,2.06 12.57,2.18L20.47,6.62C20.79,6.79 21,7.12 21,7.5V16.5M12,4.15L5,8.09V15.91L12,19.85L19,15.91V8.09L12,4.15Z"/></svg>');
    background-size: contain;
    background-repeat: no-repeat;
}

.duration-text {
    font-size: 14px;
    color: #666;
}

.flight-price {
    display: flex;
    align-items: baseline;
    padding: 10px 0;
}

.price-label {
    font-size: 14px;
    color: #666;
    margin-right: 5px;
}

.price-amount {
    font-size: 24px;
    font-weight: 700;
    color: #f44336;
}

.price-unit {
    font-size: 14px;
    color: #666;
    margin-left: 5px;
}

.flight-details {
    display: flex;
    flex-wrap: wrap;
    gap: 15px;
    padding-top: 15px;
    border-top: 1px dashed #ddd;
}

.detail-item {
    display: flex;
    align-items: center;
    color: #666;
    font-size: 14px;
}

.detail-item i {
    margin-right: 5px;
    color: #0076c6;
}

.section-action {
    display: flex;
    justify-content: flex-end;
    margin-top: 30px;
}

.passenger-count {
    display: inline-block;
    padding: 5px 10px;
    background-color: #f5f5f5;
    border-radius: 4px;
    font-size: 14px;
    color: #666;
}

.passengers-container {
    margin-bottom: 30px;
}

.form-actions {
    margin-top: 20px;
    display: flex;
    justify-content: flex-end;
    gap: 10px;
}

.contact-info-section {
    background-color: #f9f9f9;
    border-radius: 8px;
    padding: 20px;
    margin-top: 30px;
}

.section-desc {
    font-size: 14px;
    color: #666;
    margin-bottom: 20px;
}

.seat-selection-container {
    background: #f5f7fa;
    border-radius: 12px;
    padding: 24px;
}

/* 图例 */
.seat-map-legend {
    display: flex;
    justify-content: center;
    gap: 28px;
    margin-bottom: 20px;
}

.legend-item {
    display: flex;
    align-items: center;
    gap: 8px;
    font-size: 13px;
    color: #666;
}

.legend-seat {
    width: 26px;
    height: 32px;
    position: relative;
}

.legend-seat .seat-back {
    width: 100%;
    height: 16px;
    border-radius: 5px 5px 2px 2px;
    position: absolute;
    top: 0;
}

.legend-seat .seat-bottom {
    width: 100%;
    height: 16px;
    border-radius: 2px 2px 5px 5px;
    position: absolute;
    bottom: 0;
}

.legend-seat.available .seat-back {
    background: linear-gradient(180deg, #52c41a 0%, #389e0d 100%);
}
.legend-seat.available .seat-bottom {
    background: linear-gradient(180deg, #73d13d 0%, #52c41a 100%);
}

.legend-seat.selected .seat-back {
    background: linear-gradient(180deg, #1890ff 0%, #096dd9 100%);
}
.legend-seat.selected .seat-bottom {
    background: linear-gradient(180deg, #40a9ff 0%, #1890ff 100%);
}

.legend-seat.occupied .seat-back {
    background: linear-gradient(180deg, #bfbfbf 0%, #8c8c8c 100%);
}
.legend-seat.occupied .seat-bottom {
    background: linear-gradient(180deg, #d9d9d9 0%, #bfbfbf 100%);
}

/* 机舱 */
.aircraft-cabin {
    background: white;
    border-radius: 12px;
    padding: 20px;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.06);
    margin-bottom: 20px;
}

.cabin-header {
    text-align: center;
    padding-bottom: 16px;
    margin-bottom: 16px;
    border-bottom: 1px solid #f0f0f0;
}

.cabin-label {
    font-size: 16px;
    font-weight: 600;
    color: #1890ff;
}

/* 座位图 */
.seat-map {
    display: flex;
    flex-direction: column;
    align-items: center;
}

.column-labels {
    display: flex;
    justify-content: center;
    align-items: center;
    margin-bottom: 10px;
}

.row-number-placeholder {
    width: 32px;
}

.columns-row {
    display: flex;
    align-items: center;
}

.column-label {
    width: 42px;
    height: 24px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 13px;
    font-weight: 600;
    color: #666;
    margin: 0 2px;
}

.seat-row {
    display: flex;
    justify-content: center;
    align-items: center;
    margin-bottom: 8px;
}

.row-number {
    width: 32px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 12px;
    font-weight: 500;
    color: #999;
}

.seats-wrapper {
    display: flex;
    align-items: center;
}

.aisle-space {
    width: 28px;
}

/* 3D座位样式 */
.seat-3d {
    width: 42px;
    height: 46px;
    margin: 0 2px;
    position: relative;
    cursor: pointer;
    transition: all 0.2s ease;
}

.seat-3d:hover:not(.occupied) {
    transform: translateY(-3px);
}

.seat-3d .seat-back {
    width: 100%;
    height: 24px;
    border-radius: 6px 6px 2px 2px;
    position: absolute;
    top: 0;
    left: 0;
    transition: all 0.2s;
}

.seat-3d .seat-bottom {
    width: 100%;
    height: 22px;
    border-radius: 2px 2px 6px 6px;
    position: absolute;
    bottom: 0;
    left: 0;
    display: flex;
    align-items: center;
    justify-content: center;
    transition: all 0.2s;
}

.seat-3d .seat-label {
    font-size: 11px;
    font-weight: 600;
}

/* 可选座位 */
.seat-3d.available .seat-back {
    background: linear-gradient(180deg, #52c41a 0%, #389e0d 100%);
    box-shadow: 0 2px 6px rgba(82, 196, 26, 0.3);
}
.seat-3d.available .seat-bottom {
    background: linear-gradient(180deg, #73d13d 0%, #52c41a 100%);
    color: white;
}
.seat-3d.available:hover .seat-back {
    box-shadow: 0 4px 10px rgba(82, 196, 26, 0.4);
}

/* 已选座位 */
.seat-3d.selected .seat-back {
    background: linear-gradient(180deg, #1890ff 0%, #096dd9 100%);
    box-shadow: 0 3px 8px rgba(24, 144, 255, 0.4);
}
.seat-3d.selected .seat-bottom {
    background: linear-gradient(180deg, #40a9ff 0%, #1890ff 100%);
    color: white;
}
.seat-3d.selected {
    transform: translateY(-3px);
}

/* 已占用座位 */
.seat-3d.occupied {
    cursor: not-allowed;
    opacity: 0.7;
}
.seat-3d.occupied .seat-back {
    background: linear-gradient(180deg, #bfbfbf 0%, #8c8c8c 100%);
}
.seat-3d.occupied .seat-bottom {
    background: linear-gradient(180deg, #d9d9d9 0%, #bfbfbf 100%);
    color: #999;
}

/* 已选座位摘要 */
.selected-seats-summary {
    background: white;
    border-radius: 12px;
    padding: 20px;
}

.selected-seats-summary h3 {
    margin: 0 0 16px 0;
    font-size: 15px;
    color: #333;
    font-weight: 600;
}

.seats-list {
    display: flex;
    flex-direction: column;
    gap: 10px;
}

.seat-assignment {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 12px 16px;
    background: #f9f9f9;
    border-radius: 8px;
}

.passenger-name {
    font-weight: 500;
    color: #333;
}

.seat-badge {
    font-weight: 600;
    font-size: 14px;
    color: #1890ff;
    padding: 4px 12px;
    background: #e6f7ff;
    border-radius: 4px;
}

.no-seats-selected {
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 24px;
    color: #999;
    font-size: 14px;
}

.order-summary {
    margin-bottom: 30px;
}

.summary-card {
    background-color: white;
    border-radius: 8px;
    padding: 20px;
    margin-bottom: 20px;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
}

.summary-flight {
    padding-bottom: 15px;
    margin-bottom: 15px;
    border-bottom: 1px dashed #ddd;
}

.summary-route {
    font-size: 18px;
    font-weight: 600;
    margin-bottom: 5px;
}

.summary-date {
    color: #666;
    margin-bottom: 5px;
}

.summary-time {
    font-weight: 500;
    color: #0076c6;
    margin-bottom: 5px;
}

.summary-flight-number {
    color: #666;
    font-size: 14px;
}

.summary-passengers h4,
.summary-contact h4 {
    font-size: 16px;
    margin: 15px 0 10px;
}

.summary-passenger {
    display: flex;
    justify-content: space-between;
    padding: 10px;
    background-color: #f5f5f5;
    border-radius: 4px;
    margin-bottom: 10px;
}

.passenger-details {
    display: flex;
    flex-direction: column;
}

.passenger-id {
    font-size: 14px;
    color: #666;
}

.passenger-seat {
    font-weight: 500;
    color: #0076c6;
}

.contact-details {
    display: flex;
    flex-direction: column;
    gap: 5px;
    color: #666;
}

.price-breakdown {
    background-color: white;
    border-radius: 8px;
    padding: 20px;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
}

.price-item {
    display: flex;
    justify-content: space-between;
    padding: 10px 0;
    border-bottom: 1px solid #eee;
}

.price-total {
    display: flex;
    justify-content: space-between;
    padding: 15px 0 5px;
    font-weight: 600;
}

.total-amount {
    font-size: 20px;
    color: #f44336;
}

.payment-options {
    background-color: white;
    border-radius: 8px;
    padding: 20px;
    margin: 20px 0;
    box-shadow: 0 2px 8px rgba(0, 0, 0, 0.05);
}

.payment-options h3 {
    margin-top: 0;
    margin-bottom: 15px;
}

.payment-option {
    display: flex;
    align-items: center;
    gap: 10px;
    margin: 10px 0;
}

.payment-option img {
    border-radius: 4px;
}

.payment-agreement,
.booking-agreement {
    margin-top: 20px;
    display: flex;
    align-items: center;
    gap: 5px;
}

.success-dialog {
    text-align: center;
}

.success-icon {
    font-size: 60px;
    color: #4caf50;
    margin-bottom: 20px;
}

.success-dialog h2 {
    margin-bottom: 10px;
}

.dialog-footer {
    margin-top: 20px;
}

/* 响应式调整 */
@media screen and (max-width: 768px) {
    .booking-container {
        padding: 15px;
    }

    .flight-main-info {
        flex-direction: column;
    }

    .flight-price {
        margin-top: 15px;
        justify-content: center;
    }

    .seat-map {
        overflow-x: auto;
        width: 100%;
    }

    .summary-passenger {
        flex-direction: column;
        gap: 10px;
    }
}

.saved-list { min-height: 70px; }
.saved-row, .dialog-footer { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.saved-row { border-bottom: 1px solid #e0e9f0; padding: 14px 0; }
.dialog-footer { justify-content: center; }
.dialog-footer .el-button { margin-left: 0; }
</style>
