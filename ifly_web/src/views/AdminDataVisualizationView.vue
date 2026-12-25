<template>
  <div class="data-visualization">
    <div class="page-header">
      <h1>数据可视化中心</h1>
      <div class="date-filter">
        <el-date-picker v-model="dateRange" type="daterange" value-format="YYYY-MM-DD"
          range-separator="至" start-placeholder="开始日期" end-placeholder="结束日期"
          :clearable="false" @change="fetchData" />
        <el-button :loading="loading" @click="fetchData">刷新</el-button>
      </div>
    </div>
    <p class="chart-note">{{ notes[activeTab] }}</p>
    <el-alert v-if="error" :title="error" :closable="false" type="error" />
    <el-tabs v-model="activeTab" class="visualization-tabs" v-loading="loading">
      <el-tab-pane label="销售分析" name="sales">
        <div class="chart-container">
          <div class="chart-wrapper large">
            <h3>票面收入和订单数</h3>
            <div v-if="!hasSalesData" class="no-data-placeholder">
              <el-empty description="暂无数据" />
            </div>
            <v-chart v-else :option="salesTrendOption" autoresize />
          </div>
        </div>

        <div class="chart-container">
          <div class="chart-wrapper">
            <h3>支付方式分布</h3>
            <div v-if="!hasPaymentMethodData" class="no-data-placeholder">
              <el-empty description="暂无数据" />
            </div>
            <v-chart v-else :option="paymentMethodOption" autoresize />
          </div>

          <div class="chart-wrapper">
            <h3>机票价格区间分布</h3>
            <div v-if="!hasTicketPriceData" class="no-data-placeholder">
              <el-empty description="暂无数据" />
            </div>
            <v-chart v-else :option="ticketPriceRangeOption" autoresize />
          </div>
        </div>
      </el-tab-pane>

      <el-tab-pane label="用户画像" name="users">
        <div class="chart-container">
          <div class="chart-wrapper large">
            <h3>新增常用乘客年龄分布</h3>
            <div v-if="!hasUserAgeData" class="no-data-placeholder">
              <el-empty description="暂无数据" />
            </div>
            <v-chart v-else :option="userAgeOption" autoresize />
          </div>
        </div>

        <div class="chart-container">
          <div class="chart-wrapper large">
            <h3>用户增长趋势</h3>
            <div v-if="!hasUserGrowthData" class="no-data-placeholder">
              <el-empty description="暂无数据" />
            </div>
            <v-chart v-else :option="userGrowthOption" autoresize />
          </div>
        </div>
      </el-tab-pane>

      <el-tab-pane label="航班分析" name="flights">
        <div class="chart-container">
          <div class="chart-wrapper large">
            <h3>热门航线班次数</h3>
            <div v-if="!hasRouteMapData" class="no-data-placeholder">
              <el-empty description="暂无数据" />
            </div>
            <v-chart v-else :option="routeMapOption" autoresize />
          </div>
        </div>

        <div class="chart-container">
          <div class="chart-wrapper large">
            <h3>航线占座率</h3>
            <div v-if="!hasFlightLoadData" class="no-data-placeholder">
              <el-empty description="暂无数据" />
            </div>
            <v-chart v-else :option="flightLoadOption" autoresize />
          </div>
        </div>
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<script>
import { defineComponent } from 'vue'
import { shanghaiTime } from '@/utils/flightDisplay'
import VChart from '@/components/charts'

import api from '../services/api'

