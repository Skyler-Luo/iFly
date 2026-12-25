<template>
  <div class="admin-dashboard">
    <div class="page-header">
      <h1 class="title">管理员控制台</h1>
      <div class="header-actions">
        <el-radio-group v-model="timePeriod" size="default" @change="refreshData">
          <el-radio-button value="day">今日</el-radio-button>
          <el-radio-button value="week">本周</el-radio-button>
          <el-radio-button value="month">本月</el-radio-button>
        </el-radio-group>
        <el-button type="primary" :icon="Refresh" @click="refreshData" :loading="loading">
          刷新
        </el-button>
      </div>
    </div>

    <div v-if="loading" class="loading-container">
      <div class="loading-spinner"></div>
      <div class="loading-text">正在加载仪表盘数据...</div>
    </div>

    <div v-if="error" class="error-message">
      <i class="fas fa-exclamation-circle"></i>
      {{ error }}
      <button class="retry-button" @click="refreshData">重试</button>
    </div>

    <div v-if="!loading && !error">
      <p class="period-note">
        {{ period.start }} 至 {{ period.end }}，对比 {{ period.previous_start }} 至 {{ period.previous_end }}。
        航班按计划起飞日统计，订单与有效机票票面收入按下单日统计。无对照基数时不计算增长率。
      </p>
      <div class="dashboard-stats">
        <div v-for="metric in metrics" :key="metric.key" class="stat-card" :class="'stat-' + metric.key">
          <div class="stat-icon"><el-icon><component :is="metric.icon" /></el-icon></div>
          <div class="stat-content">
            <div class="stat-label">{{ metric.label }}</div>
            <div class="stat-value">{{ metric.value }}</div>
            <div class="stat-trend" :class="{ up: metric.change > 0, down: metric.change < 0 }">
              {{ fmtPercent(metric.change, true) }}
            </div>
          </div>
        </div>
      </div>
      <section class="activity">
        <h2>实时业务 <small>{{ live?.timestamp }}</small></h2>
        <div v-if="live" class="activity-values">
          <span>近 5 分钟活跃账号 <b>{{ live.online_users }}</b></span>
          <span>本分钟搜索 <b>{{ live.searches_per_minute }}</b></span>
          <span>近 10 分钟下单 <b>{{ live.recent_order_count }}</b></span>
          <span>近 10 分钟订单支付率 <b>{{ fmtPercent(live.conversion_rate) }}</b></span>
          <span>待付款订单 <b>{{ live.pending_payments }}</b></span>
        </div>
        <p v-else class="period-note">实时数据暂不可用</p>
        <p class="period-note">活跃账号按搜索、访问预订页及成功写入操作去重。每分钟刷新，待付款数不含超时订单。</p>
        <p class="period-note">所选时段共有 {{ conversion.viewed }} 个登录账号访问预订页，其中 {{ conversion.booked }} 个随后创建了已付款订单，转化率 {{ fmtPercent(conversion.rate) }}。</p>
      </section>

      <div class="dashboard-content">
        <div class="quick-actions">
          <h2>快捷操作</h2>
          <div class="action-buttons">
            <router-link to="/admin/flights" class="btn btn-primary">航班管理</router-link>
            <router-link to="/admin/users" class="btn btn-primary">用户管理</router-link>
            <router-link to="/admin/orders" class="btn btn-primary">订单管理</router-link>
            <router-link to="/admin/analytics/revenue" class="btn btn-primary">收入管理</router-link>
            <router-link to="/admin/analytics/flights" class="btn btn-primary">航班分析</router-link>
            <router-link to="/admin/visualization" class="btn btn-primary">数据可视化</router-link>
            <router-link to="/admin/business-intelligence" class="btn btn-primary">商务智能</router-link>
            <router-link to="/admin/logs" class="btn btn-primary">系统日志</router-link>
            <router-link v-if="canManageSettings" to="/admin/settings" class="btn btn-primary">系统设置</router-link>
          </div>
        </div>

        <div class="charts-container">
          <div class="chart-row">
            <div class="chart-card large">
              <h3>票面收入与订单趋势</h3>
              <div class="chart-wrapper">
                <v-chart :option="revenueChartOption" autoresize />
              </div>
            </div>
          </div>

          <div class="chart-row">
            <div class="chart-card">
              <h3>热门目的地（非取消航班数）</h3>
              <div class="chart-wrapper">
                <v-chart v-if="popularDestinations.length" :option="destinationChartOption" autoresize />
                <el-empty v-else description="该时段暂无记录" :image-size="72" />
              </div>
            </div>

            <div class="chart-card">
              <h3>航班占座率（含待支付预留）</h3>
              <div class="chart-wrapper">
                <v-chart v-if="seatUtilization.length" :option="seatUtilizationOption" autoresize />
                <el-empty v-else description="该时段暂无记录" :image-size="72" />
              </div>
            </div>
          </div>

          <div class="chart-row">
            <div class="chart-card">
              <h3>用户增长趋势</h3>
              <div class="chart-wrapper">
                <v-chart :option="userGrowthOption" autoresize />
              </div>
            </div>

            <div class="chart-card">
              <h3>订单完成情况</h3>
              <div class="chart-wrapper">
                <v-chart v-if="orderStatusData.length" :option="orderStatusOption" autoresize />
                <el-empty v-else description="该时段暂无记录" :image-size="72" />
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import VChart from '@/components/charts'
import { Refresh } from '@element-plus/icons-vue'
import api from '@/services/api'
import { yuan } from '@/utils/flightDisplay'

