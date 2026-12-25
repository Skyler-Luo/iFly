<template>
  <section class="admin-work" v-loading="loading">
    <AdminFlightHeader title="航班乘客名单" :flight="flight">
      <el-button type="primary" :disabled="!rows.length" @click="download">导出筛选结果</el-button>
    </AdminFlightHeader>
    <el-alert v-if="error" type="error" :closable="false">
      {{ error }} <el-button type="primary" link @click="load">重新加载</el-button>
    </el-alert>
    <template v-else-if="flight">
      <div class="summary">
        <span>总座位 {{ flight.capacity }}</span>
        <span>已出票 {{ passengers.length }}</span>
        <span>已值机 {{ checkedIn }}</span>
        <span>未值机 {{ passengers.length - checkedIn }}</span>
        <span>可售座位 {{ flight.available_seats }}</span>
      </div>
      <div class="tools">
        <el-input v-model.trim="query" clearable prefix-icon="Search" placeholder="搜索姓名、票号、订单号或座位" />
        <el-select v-model="cabin" aria-label="舱位">
          <el-option label="全部舱位" value="" />
          <el-option v-for="(label, key) in cabins" :key="key" :value="key" :label="label" />
        </el-select>
        <el-radio-group v-model="state" aria-label="值机状态">
          <el-radio-button value="">全部</el-radio-button>
          <el-radio-button value="yes">已值机</el-radio-button>
          <el-radio-button value="no">未值机</el-radio-button>
        </el-radio-group>
        <el-button @click="load" :loading="loading">刷新名单</el-button>
      </div>
      <AdminTable :rows="rows">
        <el-table-column label="乘客" prop="passenger_name" min-width="110" sortable="custom" />
        <el-table-column label="证件号码" prop="passenger_id_number" min-width="178" />
        <el-table-column label="机票号" prop="ticket_number" min-width="145" />
        <el-table-column label="订单号" prop="order_number" min-width="145">
          <template #default="{ row }">
            <el-button link type="primary" @click="order(row)">{{ row.order_number }}</el-button>
          </template>
        </el-table-column>
        <el-table-column label="舱位" min-width="90">
          <template #default="{ row }">{{ cabins[row.cabin_class] }}</template>
        </el-table-column>
        <el-table-column label="座位" prop="seat_number" min-width="90" sortable="custom">
          <template #default="{ row }">{{ row.seat_number || '待选' }}</template>
        </el-table-column>
        <el-table-column label="值机状态" min-width="105">
          <template #default="{ row }">
            <el-tag :type="row.checked_in ? 'success' : 'info'">{{ checkinText(row) }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="108" fixed="right">
          <template #default="{ row }">
            <el-button v-if="row.status === 'valid' && !['departed', 'canceled'].includes(flight.status)"
              link type="primary" @click="$router.push({ name: 'checkin', params: { ticketId: row.id }, query: row.checked_in ? { boarding: '1' } : {} })">
              {{ row.checked_in ? '登机牌' : '办理值机' }}
            </el-button>
            <el-button v-else link type="primary" @click="order(row)">查看订单</el-button>
          </template>
        </el-table-column>
      </AdminTable>
    </template>
  </section>
</template>

<script>
import AdminFlightHeader from '@/components/AdminFlightHeader.vue'
import AdminTable from '@/components/AdminTable.vue'
import { cabinNames } from '@/utils/flightDisplay'
import { exportCsv } from '@/utils/exportCsv'
import api from '@/services/api'

export default {
  name: 'AdminFlightPassengersView',
  components: { AdminTable, AdminFlightHeader },
  data: () => ({
    loading: false, error: '', flight: null, passengers: [], query: '', cabin: '', state: '', cabins: cabinNames
  }),
  computed: {
    rows() {
      const search = this.query.toLowerCase()
      return this.passengers.filter(row =>
        (!this.cabin || row.cabin_class === this.cabin) &&
        (!this.state || row.checked_in === (this.state === 'yes')) &&
        [row.passenger_name, row.ticket_number, row.order_number, row.seat_number]
          .some(value => value?.toLowerCase().includes(search)))
    },
    checkedIn() { return this.passengers.filter(p => p.checked_in).length }
  },
  watch: {
    '$route.params.flightId': { immediate: true, handler(id) { if (id) this.load() } }
  },
  methods: {
    async load() {
      const id = this.$route.params.flightId
      this.loading = true
      this.error = ''
      this.passengers = []
      this.flight = null
      try {
        const data = await api.admin.flights.getPassengers(id)
        if (this.$route.params.flightId !== id) return
        this.flight = data.flight
        this.passengers = data.passengers
      } catch (error) {
        if (this.$route.params.flightId === id) this.error = error.message || '无法加载乘客名单'
      } finally {
        if (this.$route.params.flightId === id) this.loading = false
      }
    },
    order(row) {
      this.$router.push({ name: 'orderDetail', params: { orderId: row.order_id } })
    },
    checkinText(row) {
      return row.status === 'used' ? '已使用' : row.checked_in ? '已值机' : '未值机'
    },
    download() {
      exportCsv(this.flight.flight_number + '-乘客名单',
        ['航班号', '姓名', '证件号码（脱敏）', '机票号', '订单号', '舱位', '座位', '状态'],
        this.rows.map(row => [this.flight.flight_number, row.passenger_name, row.passenger_id_number,
          row.ticket_number, row.order_number, this.cabins[row.cabin_class], row.seat_number, this.checkinText(row)]))
    }
  }
}
</script>