export default defineComponent({
  name: 'AdminDataVisualizationView',
  components: {
    VChart
  },
  data() {
    return {
      activeTab: 'sales',
      dateRange: [Date.now() - 29 * 86400000, Date.now()].map(stamp => shanghaiTime(stamp).slice(0, 10)),
      loading: false, error: '', request: 0,
      notes: {
        sales: '按下单日期统计已付款订单的有效票和已使用票。支付方式按订单计数，票价按机票计数。',
        users: '按常用乘客添加日期筛选，年龄按今天计算。活跃账号按月统计搜索、访问预订页或成功写入数据的账号。',
        flights: '按计划起飞日期筛选，排除已取消航班。占座率包含待支付预留，按座位总数加权。'
      },

      // 销售数据
      salesData: {
        dates: [],
        revenue: [],
        count: []
      },

      paymentMethods: [],
      ticketPriceRanges: [],

      // 用户数据
      userAgeData: [],
      userGrowthData: {
        dates: [],
        newUsers: [],
        activeUsers: []
      },

      // 航班数据
      flightLoadData: [],
      routeMapData: {
        cities: {},
        routes: []
      }
    }
  },
  computed: {
    // 数据存在性检查
    hasSalesData() {
      return (
        this.salesData.dates.length > 0 &&
        (this.salesData.revenue.some(v => v > 0) ||
          this.salesData.count.some(v => v > 0))
      )
    },
    hasPaymentMethodData() {
      return (
        this.paymentMethods.length > 0 &&
        this.paymentMethods.some(item => item.value > 0)
      )
    },
    hasTicketPriceData() {
      return (
        this.ticketPriceRanges.length > 0 &&
        this.ticketPriceRanges.some(item => item.value > 0)
      )
    },
    hasUserAgeData() {
      return (
        this.userAgeData.length > 0 &&
        this.userAgeData.some(item => item.count > 0)
      )
    },
    hasUserGrowthData() {
      return (
        this.userGrowthData.dates.length > 0 &&
        (this.userGrowthData.newUsers.some(v => v > 0) ||
          this.userGrowthData.activeUsers.some(v => v > 0))
      )
    },
    hasFlightLoadData() {
      return (
        this.flightLoadData.length > 0 &&
        this.flightLoadData.some(item => item.value != null)
      )
    },
    hasRouteMapData() {
      return this.routeMapData.routes.length > 0
    },

    salesTrendOption() {
      return {
        tooltip: {
          trigger: 'axis',
          axisPointer: {
            type: 'cross'
          }
        },
        legend: {
          data: ['销售额', '订单数']
        },
        grid: {
          left: '3%',
          right: '4%',
          bottom: '3%',
          containLabel: true
        },
        xAxis: {
          type: 'category',
          data: this.salesData.dates
        },
        yAxis: [
          {
            type: 'value',
            name: '销售额',
            axisLabel: {
              formatter: '{value}元'
            }
          },
          {
            type: 'value',
            name: '订单数',
            axisLabel: {
              formatter: '{value}单'
            }
          }
        ],
        series: [
          {
            name: '销售额',
            type: 'bar',
            data: this.salesData.revenue,
            itemStyle: {
              color: '#3f51b5'
            }
          },
          {
            name: '订单数',
            type: 'line',
            yAxisIndex: 1,
            data: this.salesData.count,
            lineStyle: {
              color: '#ff9800'
            },
            symbolSize: 8
          }
        ]
      }
    },

    paymentMethodOption() {
      return {
        tooltip: {
          trigger: 'item',
          formatter: '{b}: {c} ({d}%)'
        },
        legend: {
          orient: 'vertical',
          left: 'left'
        },
        series: [
          {
            name: '支付方式',
            type: 'pie',
            radius: '70%',
            center: ['55%', '50%'],
            data: this.paymentMethods,
            itemStyle: {
              borderRadius: 5,
              borderColor: '#fff',
              borderWidth: 1
            },
            emphasis: {
              itemStyle: {
                shadowBlur: 10,
                shadowOffsetX: 0,
                shadowColor: 'rgba(0, 0, 0, 0.5)'
              }
            },
            label: {
              formatter: '{b}: {d}%'
            }
          }
        ]
      }
    },

    ticketPriceRangeOption() {
      return {
        tooltip: {
          trigger: 'item',
          formatter: '{b}: {c} ({d}%)'
        },
        series: [
          {
            name: '票价分布',
            type: 'pie',
            radius: ['30%', '70%'],
            center: ['50%', '50%'],
            roseType: 'area',
            itemStyle: {
              borderRadius: 5,
              borderColor: '#fff',
              borderWidth: 1
            },
            data: this.ticketPriceRanges
          }
        ]
      }
    },

    userAgeOption() {
      // 转换数据格式以适配饼图
      const chartData = this.userAgeData.map(item => ({
        name: item.age_range,
        value: item.count
      }))

      return {
        tooltip: {
          trigger: 'item',
          formatter: '{b}: {c} ({d}%)'
        },
        series: [
          {
            name: '年龄分布',
            type: 'pie',
            radius: '70%',
            center: ['50%', '50%'],
            data: chartData,
            emphasis: {
              itemStyle: {
                shadowBlur: 10,
                shadowOffsetX: 0,
                shadowColor: 'rgba(0, 0, 0, 0.5)'
              }
            }
          }
        ]
      }
    },

    userGrowthOption() {
      return {
        tooltip: {
          trigger: 'axis'
        },
        legend: {
          data: ['新增用户', '活跃用户']
        },
        xAxis: {
          type: 'category',
          data: this.userGrowthData.dates,
          name: '月份'
        },
        yAxis: [
          {
            type: 'value',
            name: '新增用户',
            axisLabel: {
              formatter: '{value}人'
            }
          },
          {
            type: 'value',
            name: '活跃用户',
            axisLabel: {
              formatter: '{value}人'
            }
          }
        ],
        series: [
          {
            name: '新增用户',
            type: 'bar',
            data: this.userGrowthData.newUsers,
            itemStyle: {
              color: '#4caf50'
            }
          },
          {
            name: '活跃用户',
            type: 'line',
            yAxisIndex: 1,
            data: this.userGrowthData.activeUsers,
            itemStyle: {
              color: '#2196f3'
            },
            lineStyle: {
              width: 3
            },
            symbolSize: 8,
            smooth: true
          }
        ]
      }
    },

    routeMapOption() {
      // 从真实数据构建航线图
      const routes = this.routeMapData.routes || []
      const routeNames = routes.map(r => `${r.from}-${r.to}`)
      const routeCounts = routes.map(r => r.value || r.count || 0)

      return {
        tooltip: {
          trigger: 'axis'
        },
        xAxis: {
          type: 'category',
          data: routeNames.slice(0, 10),
          axisLabel: {
            rotate: 30
          }
        },
        yAxis: {
          type: 'value',
          name: '航班数量'
        },
        series: [
          {
            data: routeCounts.slice(0, 10),
            type: 'bar',
            barWidth: '40%',
            itemStyle: {
              color: function (params) {
                const colorList = [
                  '#3f51b5',
                  '#4caf50',
                  '#ff9800',
                  '#f44336',
                  '#9c27b0',
                  '#00bcd4',
                  '#795548',
                  '#607d8b',
                  '#e91e63',
                  '#009688'
                ]
                return colorList[params.dataIndex % colorList.length]
              },
              borderRadius: [5, 5, 0, 0]
            },
            label: {
              show: true,
              position: 'top'
            }
          }
        ]
      }
    },

    flightLoadOption() {
      // 从真实数据构建占座率图表
      const loadData = this.flightLoadData || []

      return {
        tooltip: {
          trigger: 'axis',
          axisPointer: {
            type: 'shadow'
          },
          formatter: '{b}: {c}%'
        },
        grid: {
          left: '3%',
          right: '4%',
          bottom: '3%',
          containLabel: true
        },
        xAxis: {
          type: 'value',
          name: '占座率(%)',
          max: 100
        },
        yAxis: {
          type: 'category',
          data: loadData.map(item => item.name)
        },
        series: [
          {
            name: '占座率',
            type: 'bar',
            data: loadData.map(item => item.value),
            itemStyle: {
              color: function (params) {
                const value = params.value
                if (value >= 80) return '#4caf50'
                if (value >= 60) return '#ff9800'
                return '#f44336'
              },
              borderRadius: [0, 5, 5, 0]
            },
            label: {
              show: true,
              position: 'right',
              formatter: '{c}%'
            }
          }
        ]
      }
    }
  },
  watch: { activeTab: 'fetchData' },
  mounted() { this.fetchData() },
  methods: {
    async fetchData() {
      const request = ++this.request
      const tab = this.activeTab
      const params = { start_date: this.dateRange[0], end_date: this.dateRange[1] }
      const analytics = api.admin.analytics
      this.loading = true
      this.error = ''
      if (tab === 'sales') {
        this.salesData = { dates: [], revenue: [], count: [] }
        this.paymentMethods = []
        this.ticketPriceRanges = []
      } else if (tab === 'users') {
        this.userAgeData = []
        this.userGrowthData = { dates: [], newUsers: [], activeUsers: [] }
      } else {
        this.flightLoadData = []
        this.routeMapData = { cities: {}, routes: [] }
      }
      try {
        if (tab === 'sales') {
          const [sales, details] = await Promise.all([
            analytics.getSalesTrend(params), analytics.getVisualizationData(params)
          ])
          if (request !== this.request) return
          const trend = sales.sales_trend
          this.salesData = {
            dates: trend.map(item => item.date), revenue: trend.map(item => item.revenue),
            count: trend.map(item => item.order_count)
          }
          const names = { wechat: '微信支付', alipay: '支付宝', creditcard: '信用卡' }
          this.paymentMethods = details.payment_methods.map(row => ({ ...row, name: names[row.name] || row.name }))
          this.ticketPriceRanges = details.ticket_price_ranges
        } else if (tab === 'users') {
          const data = await analytics.getUserAnalytics(params)
          if (request !== this.request) return
          this.userAgeData = data.age_distribution
          this.userGrowthData = {
            dates: data.user_growth.map(item => item.month),
            newUsers: data.user_growth.map(item => item.new_users),
            activeUsers: data.user_growth.map(item => item.active_users)
          }
        } else {
          const data = await analytics.getFlightAnalytics(params)
          if (request !== this.request) return
          this.flightLoadData = data.flight_load
          this.routeMapData = data.route_map
        }
      } catch (error) {
        if (request === this.request) this.error = error.message || '数据加载失败，请刷新重试'
      } finally {
        if (request === this.request) this.loading = false
      }
    }
  }
})
</script>

