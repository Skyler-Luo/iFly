<template>
  <section class="admin-work reports">
    <header class="heading">
      <h1>收入管理</h1>
      <el-button type="primary" :disabled="!rows.length" @click="download">导出航线明细</el-button>
    </header>
    <ReportFilters show-cabin :routes="routes" :loading="loading" @request="query" />
    <p class="sub">按北京时间下单日期统计已支付、已完成订单的有效和已使用机票。票面收入不含附加费，已退票和改签旧票不计入。</p>
    <el-alert v-if="error" :title="error" :closable="false" type="error" />
    <el-skeleton v-if="loading" :rows="6" animated />
    <template v-else-if="data">
      <div class="metrics">
        <div><span>票面收入</span><strong>{{ yuan(data.total_revenue) }}</strong></div>
        <div><span>售票量</span><strong>{{ data.ticket_count }} 张</strong></div>
        <div><span>订单数</span><strong>{{ data.order_count }} 单</strong></div>
        <div><span>平均票价</span><strong>{{ data.avg_price == null ? '—' : yuan(data.avg_price) }}</strong></div>
      </div>
      <el-empty v-if="!data.ticket_count" description="所选时段和筛选条件下暂无售票记录" />
      <template v-else>
        <div class="report-pair">
          <section class="panel">
            <h2>票面收入趋势</h2>
            <v-chart :option="trend" autoresize class="report-chart" />
          </section>
          <section class="panel">
            <h2>舱位收入分布</h2>
            <div v-for="row in data.cabin_distribution" :key="row.cabin_class" class="cabin">
              <div><strong>{{ cabinNames[row.cabin_class] }}</strong><span>{{ row.ticket_count }} 张</span></div>
              <el-progress :percentage="share(row.revenue)" :stroke-width="10" color="#006db3" />
              <span>{{ yuan(row.revenue) }}</span>
            </div>
          </section>
        </div>
        <div class="tools">
          <h2>航线收入明细</h2>
          <el-input v-model.trim="search" clearable placeholder="搜索出发或到达城市" />
        </div>
        <AdminTable :rows="rows">
          <el-table-column label="航线" prop="route" min-width="166" sortable="custom" />
          <el-table-column label="票面收入" prop="revenue" min-width="150" sortable="custom" align="right">
            <template #default="{ row }">{{ yuan(row.revenue) }}</template>
          </el-table-column>
          <el-table-column label="票数" prop="ticket_count" width="96" sortable="custom" align="right" />
          <el-table-column label="订单数" prop="order_count" width="102" sortable="custom" align="right" />
          <el-table-column label="平均票价" prop="avg_price" min-width="130" sortable="custom" align="right">
            <template #default="{ row }">{{ yuan(row.avg_price) }}</template>
          </el-table-column>
          <el-table-column label="收入环比" prop="growth" min-width="124" sortable="custom" align="right">
            <template #default="{ row }">{{ growth(row.growth) }}</template>
          </el-table-column>
          <el-table-column label="操作" width="92" fixed="right">
            <template #default="{ row }">
              <el-button link type="primary" @click="detail = row">舱位明细</el-button>
            </template>
          </el-table-column>
        </AdminTable>
        <p class="sub note">环比对照所选时段之前相同天数的票面收入。无可比收入时显示“—”。</p>
      </template>
    </template>
    <el-dialog :model-value="!!detail" :title="detail?.route + ' · 舱位明细'" width="540px" @close="detail = null">
      <template v-if="detail">
        <p class="sub">{{ range }}</p>
        <el-table :data="detail.cabins">
          <el-table-column label="舱位" min-width="86">
            <template #default="{ row }">{{ cabinNames[row.cabin_class] }}</template>
          </el-table-column>
          <el-table-column label="票数" prop="ticket_count" width="72" />
          <el-table-column label="票面收入" min-width="120">
            <template #default="{ row }">{{ yuan(row.revenue) }}</template>
          </el-table-column>
          <el-table-column label="平均票价" min-width="110">
            <template #default="{ row }">{{ yuan(row.avg_price) }}</template>
          </el-table-column>
        </el-table>
      </template>
    </el-dialog>
  </section>
</template>

<script>
import api from '@/services/api'
import AdminTable from '@/components/AdminTable.vue'
import ReportFilters from '@/components/ReportFilters.vue'
import VChart from '@/components/charts'
import { useReport, reportTrend } from '@/composables/useReport'
import { cabinNames, yuan } from '@/utils/flightDisplay'
import { exportCsv } from '@/utils/exportCsv'
import '@/styles/admin.css'

export default {
  name: 'AdminRevenueView',
  components: { AdminTable, ReportFilters, VChart },
  setup: () => useReport(api.admin.analytics.getRevenueAnalytics),
  data: () => ({ search: '', detail: null, cabinNames }),
  computed: {
    rows() {
      const query = this.search.toLowerCase()
      return (this.data?.route_revenue || []).map((row, id) => ({
        ...row, id, route: row.departure_city + ' → ' + row.arrival_city
      })).filter(row => row.route.toLowerCase().includes(query))
    },
    trend() { return reportTrend(this.data.trend, [['revenue', '票面收入', '#006db3']], '元') }
  },
  methods: {
    yuan,
    query(params) {
      this.detail = null
      this.search = ''
      this.load(params)
    },
    share(amount) {
      return this.data.total_revenue ? Math.min(100, Math.round(amount / this.data.total_revenue * 1000) / 10) : 0
    },
    growth(value) { return value == null ? '—' : (value > 0 ? '+' : '') + value + '%' },
    download() {
      exportCsv('航线收入_' + this.range, ['下单日期范围', '出发城市', '到达城市', '舱位', '票面收入（元）',
        '票数', '订单数', '平均票价（元）'], this.rows.flatMap(route => route.cabins.map(item => [
        this.range, route.departure_city, route.arrival_city, cabinNames[item.cabin_class], item.revenue,
        item.ticket_count, item.order_count, item.avg_price
      ])))
    }
  }
}
</script>

<style scoped>
.cabin { margin: 20px 0; font-size: 14px; }
.cabin > div:first-child { display: flex; gap: 18px; }
.cabin .el-progress { margin: 6px 0; }
</style>
