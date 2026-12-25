<template>
  <section class="admin-work reports">
    <div class="heading">
      <h1>航班数据分析</h1>
      <el-button type="primary" @click="$router.push({ name: 'adminFlights' })">维护航班</el-button>
    </div>
    <ReportFilters :routes="routes" :loading="loading" @request="load" />
    <p class="sub">按北京时间计划起飞日期筛选。占座率包含待支付预留座位，售票量只统计已支付或已完成订单的有效票和已使用票。已取消航班单独统计。</p>
    <el-alert v-if="error" :title="error" type="error" :closable="false" />
    <el-skeleton v-if="loading" :rows="7" animated />
    <template v-else-if="data">
      <div class="metrics">
        <div><span>计划及已起飞航班</span><strong>{{ data.flight_count }} 班</strong></div>
        <div><span>座位占用率</span><strong>{{ rate(data.avg_occupancy_rate) }}</strong></div>
        <div><span>售票量</span><strong>{{ data.ticket_count }} 张</strong></div>
        <div><span>平均票价</span><strong>{{ price(data.average_price) }}</strong></div>
        <div><span>按时起飞率</span><strong>{{ rate(data.punctuality.rate) }}</strong></div>
      </div>
      <div class="report-pair">
        <section class="panel">
          <h2>售票与值机人次</h2>
          <v-chart v-if="data.passenger_trend.length" class="report-chart" :option="trend" autoresize />
          <el-empty v-else description="所选航班暂无已付款机票" :image-size="80" />
        </section>
        <section class="panel">
          <h2>航班运行记录</h2>
          <div class="line">
            <span>按时起飞 <b>{{ data.punctuality.on_time }}</b></span>
            <span>延误 <b>{{ data.punctuality.delayed }}</b></span>
            <span>取消 <b>{{ data.punctuality.canceled }}</b></span>
          </div>
          <p class="sub">有实际起飞记录 {{ data.punctuality.recorded }} 班。实际起飞时间不晚于计划时刻计为按时。</p>
          <h2 class="cabin-title">分舱平均票价</h2>
          <div class="line" v-for="row in data.price_distribution" :key="row.cabin_class">
            <span>{{ cabinNames[row.cabin_class] }}</span><span>{{ row.ticket_count }} 张</span>
            <b>{{ price(row.avg_price) }}</b>
          </div>
          <p v-if="!data.price_distribution.length" class="sub">暂无已付款机票</p>
        </section>
      </div>
      <h2>班次最多的十条航线</h2>
      <AdminTable :rows="topRoutes">
        <el-table-column label="航线" prop="route" min-width="166" sortable="custom" />
        <el-table-column label="班次" prop="count" min-width="92" sortable="custom" align="right" />
        <el-table-column label="占座率" prop="load_factor" min-width="106" sortable="custom" align="right">
          <template #default="{ row }">{{ rate(row.load_factor) }}</template>
        </el-table-column>
        <el-table-column label="售票量" prop="ticket_count" min-width="108" sortable="custom" align="right" />
        <el-table-column label="平均票价" prop="avg_price" min-width="130" sortable="custom" align="right">
          <template #default="{ row }">{{ price(row.avg_price) }}</template>
        </el-table-column>
        <el-table-column label="票面收入" prop="revenue" min-width="154" sortable="custom" align="right">
          <template #default="{ row }">{{ yuan(row.revenue) }}</template>
        </el-table-column>
      </AdminTable>
      <div class="tools">
        <h2>延误及取消航班</h2>
        <span class="sub">按计划起飞时间取最近 100 班</span>
        <el-button :disabled="!irregular.length" @click="download">导出列表</el-button>
      </div>
      <AdminTable :rows="irregular">
        <el-table-column label="航班号" prop="flight_number" min-width="124" sortable="custom" />
        <el-table-column label="航线" prop="route" min-width="164" sortable="custom" />
        <el-table-column label="计划起飞" prop="departure_time" min-width="168" sortable="custom">
          <template #default="{ row }">{{ time(row.departure_time) }}</template>
        </el-table-column>
        <el-table-column label="实际起飞" prop="actual_departure_time" min-width="168" sortable="custom">
          <template #default="{ row }">{{ time(row.actual_departure_time) || '—' }}</template>
        </el-table-column>
        <el-table-column label="情况" prop="delay" min-width="125" sortable="custom">
          <template #default="{ row }"><el-tag :type="row.delay == null ? 'danger' : 'warning'">{{ row.reason }}</el-tag></template>
        </el-table-column>
      </AdminTable>
    </template>
  </section>
</template>

<script>
import api from '@/services/api'
import AdminTable from '@/components/AdminTable.vue'
import ReportFilters from '@/components/ReportFilters.vue'
import VChart from '@/components/charts'
import { useReport, reportTrend } from '@/composables/useReport'
import { cabinNames, shanghaiTime, yuan } from '@/utils/flightDisplay'
import { exportCsv } from '@/utils/exportCsv'
import '@/styles/admin.css'

const routeName = row => row.departure_city + ' → ' + row.arrival_city

export default {
  name: 'AdminFlightAnalyticsView',
  components: { AdminTable, ReportFilters, VChart },
  setup: () => useReport(api.admin.analytics.getFlightStats),
  data: () => ({ cabinNames }),
  computed: {
    trend() {
      return reportTrend(this.data.passenger_trend,
        [['passengers', '已售机票', '#006db3'], ['checked_in', '已值机', '#078264']], '人次')
    },
    topRoutes() {
      return this.data.popular_routes.map((row, id) => ({ ...row, id, route: routeName(row) }))
    },
    irregular() {
      return this.data.irregular_flights.map(row => {
        const delay = row.status === 'canceled' ? null :
          Math.ceil((new Date(row.actual_departure_time) - new Date(row.departure_time)) / 60000)
        return { ...row, route: routeName(row), delay, reason: delay == null ? '已取消' : '延误 ' + delay + ' 分钟' }
      })
    }
  },
  methods: {
    time: shanghaiTime, yuan,
    rate: n => n == null ? '—' : n + '%',
    price: n => n == null ? '—' : yuan(n),
    download() {
      exportCsv('延误及取消航班_' + this.range, ['航班号', '航线', '计划起飞', '实际起飞', '情况'],
        this.irregular.map(row => [row.flight_number, row.route, this.time(row.departure_time),
          this.time(row.actual_departure_time), row.reason]))
    }
  }
}
</script>

<style scoped>
.line { display: flex; gap: 12px; flex-wrap: wrap; justify-content: space-between; font-size: 14px; margin: 14px 0; }
.cabin-title { margin-top: 22px; }
</style>
