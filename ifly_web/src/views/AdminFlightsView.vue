<template>
  <section class="admin-work">
    <header class="heading">
      <h1>航班管理</h1>
      <el-button type="primary" @click="edit()">添加航班</el-button>
    </header>
    <div class="tools">
      <el-input v-model.trim="query" clearable placeholder="搜索航班号、航司或城市" prefix-icon="Search" @keyup.enter="search" />
      <el-date-picker v-model="date" type="date" value-format="YYYY-MM-DD" placeholder="起飞日期" />
      <el-radio-group v-model="status" aria-label="航班状态">
        <el-radio-button value="">全部</el-radio-button>
        <el-radio-button v-for="(label, key) in statuses" :key="key" :value="key">{{ label }}</el-radio-button>
      </el-radio-group>
    </div>
    <el-alert v-if="error" type="error" :closable="false">
      {{ error }} <el-button link type="primary" @click="load()">重新加载</el-button>
    </el-alert>
    <AdminTable v-else v-loading="loading" :rows="flights" :total="total" :current-page="page"
      @page="load" @sort="sort">
      <el-table-column label="航班" prop="flight_number" sortable="custom" min-width="125">
        <template #default="{ row }"><strong>{{ row.flight_number }}</strong><span class="sub">{{ row.airline_name || row.aircraft_type }}</span></template>
      </el-table-column>
      <el-table-column label="出发地" prop="departure_city" sortable="custom" min-width="100" />
      <el-table-column label="目的地" prop="arrival_city" sortable="custom" min-width="100" />
      <el-table-column label="起飞时间 / 到达时间" prop="departure_time" sortable="custom" min-width="186">
        <template #default="{ row }">{{ time(row.departure_time) }}<span class="sub">{{ time(row.arrival_time) }}</span></template>
      </el-table-column>
      <el-table-column label="状态" prop="status" sortable="custom" min-width="95">
        <template #default="{ row }">
          <el-tag :type="({ scheduled: 'success', full: 'warning', departed: 'info', canceled: 'danger' })[row.status]">{{ statuses[row.status] }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="余座 / 总座" prop="available_seats" sortable="custom" min-width="124" align="right">
        <template #default="{ row }">{{ row.available_seats }} / {{ row.capacity }}</template>
      </el-table-column>
      <el-table-column label="经济舱票价" min-width="124" align="right">
        <template #default="{ row }">{{ yuan(row.cabin_fares.economy) }}</template>
      </el-table-column>
      <el-table-column label="操作" width="204" fixed="right">
        <template #default="{ row }">
          <el-button link type="primary" @click="edit(row)">编辑</el-button>
          <el-button link type="primary" @click="open('adminFlightPassengers', row.id)">乘客</el-button>
          <el-button link type="primary" @click="open('adminFlightPricing', row.id)">调价</el-button>
          <el-button link type="danger" :disabled="saving" @click="remove(row)">删除</el-button>
        </template>
      </el-table-column>
    </AdminTable>
    <el-dialog v-model="visible" :title="selected ? '编辑航班' : '添加航班'" width="610px"
      :close-on-click-modal="false" :show-close="!saving" :close-on-press-escape="!saving">
      <el-form class="editor" label-position="top" :disabled="saving" @submit.prevent="save">
        <el-form-item label="航班号"><el-input v-model.trim="form.flight_number" maxlength="10" /></el-form-item>
        <el-form-item label="航空公司"><el-input v-model.trim="form.airline_name" maxlength="50" /></el-form-item>
        <el-form-item label="出发地"><el-input v-model.trim="form.departure_city" maxlength="50" /></el-form-item>
        <el-form-item label="目的地"><el-input v-model.trim="form.arrival_city" maxlength="50" /></el-form-item>
        <el-form-item label="起飞时间（北京时间）">
          <el-date-picker v-model="form.departure_time" type="datetime" format="YYYY-MM-DD HH:mm:ss" value-format="YYYY-MM-DDTHH:mm:ss" />
        </el-form-item>
        <el-form-item label="到达时间（北京时间）">
          <el-date-picker v-model="form.arrival_time" type="datetime" format="YYYY-MM-DD HH:mm:ss" value-format="YYYY-MM-DDTHH:mm:ss" />
        </el-form-item>
        <el-form-item label="飞机型号"><el-input v-model.trim="form.aircraft_type" maxlength="50" /></el-form-item>
        <el-form-item :label="'总座位数' + (selected ? '（已占用 ' + occupied + '）' : '')">
          <el-input-number v-model="form.capacity" :min="Math.max(1, occupied)" :precision="0" controls-position="right" />
        </el-form-item>
        <el-form-item label="经济舱基准票价（元）">
          <el-input-number v-model="form.price" :min="0.01" :precision="2" controls-position="right" />
        </el-form-item>
        <el-form-item label="折扣率（0.90 为九折）">
          <el-input-number v-model="form.discount" :min="0.01" :max="1" :step="0.01" :precision="2" controls-position="right" />
        </el-form-item>
        <el-form-item label="状态" class="wide">
          <el-radio-group v-model="form.status">
            <el-radio-button value="scheduled">{{ form.capacity === occupied ? '已满' : '已计划' }}</el-radio-button>
            <el-radio-button value="departed">已起飞</el-radio-button>
            <el-radio-button value="canceled">已取消</el-radio-button>
          </el-radio-group>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="saving" @click="visible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存航班</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<script>
import AdminTable from '@/components/AdminTable.vue'
import api from '@/services/api'
import { flightStatuses, shanghaiTime, yuan } from '@/utils/flightDisplay'
import '@/styles/admin.css'

function flightForm(row) {
  const dateTime = value => value ? shanghaiTime(value).replace(' ', 'T') + ':' + String(new Date(value).getSeconds()).padStart(2, '0') : ''
  return {
    flight_number: row?.flight_number || '', airline_name: row?.airline_name || '',
    departure_city: row?.departure_city || '', arrival_city: row?.arrival_city || '',
    departure_time: dateTime(row?.departure_time), arrival_time: dateTime(row?.arrival_time),
    aircraft_type: row?.aircraft_type || '', capacity: row?.capacity ?? 180,
    price: row ? Number(row.price) : undefined, discount: row ? Number(row.discount) : 1,
    status: row?.status === 'full' ? 'scheduled' : row?.status || 'scheduled'
  }
}

export default {
  name: 'AdminFlightsView',
  components: { AdminTable },
  data: () => ({
    flights: [], error: '', loading: false, saving: false, selected: null, form: flightForm(),
    query: '', status: '', date: '', visible: false, statuses: flightStatuses,
    total: 0, page: 1, ordering: '', timer: null, requestId: 0
  }),
  computed: {
    occupied() {
      return this.selected ? this.selected.capacity - this.selected.available_seats : 0
    }
  },
  watch: {
    query() {
      clearTimeout(this.timer)
      this.timer = setTimeout(this.search, 300)
    },
    date: 'search',
    status: 'search'
  },
  mounted() { this.load() },
  beforeUnmount() { clearTimeout(this.timer) },
  methods: {
    time: shanghaiTime, yuan,
    sort(ordering) {
      this.ordering = ordering
      this.search()
    },
    search() {
      clearTimeout(this.timer)
      this.load(1)
    },
    async load(page = this.page) {
      const request = ++this.requestId
      this.loading = true
      this.error = ''
      try {
        const response = await api.admin.flights.getList({
          page, page_size: 10, search: this.query, status: this.status, date: this.date || undefined,
          ordering: this.ordering ? this.ordering + ',id' : undefined
        })
        if (request !== this.requestId) return
        this.flights = response.results
        this.total = response.count
        this.page = page
      } catch (error) {
        if (request !== this.requestId) return
        if (error.status === 404 && page > 1) return this.load(1)
        this.error = error.message || '无法加载航班'
      } finally {
        if (request === this.requestId) this.loading = false
      }
    },
    open(name, flightId) {
      this.$router.push({ name, params: { flightId } })
    },
    edit(row) {
      this.selected = row || null
      this.form = flightForm(row)
      this.visible = true
    },
    async save() {
      if (this.saving) return
      const data = { ...this.form }
      if (Object.keys(data).some(key => key !== 'airline_name' && !data[key])) {
        return this.$message.warning('请补全航班信息和票价')
      }
      if (data.departure_time >= data.arrival_time) return this.$message.warning('到达时间必须晚于起飞时间')
      if (this.selected) {
        const original = flightForm(this.selected)
        Object.keys(data).forEach(key => { if (data[key] === original[key]) delete data[key] })
        if (!Object.keys(data).length) { this.visible = false; return }
      }
      if (data.status === 'canceled' && this.selected) {
        if (!await this.$confirm('确认取消航班 ' + this.selected.flight_number + '？已有订单将保留。', '取消航班',
          { type: 'warning', confirmButtonText: '确认取消航班', cancelButtonText: '返回' }).catch(() => false)) return
      }
      this.saving = true
      try {
        if (this.selected) await api.admin.flights.update(this.selected.id, data)
        else await api.admin.flights.create(data)
        this.visible = false
        this.$message.success('航班已保存')
        await this.load()
      } catch { /* 接口已展示校验信息，保留当前表单。 */ }
      finally { this.saving = false }
    },
    async remove(row) {
      const confirmed = await this.$confirm('删除航班 ' + row.flight_number + ' 后无法恢复。', '确认删除',
        { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' }).catch(() => false)
      if (!confirmed) return
      this.saving = true
      try {
        await api.admin.flights.delete(row.id)
        await this.load(this.flights.length === 1 ? Math.max(1, this.page - 1) : this.page)
        this.$message.success('航班已删除')
      } catch { /* 删除失败时保留原记录。 */ }
      finally { this.saving = false }
    }
  }
}
</script>
