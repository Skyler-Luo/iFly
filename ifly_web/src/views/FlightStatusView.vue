<template>
  <main class="status-page">
    <header>
      <div>
        <h1>航班动态</h1>
        <p>按起飞日期查询，所有时刻均为北京时间。</p>
      </div>
      <el-button v-if="signedIn" type="primary" plain @click="subscriptions">
        <el-icon><Bell /></el-icon> 我的订阅
      </el-button>
    </header>

    <section class="search">
      <el-radio-group v-model="mode" aria-label="查询方式">
        <el-radio-button value="number">按航班号</el-radio-button>
        <el-radio-button value="route">按起降地</el-radio-button>
      </el-radio-group>
      <el-form label-position="top" @submit.prevent="search">
        <el-form-item label="航班号" v-if="mode === 'number'">
          <el-input v-model.trim="number" clearable maxlength="10" placeholder="例如 MU565 或 565" />
        </el-form-item>
        <template v-else>
          <el-form-item label="出发城市">
            <el-select v-model="from" filterable allow-create default-first-option placeholder="出发地">
              <el-option v-for="city in cities" :key="city" :label="city" :value="city" />
            </el-select>
          </el-form-item>
          <el-form-item label="到达城市">
            <el-select v-model="to" filterable allow-create default-first-option placeholder="目的地">
              <el-option v-for="city in cities" :key="city" :label="city" :value="city" />
            </el-select>
          </el-form-item>
        </template>
        <el-form-item label="起飞日期">
          <el-date-picker v-model="date" type="date" value-format="YYYY-MM-DD" placeholder="选择日期" />
        </el-form-item>
        <el-button type="primary" native-type="submit" :loading="loading" icon="Search">查询航班</el-button>
      </el-form>
    </section>

    <div class="result-head">
      <h2>{{ title }}<small v-if="!loading && !error && view !== 'next'">共 {{ count }} 个航班</small></h2>
      <el-button link type="primary" :disabled="loading" icon="Refresh" @click="load(page)">刷新动态</el-button>
    </div>
    <section v-loading="loading" class="result" aria-live="polite">
      <el-alert v-if="error" type="error" :closable="false">
        {{ error }} <el-button link type="primary" @click="load(page)">重新查询</el-button>
      </el-alert>
      <el-empty v-else-if="!loading && !flights.length" :image-size="84"
        :description="view === 'subscriptions' ? '还没有订阅航班，可先查询航班再订阅' : '未查到航班，请核对航班号、城市和起飞日期'" />
      <article v-for="flight in flights" :key="flight.id">
        <div class="identity">
          <strong>{{ flight.flight_number }}</strong>
          <span>{{ flight.airline_name }} {{ flight.aircraft_type }}</span>
          <span v-if="flight.boarding_time && flight.status !== 'canceled'">登机 {{ time(flight.boarding_time) }}</span>
          <span v-if="flight.gate && flight.status !== 'canceled'" class="gate">登机口 {{ flight.gate }}</span>
        </div>
        <div class="route">
          <div>
            <strong>{{ flight.departure_city }}</strong>
            <small v-if="flight.departure_airport || flight.departure_airport_code || flight.departure_terminal">
              {{ flight.departure_airport || flight.departure_airport_code }} {{ flight.departure_terminal }}
            </small>
            <time :datetime="flight.departure_time">计划 {{ time(flight.departure_time) }}</time>
            <time v-if="flight.actual_departure_time" :datetime="flight.actual_departure_time"
              class="observed">实际 {{ time(flight.actual_departure_time) }}</time>
          </div>
          <div class="journey"><span>{{ duration(flight) }}</span><span class="line"></span></div>
          <div>
            <strong>{{ flight.arrival_city }}</strong>
            <small v-if="flight.arrival_airport || flight.arrival_airport_code || flight.arrival_terminal">
              {{ flight.arrival_airport || flight.arrival_airport_code }} {{ flight.arrival_terminal }}
            </small>
            <time :datetime="flight.arrival_time">计划 {{ time(flight.arrival_time) }}</time>
            <time v-if="flight.actual_arrival_time" :datetime="flight.actual_arrival_time"
              class="observed">实际 {{ time(flight.actual_arrival_time) }}</time>
          </div>
        </div>
        <el-tag :type="tags[flight.status]" effect="light">{{ flight.actual_arrival_time ? '已到达' : statuses[flight.status] || '待确认' }}</el-tag>
        <div class="action">
          <el-button v-if="view === 'next'" type="primary" plain @click="quickSearch(flight)">查看动态</el-button>
          <el-button v-else-if="flight.subscribed || ['scheduled', 'full'].includes(flight.status)"
            :type="flight.subscribed ? 'default' : 'primary'" :loading="changing === flight.id"
            :disabled="changing !== null" @click="toggle(flight)">
            {{ flight.subscribed ? '取消订阅' : '订阅动态' }}
          </el-button>
        </div>
      </article>
    </section>
    <el-pagination v-if="view !== 'next' && count > pageSize && !error" background :total="count"
      :page-size="pageSize" :current-page="page" :pager-count="5" layout="prev, pager, next" @current-change="load" />
    <p class="note">实际起降时间和登机口由运营人员更新。未记录实际时间时，仅显示计划时刻。订阅后，航班信息变更时会收到
      <router-link :to="{ name: 'notifications' }">站内消息</router-link>。
    </p>
  </main>
