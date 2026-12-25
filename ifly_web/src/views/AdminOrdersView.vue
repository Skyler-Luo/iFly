<template>
  <section class="admin-work">
    <router-link v-if="userId" class="back" :to="{ name: 'adminUsers' }">← 返回用户管理</router-link>
    <header class="heading">
      <h1>{{ userId ? '用户订单' : '订单管理' }}</h1>
      <el-button type="primary" :disabled="!rows.length || loading" @click="download">导出筛选结果</el-button>
    </header>
    <div v-if="user" class="summary">
      <el-avatar :src="user.avatar_url || undefined">{{ user.username.slice(0, 1) }}</el-avatar>
      <strong>{{ user.username }}</strong>
      <span>ID {{ user.id }}</span>
      <span v-if="user.phone">{{ user.phone }}</span>
      <span v-if="user.email">{{ user.email }}</span>
      <span>{{ time(user.date_joined).slice(0, 10) }} 注册</span>
      <span>共 {{ orders.length }} 笔订单</span>
      <span>已付款及已完成订单原额 {{ yuan(paidAmount) }}</span>
    </div>
    <div class="tools">
      <el-input v-model.trim="query" clearable prefix-icon="Search" placeholder="订单号、联系人、乘客或航班" />
      <el-select v-model="status" aria-label="订单状态">
        <el-option value="" label="全部状态" />
        <el-option v-for="(label, key) in statuses" :key="key" :label="label" :value="key" />
      </el-select>
      <el-date-picker v-model="dates" type="daterange" value-format="YYYY-MM-DD" range-separator="至"
        start-placeholder="下单起始日" end-placeholder="下单截止日" :shortcuts="shortcuts" />
      <el-button :loading="loading" @click="load">刷新订单</el-button>
    </div>
    <el-alert v-if="error" type="error" :closable="false">
      {{ error }} <el-button link type="primary" @click="load">重新加载</el-button>
    </el-alert>
    <AdminTable v-else v-loading="loading" :rows="rows">
      <el-table-column label="订单号 / 下单时间" prop="created_at" sortable="custom" min-width="184">
        <template #default="{ row }">
          <el-button link type="primary" @click="details(row)">{{ row.order_number }}</el-button>
          <span class="sub">{{ time(row.created_at) }}</span>
        </template>
      </el-table-column>
      <el-table-column label="联系人" prop="contact_name" sortable="custom" min-width="104" />
      <el-table-column label="航班信息" prop="flights" min-width="184" sortable="custom">
        <template #default="{ row }">{{ row.flights || '—' }}<span class="sub">{{ row.departure }}</span></template>
      </el-table-column>
      <el-table-column label="乘客" prop="count" sortable="custom" min-width="113">
        <template #default="{ row }">{{ row.count }} 人<span class="sub">{{ row.names }}</span></template>
      </el-table-column>
      <el-table-column label="订单金额" prop="amount" sortable="custom" min-width="130" align="right">
        <template #default="{ row }">{{ yuan(row.amount) }}<span class="sub">{{ methods[row.payment_method] || '' }}</span></template>
      </el-table-column>
      <el-table-column label="状态" prop="status" sortable="custom" min-width="113">
        <template #default="{ row }">
          <el-tag :type="tags[row.status]">{{ statuses[row.status] || row.status }}</el-tag>
          <span v-if="row.partialRefund" class="sub">已部分退票</span>
        </template>
      </el-table-column>
      <el-table-column label="操作" fixed="right" width="202">
        <template #default="{ row }">
          <el-button type="primary" link @click="details(row)">详情</el-button>
          <el-button type="primary" link @click="showPayment(row)">流水</el-button>
          <el-button v-if="row.status === 'pending'" link type="danger" :disabled="busy" @click="change(row, 'canceled')">取消</el-button>
          <el-button v-if="row.status === 'paid'" link type="primary" :disabled="busy" @click="change(row, 'completed')">完成</el-button>
          <el-button v-if="row.refundable" link type="danger" :disabled="busy" @click="change(row, 'refunded')">演示退款</el-button>
        </template>
      </el-table-column>
    </AdminTable>
    <el-dialog v-model="paymentOpen" title="支付详情" width="480px">
      <el-descriptions v-if="payment" :column="1" border>
        <el-descriptions-item label="订单号">{{ payment.order_number }}</el-descriptions-item>
        <el-descriptions-item label="支付状态">{{ paymentStates[payment.status] || '暂无支付记录' }}</el-descriptions-item>
        <el-descriptions-item :label="payment.id ? '支付记录金额' : '订单金额'">{{ yuan(payment.amount) }}</el-descriptions-item>
        <el-descriptions-item label="支付方式">{{ methods[payment.payment_method] || payment.payment_method || '—' }}</el-descriptions-item>
        <el-descriptions-item label="支付时间">{{ time(payment.payment_time) || '—' }}</el-descriptions-item>
        <el-descriptions-item label="交易流水号">{{ payment.transaction_id || '—' }}</el-descriptions-item>
      </el-descriptions>
    </el-dialog>
  </section>
</template>

<script>
import AdminTable from '@/components/AdminTable.vue'
import api from '@/services/api'
import { yuan, shanghaiTime } from '@/utils/flightDisplay'
import { exportCsv } from '@/utils/exportCsv'
import { startOfWeek, startOfMonth, startOfYear } from 'date-fns'
import '@/styles/admin.css'