<style scoped>
.data-visualization {
  padding: 20px 40px;
  width: 100%;
  box-sizing: border-box;
}

.page-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
}

.page-header h1 {
  font-size: 24px;
  margin: 0;
  color: #333;
}

.chart-container {
  display: flex;
  gap: 20px;
  margin-bottom: 20px;
}

.chart-wrapper {
  flex: 1;
  background-color: white;
  border-radius: 10px;
  padding: 15px;
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
  height: 400px;
  display: flex;
  flex-direction: column;
}

.chart-wrapper.large {
  width: 100%;
}

.chart-wrapper h3 {
  font-size: 16px;
  margin-top: 0;
  margin-bottom: 15px;
  color: #333;
  font-weight: 500;
  border-bottom: 1px solid #eee;
  padding-bottom: 10px;
}

.visualization-tabs {
  margin-bottom: 20px;
}

.no-data-placeholder {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
}

@media (max-width: 992px) {
  .chart-container {
    flex-direction: column;
  }
}

.date-filter, .page-header { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }
.date-filter { max-width: 100%; }
.date-filter .el-date-editor { max-width: 100%; }
.chart-note { margin-bottom: 14px; color: #52697e; line-height: 1.7; font-size: 14px; }
.chart-wrapper { min-width: 0; }
.chart-wrapper :deep(.echarts) { flex: 1; min-height: 250px; }
@media (max-width: 992px) {
  .chart-wrapper { flex: none; width: 100%; }
  .data-visualization { padding: 20px 14px; }
}
</style>