</template>

<script>
import api from '@/services/api'
import tokenManager from '@/utils/tokenManager'
import { flightStatuses, shanghaiTime } from '@/utils/flightDisplay'

const today = () => shanghaiTime(new Date()).slice(0, 10)
const text = value => typeof value === 'string' ? value.trim() : ''

export default {
  name: 'FlightStatusView',
  data: () => ({
    mode: 'number', number: '', from: '', to: '', date: today(), signedIn: tokenManager.isAuthenticated(),
    loading: false, error: '', view: 'next', params: {}, flights: [], page: 1, count: 0,
    pageSize: 8, requestId: 0, changing: null, statuses: flightStatuses,
    tags: { scheduled: 'success', canceled: 'danger', full: 'warning', departed: 'info' },
    cities: ['北京', '上海', '广州', '深圳', '成都', '杭州', '西安', '重庆', '南京', '武汉', '厦门', '长沙']
  }),
  computed: {
    title() {
      if (this.view === 'subscriptions') return '我的订阅'
      if (this.view === 'next') return '即将起飞'
      const p = this.params
      const query = p.flight_number || p.flight_digits || (p.departure_city + ' → ' + p.arrival_city)
      return query + ' · ' + p.departure_date
    }
  },
  watch: {
    '$route.fullPath': { immediate: true, handler() { if (this.$route.name === 'flightStatus') this.applyRoute() } }
  },
  async created() {
    try {
      const response = await api.core.getCities()
      const cities = (response.results || response).map(city => typeof city === 'string' ? city : city.name).filter(Boolean)
      if (cities.length) this.cities = [...new Set(cities)]
    } catch { /* 城市列表不可用时仍可手动输入。 */ }
  },
  methods: {
    time: shanghaiTime,
    duration(flight) {
      const minutes = Math.round((new Date(flight.arrival_time) - new Date(flight.departure_time)) / 60000)
      return minutes > 0 ? Math.floor(minutes / 60) + '小时' + (minutes % 60) + '分' : ''
    },
    applyRoute() {
      const query = this.$route.query
      const number = text(query.flightNo).toUpperCase()
      const from = text(query.from)
      const to = text(query.to)
      if (query.subscribed === '1') {
        if (!tokenManager.isAuthenticated()) return this.login()
        this.view = 'subscriptions'
        this.params = { subscribed: true, ordering: '-departure_time' }
      } else if (number || (from && to)) {
        this.view = 'results'
        this.date = text(query.date) || today()
        this.mode = number ? 'number' : 'route'
        this.number = number
        this.from = from
        this.to = to
        this.params = { departure_date: this.date }
        if (number) this.params[/^[0-9]+$/.test(number) ? 'flight_digits' : 'flight_number'] = number
        else Object.assign(this.params, { departure_city: from, arrival_city: to })
      } else {
        this.view = 'next'
        this.params = { status: 'scheduled', ordering: 'departure_time' }
      }
      this.load(1)
    },
    navigate(query) {
      const route = { name: 'flightStatus', query }
      if (this.$router.resolve(route).fullPath === this.$route.fullPath) return this.applyRoute()
      this.$router.push(route)
    },
    search() {
      if (!this.date) return this.$message.warning('请选择起飞日期')
      if (this.mode === 'number') {
        if (!this.number.trim()) return this.$message.warning('请输入航班号')
        this.navigate({ flightNo: this.number.trim().toUpperCase(), date: this.date })
      } else {
        if (!this.from || !this.to || this.from === this.to) return this.$message.warning('请选择不同的出发和到达城市')
        this.navigate({ from: this.from, to: this.to, date: this.date })
      }
    },
    quickSearch(flight) {
      this.navigate({ flightNo: flight.flight_number, date: shanghaiTime(flight.departure_time).slice(0, 10) })
    },
    subscriptions() { this.navigate({ subscribed: '1' }) },
    login() { this.$router.push({ name: 'login', query: { redirect: this.$route.fullPath } }) },
    async load(page) {
      const id = ++this.requestId
      this.loading = true
      this.error = ''
      this.flights = []
      this.page = page
      try {
        const params = { ...this.params, page, page_size: this.pageSize }
        if (this.view === 'next') {
          params.departure_time_after = new Date().toISOString()
          params.page_size = 5
        }
        const response = await api.flights.getList(params)
        if (id !== this.requestId) return
        this.flights = response.results ?? response
        this.count = response.count ?? this.flights.length
      } catch (error) {
        if (id !== this.requestId) return
        if (page > 1 && error.status === 404) return this.load(1)
        this.error = error.message || '无法获取航班动态'
        this.count = 0
      } finally {
        if (id === this.requestId) this.loading = false
      }
    },
    async toggle(flight) {
      if (!tokenManager.isAuthenticated()) return this.login()
      if (this.changing !== null) return
      this.changing = flight.id
      try {
        const action = flight.subscribed ? api.flights.unsubscribe : api.flights.subscribe
        const result = await action(flight.id)
        flight.subscribed = result.subscribed
        this.$message.success(result.subscribed ? '已订阅，航班变动将通过站内消息通知' : '已取消订阅')
        if (this.view === 'subscriptions') {
          await this.load(this.flights.length === 1 ? Math.max(1, this.page - 1) : this.page)
        }
      } catch { /* 失败时保留原有订阅状态。 */ }
      finally { this.changing = null }
    }
  }
}
</script>