export default {
  name: 'AdminDashboardView',
  components: { VChart },
  data() {
    return {
      Refresh, period: {}, conversion: {}, live: null, request: 0, liveRequest: 0,
      canManageSettings: false, refreshInterval: null,
      timePeriod: 'week',
      loading: true,
      error: null,
      stats: {
        flights: 0,
        flightsGrowth: 0,
        users: 0,
        usersGrowth: 0,
        orders: 0,
        ordersGrowth: 0,
        revenue: 0,
        revenueGrowth: 0
      },
      revenueData: [],
      popularDestinations: [],
      seatUtilization: [],
      userGrowthData: [],
      orderStatusData: []
    }
  },
  computed: {
    metrics() {
      return [
        ['flights', '计划航班数', 'Promotion'], ['users', '新增账号', 'User'],
        ['orders', '新增订单', 'Tickets'], ['revenue', '票面收入', 'Coin']
      ].map(([key, label, icon]) => ({
        key, label, icon, value: key === 'revenue' ? yuan(this.stats[key]) : this.stats[key],
        change: this.stats[key + 'Growth']
      }))
    },
    revenueChartOption() {
      return {
        tooltip: {
          trigger: 'axis',
          axisPointer: {
            type: 'shadow'
          }
        },
        legend: {
          data: ['收入(元)', '订单数']
        },
        grid: {
          left: '3%',
          right: '4%',
          bottom: '3%',
          containLabel: true
        },
        xAxis: {
          type: 'category',
          data: this.revenueData.map(item => item[0])
        },
        yAxis: [
          {
            type: 'value',
            name: '收入(元)',
            axisLabel: {
              formatter: '{value} ¥'
            }
          },
          {
            type: 'value',
            name: '订单数',
            axisLabel: {
              formatter: '{value}'
            }
          }
        ],
        series: [
          {
            name: '收入(元)',
            type: 'bar',
            barWidth: '40%',
            data: this.revenueData.map(item => item[1]),
            itemStyle: {
              color: '#3f51b5'
            }
          },
          {
            name: '订单数',
            type: 'line',
            yAxisIndex: 1,
            data: this.revenueData.map(item => item[2]),
            itemStyle: {
              color: '#ff9800'
            }
          }
        ]
      }
    },
    destinationChartOption() {
      return {
        tooltip: {
          trigger: 'item',
          formatter: '{b}: {c} ({d}%)'
        },
        legend: {
          orient: 'vertical',
          left: 'left',
          top: 'center'
        },
        series: [
          {
            type: 'pie',
            radius: '70%',
            center: ['60%', '50%'],
            data: this.popularDestinations,
            emphasis: {
              itemStyle: {
                shadowBlur: 10,
                shadowOffsetX: 0,
                shadowColor: 'rgba(0, 0, 0, 0.5)'
              }
            },
            itemStyle: {
              borderRadius: 5,
              borderColor: '#fff',
              borderWidth: 2
            }
          }
        ]
      }
    },
    seatUtilizationOption() {
      return {
        tooltip: {
          trigger: 'axis',
          formatter: '{b}: {c}%'
        },
        grid: {
          left: '15%',
          right: '15%',
          top: '15%',
          bottom: '15%'
        },
        xAxis: {
          type: 'category',
          data: this.seatUtilization.map(item => item.name),
          axisLabel: {
            fontSize: 12
          }
        },
        yAxis: {
          type: 'value',
          max: 100,
          axisLabel: {
            formatter: '{value}%'
          }
        },
        series: [{
          type: 'bar',
          data: this.seatUtilization.map(item => item.value),
          barWidth: '40%',
          itemStyle: {
            borderRadius: [4, 4, 0, 0],
            color: function(params) {
              const colors = ['#5470c6', '#91cc75']
              return colors[params.dataIndex % colors.length]
            }
          },
          label: {
            show: true,
            position: 'top',
            formatter: '{c}%',
            fontSize: 14,
            fontWeight: 'bold'
          }
        }]
      }
    },
    userGrowthOption() {
      return {
        tooltip: {
          trigger: 'axis'
        },
        xAxis: {
          type: 'category',
          data: this.userGrowthData.map(item => item[0])
        },
        yAxis: {
          type: 'value',
          name: '新用户',
          axisLabel: {
            formatter: '{value}'
          }
        },
        series: [
          {
            data: this.userGrowthData.map(item => item[1]),
            type: 'line',
            smooth: true,
            areaStyle: {
              opacity: 0.2
            },
            lineStyle: {
              width: 3
            },
            symbol: 'circle',
            symbolSize: 8,
            itemStyle: {
              color: '#4caf50'
            }
          }
        ]
      }
    },
    orderStatusOption() {
      return {
        tooltip: {
          trigger: 'item',
          formatter: '{b}: {c} ({d}%)'
        },
        legend: {
          orient: 'vertical',
          left: 'left',
          top: 'center'
        },
        series: [
          {
            type: 'pie',
            radius: ['40%', '70%'],
            center: ['60%', '50%'],
            avoidLabelOverlap: false,
            itemStyle: {
              borderRadius: 10,
              borderColor: '#fff',
              borderWidth: 2
            },
            label: {
              show: false,
              position: 'center'
            },
            emphasis: {
              label: {
                show: true,
                fontSize: 16,
                fontWeight: 'bold'
              }
            },
            labelLine: {
              show: false
            },
            data: this.orderStatusData
          }
        ]
      }
    }
  },
  methods: {
    fmtPercent(value, signed = false) {
      return value == null ? '—' : (signed && value > 0 ? '+' : '') + value + '%'
    },
    async refreshData() {
      const request = ++this.request
      this.loading = true
      this.error = null
      this.refreshActivity()
      try {
        const result = await api.admin.getDashboardStats({ period: this.timePeriod })
        if (request !== this.request) return
        this.stats = result.stats
        this.period = result.period
        this.conversion = result.bookingConversion
        this.canManageSettings = result.can_manage_settings
        this.revenueData = result.revenueData
        this.popularDestinations = result.popularDestinations
        this.seatUtilization = result.seatUtilization
        this.userGrowthData = result.userGrowthData
        this.orderStatusData = result.orderStatusData
      } catch {
        if (request === this.request) this.error = '获取仪表盘数据失败，请稍后再试'
      } finally {
        if (request === this.request) this.loading = false
      }
    },
    async refreshActivity() {
      const request = ++this.liveRequest
      try {
        const data = await api.admin.analytics.getRealtimeData()
        if (request === this.liveRequest) this.live = data.current
      } catch {
        if (request === this.liveRequest) this.live = null
      }
    }
  },
  mounted() {
    this.refreshData()
    let minutes = 0
    this.refreshInterval = setInterval(() => {
      if (document.hidden || this.loading) return
      if (++minutes % 5 === 0) this.refreshData()
      else this.refreshActivity()
    }, 60000)
  },
  beforeUnmount() { clearInterval(this.refreshInterval) }
}
</script>