function orderRow(order) {
  const tickets = (order.tickets || []).filter(t => t.status !== 'rescheduled')
  const current = tickets.filter(t => ['valid', 'used'].includes(t.status))
  const visible = current.length ? current : tickets
  const partialRefund = Boolean(current.length && tickets.some(t => t.status === 'refunded'))
  return {
    ...order, amount: Number(order.total_price), count: visible.length, partialRefund,
    names: visible.map(t => t.passenger_name).join('、'),
    flights: [...new Set(visible.map(t => t.flight_number + ' ' + t.departure_city + ' → ' + t.arrival_city))].join('、'),
    departure: shanghaiTime(visible[0]?.departure_time),
    refundable: order.payment_mode === 'demo' && ['paid', 'completed'].includes(order.status) && !partialRefund &&
      current.length > 0 && current.every(t => t.status === 'valid' && !t.checked_in)
  }
}

export default {
  name: 'AdminOrdersView',
  components: { AdminTable },
  props: { userId: { type: String, default: '' } },
  data: () => ({
    loading: false, busy: false, error: '', orders: [], user: null, query: '', dates: null, status: '',
    payment: null, paymentOpen: false,
    statuses: { pending: '待付款', paid: '已付款', completed: '已完成', canceled: '已取消', refunded: '已退款' },
    tags: { pending: 'warning', paid: 'success', completed: 'primary', canceled: 'info', refunded: 'info' },
    methods: { alipay: '支付宝', wechat: '微信支付', creditcard: '信用卡' },
    paymentStates: { pending: '待支付', success: '支付成功', failed: '支付失败', refunded: '已退款' },
    shortcuts: [
      { text: '今天', value: () => [new Date(), new Date()] },
      { text: '本周', value: () => [startOfWeek(new Date(), { weekStartsOn: 1 }), new Date()] },
      { text: '本月', value: () => [startOfMonth(new Date()), new Date()] },
      { text: '今年', value: () => [startOfYear(new Date()), new Date()] }
    ]
  }),
  computed: {
    rows() {
      const search = this.query.toLowerCase()
      return this.orders.filter(row => {
        const date = shanghaiTime(row.created_at).slice(0, 10)
        return (!this.status || row.status === this.status) &&
          (!this.dates?.length || (date >= this.dates[0] && date <= this.dates[1])) &&
          [row.order_number, row.contact_name, row.names, row.flights].some(value => value?.toLowerCase().includes(search))
      })
    },
    paidAmount() {
      return this.orders.filter(o => ['paid', 'completed'].includes(o.status)).reduce((sum, o) => sum + o.amount, 0)
    }
  },
  watch: {
    userId: { immediate: true, handler() { this.load() } }
  },
  methods: {
    time: shanghaiTime, yuan,
    async load() {
      const id = this.userId
      this.error = ''
      this.loading = true
      this.orders = []
      this.user = null
      this.paymentOpen = false
      try {
        const [user, orders] = id
          ? await Promise.all([api.admin.users.getDetail(id), api.admin.users.getUserOrders(id)])
          : [null, await api.admin.orders.getList()]
        if (this.userId !== id) return
        this.user = user
        this.orders = orders.map(orderRow)
      } catch (error) {
        if (id === this.userId) this.error = error.message || '无法加载订单'
      } finally {
        if (id === this.userId) this.loading = false
      }
    },
    details(row) {
      this.$router.push({ name: 'orderDetail', params: { orderId: row.id } })
    },
    async showPayment(row) {
      try {
        const payment = await api.admin.orders.getPaymentInfo(row.id)
        if (this.orders.includes(row)) {
          this.payment = payment
          this.paymentOpen = true
        }
      } catch { /* 请求失败时不展示旧的支付信息。 */ }
    },
    async change(row, target) {
      const label = { completed: '标记完成', canceled: '取消订单', refunded: '整单退款' }[target]
      const message = target === 'refunded'
        ? '演示操作不会真实转账。确认退还订单 ' + row.order_number + ' 的全部金额 ' + yuan(row.amount) + ' 并释放座位？'
        : '确认对订单 ' + row.order_number + ' 执行“' + label + '”？'
      if (this.busy || !await this.$confirm(message, label, {
        type: 'warning', confirmButtonText: label, cancelButtonText: '返回'
      }).catch(() => false)) return
      this.busy = true
      try {
        if (target === 'refunded') await api.admin.orders.refund(row.id, { amount: row.total_price })
        else await api.admin.orders.updateStatus(row.id, target)
        this.$message.success('订单' + this.statuses[target])
        await this.load()
      } catch { /* 错误由接口拦截器显示。 */ }
      finally { this.busy = false }
    },
    download() {
      exportCsv(this.userId ? '用户' + this.userId + '-订单' : '订单',
        ['订单号', '联系人', '航班', '乘客数', '订单金额', '支付方式', '订单状态', '下单时间'],
        this.rows.map(o => [o.order_number, o.contact_name, o.flights, o.count, o.total_price,
          this.methods[o.payment_method] || '', o.partialRefund ? '已部分退票' : this.statuses[o.status], shanghaiTime(o.created_at)]))
    }
  }
}
</script>