<style scoped>
.status-page { width: 100%; max-width: 1120px; margin: 0 auto; padding: 32px clamp(14px, 4vw, 42px); color: #172f47; box-sizing: border-box; min-width: 0; }
header, .result-head { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
h1, h2, p { margin: 0; }
h1 { color: #00468c; font-size: 28px; margin-bottom: 6px; }
header p, .note, article span, small, time { font-size: 14px; color: #506a81; font-weight: normal; line-height: 1.7; }
.search { background: #fff; border: 1px solid #dce6f1; padding: 22px; border-radius: 10px; margin: 22px 0 28px; }
.el-form { display: flex; align-items: flex-end; flex-wrap: wrap; gap: 16px; margin-top: 18px; }
.el-form-item { flex: 1 1 180px; min-width: 0; margin: 0; }
.el-form :deep(.el-date-editor) { width: 100%; }
h2 { font-size: 18px; font-weight: 600; }
small { margin-left: 12px; white-space: nowrap; }
.result { min-height: 100px; margin-top: 14px; background: #fff; border-radius: 10px; border: 1px solid #dce6f1; }
article { display: grid; grid-template-columns: 1fr 2.6fr 76px 104px; padding: 20px 22px; gap: 18px; align-items: center; }
article + article { border-top: 1px solid #e0e9f0; }
article strong { display: block; font-size: 17px; font-weight: 600; }
.identity strong { font-size: 19px; color: #00468c; }
.route { display: flex; align-items: center; gap: 12px; justify-content: space-between; font-variant-numeric: tabular-nums; }
.gate, time { display: block; }
article .gate, article time.observed { color: #006854; font-weight: 600; }
.route > div:last-child, .action { text-align: right; }
.journey { flex: 1; min-width: 70px; text-align: center; }
.journey span { font-size: 12px; }
.line { display: block; height: 1px; background: #8aa9c1; margin-top: 3px; position: relative; }
.line::after { content: ''; position: absolute; right: 0; top: -3px; border: 4px solid transparent; border-left-color: #678eae; border-right: 0; }
.el-pagination { justify-content: center; margin-top: 20px; }
.note { margin-top: 22px; }
.note a { color: #006bad; }
@media (max-width: 850px) {
  article { grid-template-columns: 1fr auto auto; gap: 12px; padding: 16px; }
  .route { grid-column: 1 / -1; grid-row: 2; }
  .journey { max-width: 130px; }
}
@media (max-width: 520px) {
  .status-page { padding-top: 20px; }
  .el-form > .el-button { width: 100%; }
  .search { padding: 16px; }
  time { display: block; width: 92px; font-size: 13px; }
  .route { gap: 6px; }
  .journey { min-width: 58px; }
  .journey span { font-size: 11px; }
}
</style>