<style scoped>
.period-note { color: #52697e; font-size: 14px; line-height: 1.7; margin: 10px 0; }
.activity { border-block: 1px solid #dce6ef; margin-bottom: 22px; padding: 14px 0 6px; }
.activity h2 { color: #163b58; font-size: 17px; }
.activity small { color: #52697e; font-weight: 400; font-size: 13px; }
.activity-values { display: flex; gap: 12px 26px; margin-top: 14px; flex-wrap: wrap; color: #465e72; font-size: 14px; }
.activity-values b { color: #074370; font-size: 18px; }
.page-header, .header-actions { flex-wrap: wrap; gap: 12px; }
.admin-dashboard {
  padding: 20px clamp(14px, 3vw, 40px);
  width: 100%;
  box-sizing: border-box;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 30px;
  padding-bottom: 20px;
  border-bottom: 1px solid #eee;
}

.title {
  font-size: 24px;
  color: #333;
  margin: 0;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 15px;
}

.dashboard-stats {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 20px;
  margin-bottom: 30px;
}

.stat-card {
  background: white;
  border-radius: 12px;
  box-shadow: 0 2px 12px rgba(0, 0, 0, 0.08);
  padding: 24px;
  display: flex;
  align-items: center;
  transition: transform 0.2s, box-shadow 0.2s;
  border-left: 4px solid #3f51b5;
}

.stat-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.12);
}

.stat-flights {
  border-left-color: #3f51b5;
}

.stat-users {
  border-left-color: #4caf50;
}

.stat-orders {
  border-left-color: #ff9800;
}

.stat-revenue {
  border-left-color: #e91e63;
}

.stat-flights .stat-icon {
  color: #3f51b5;
}

.stat-users .stat-icon {
  color: #4caf50;
}

.stat-orders .stat-icon {
  color: #ff9800;
}

.stat-revenue .stat-icon {
  color: #e91e63;
}

.stat-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  margin-right: 20px;
}

.stat-icon i {
  font-size: 36px;
}

.stat-content {
  flex: 1;
}

.stat-value {
  font-size: 28px;
  font-weight: 700;
  color: #333;
  margin-bottom: 4px;
}

.stat-label {
  font-size: 14px;
  color: #888;
  margin-bottom: 6px;
}

.stat-trend {
  font-size: 13px;
  font-weight: 600;
  display: flex;
  align-items: center;
  gap: 4px;
}

.stat-trend i {
  font-size: 10px;
}

.stat-trend.up {
  color: #52c41a;
}

.stat-trend.down {
  color: #ff4d4f;
}

.dashboard-content {
  display: grid;
  grid-template-columns: 1fr;
  gap: 30px;
}

.quick-actions {
  background: white;
  border-radius: 10px;
  padding: 20px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
}

.quick-actions h2 {
  font-size: 18px;
  margin-top: 0;
  margin-bottom: 15px;
  color: #333;
}

.action-buttons {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.btn {
  padding: 10px 15px;
  border-radius: 8px;
  text-decoration: none;
  font-weight: 500;
  display: flex;
  align-items: center;
  font-size: 14px;
  transition: background 0.2s, transform 0.1s;
}

.btn i {
  margin-right: 8px;
}

.btn:active {
  transform: scale(0.98);
}

.btn-primary {
  background: #3f51b5;
  color: white;
}

.btn-primary:hover {
  background: #303f9f;
}

.charts-container {
  display: grid;
  grid-template-columns: 1fr;
  gap: 20px;
}

.chart-row {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(400px, 1fr));
  gap: 20px;
}

.chart-card {
  background: white;
  border-radius: 10px;
  padding: 20px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
}

.chart-card.large {
  grid-column: 1 / -1;
}

.chart-card h3 {
  font-size: 16px;
  margin-top: 0;
  margin-bottom: 15px;
  color: #333;
}

.chart-wrapper {
  height: 300px;
}

.loading-container {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 40px 0;
}

.loading-spinner {
  border: 4px solid #f3f3f3;
  border-top: 4px solid #3f51b5;
  border-radius: 50%;
  width: 40px;
  height: 40px;
  animation: spin 1s linear infinite;
}

@keyframes spin {
  0% {
    transform: rotate(0deg);
  }

  100% {
    transform: rotate(360deg);
  }
}

.loading-text {
  margin-top: 15px;
  color: #666;
  font-weight: 500;
}

.error-message {
  background-color: #ffebee;
  border: 1px solid #ffcdd2;
  border-radius: 4px;
  color: #b71c1c;
  padding: 15px;
  margin: 20px 0;
  display: flex;
  align-items: center;
}

.error-message i {
  margin-right: 10px;
  font-size: 20px;
}

.retry-button {
  margin-left: auto;
  background: #f44336;
  color: white;
  border: none;
  border-radius: 4px;
  padding: 5px 10px;
  cursor: pointer;
  transition: background 0.2s;
}

.retry-button:hover {
  background: #d32f2f;
}

@media (max-width: 1200px) {
  .dashboard-stats {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (max-width: 768px) {
  .page-header {
    flex-direction: column;
    align-items: flex-start;
    gap: 15px;
  }
  
  .dashboard-stats {
    grid-template-columns: 1fr;
  }
}
</style>