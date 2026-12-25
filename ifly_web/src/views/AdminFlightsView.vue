<template>
  <section class="admin-work">
    <header class="heading">
      <h1>航班管理</h1>
      <div class="schedule-actions">
        <el-button @click="importOpen = true">导入排班</el-button>
        <el-button :loading="downloading" :disabled="!total || loading" @click="download">导出筛选结果</el-button>
        <el-button type="primary" @click="edit()">添加航班</el-button>
      </div>
    </header>
    <el-dialog v-model="importOpen" title="导入航班排班" width="min(560px, 95vw)" :close-on-click-modal="false"
      :show-close="!importing" :close-on-press-escape="!importing" @closed="resetImport" destroy-on-close>
      <p class="import-hint">使用 UTF-8 CSV 文件。起降时间可填写 YYYY-MM-DD HH:mm:ss，默认按北京时间处理。</p>
      <p class="import-hint">航班号和计划起飞时间相同会更新该班次，其他时间将新增班次。修改已有班次的起飞时间请使用单条编辑。可选列留空时保留原值。</p>
      <el-button link type="primary" @click="template">下载空白模板</el-button>
      <div class="file-control">
        <input type="file" accept=".csv,text/csv" aria-label="选择排班 CSV" :disabled="importing" @change="selectFile" />
      </div>
      <el-alert v-if="importError" :title="importError" :closable="false" type="error" />
      <el-alert v-if="preview" :closable="false" type="info" show-icon
        :title="'将新增 ' + preview.created + ' 班，更新 ' + preview.updated + ' 班，未变更 ' + preview.unchanged + ' 班'" />
      <template #footer>
        <el-button :disabled="importing" @click="importOpen = false">取消</el-button>
        <el-button v-if="!preview" type="primary" :disabled="!file" :loading="importing" @click="upload(true)">校验并预览</el-button>
        <el-button v-else type="primary" :loading="importing" :disabled="!preview.created && !preview.updated"
          @click="upload(false)">确认导入</el-button>
      </template>
    </el-dialog>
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
    <el-dialog v-model="visible" :title="selected ? '编辑航班' : '添加航班'" width="min(750px, 95vw)" top="4vh"
      :close-on-click-modal="false" :show-close="!saving" :close-on-press-escape="!saving">
      <el-form class="editor" label-position="top" :disabled="saving" @submit.prevent="save">
        <el-form-item label="航班号"><el-input v-model.trim="form.flight_number" maxlength="10" /></el-form-item>
        <el-form-item label="航空公司"><el-input v-model.trim="form.airline_name" maxlength="50" /></el-form-item>
        <el-form-item label="出发地"><el-input v-model.trim="form.departure_city" maxlength="50" /></el-form-item>
        <el-form-item label="目的地"><el-input v-model.trim="form.arrival_city" maxlength="50" /></el-form-item>
        <el-form-item label="出发机场"><el-input v-model.trim="form.departure_airport" maxlength="80" placeholder="按实际班次填写，可留空" /></el-form-item>
        <el-form-item label="到达机场"><el-input v-model.trim="form.arrival_airport" maxlength="80" placeholder="按实际班次填写，可留空" /></el-form-item>
        <el-form-item label="出发机场三字码 / 航站楼">
          <div class="airport"><el-input v-model.trim="form.departure_airport_code" maxlength="3" placeholder="三字码" aria-label="出发机场代码" />
            <el-input v-model.trim="form.departure_terminal" maxlength="16" placeholder="航站楼" aria-label="出发航站楼" /></div>
        </el-form-item>
        <el-form-item label="到达机场三字码 / 航站楼">
          <div class="airport"><el-input v-model.trim="form.arrival_airport_code" maxlength="3" placeholder="三字码" aria-label="到达机场代码" />
            <el-input v-model.trim="form.arrival_terminal" maxlength="16" placeholder="航站楼" aria-label="到达航站楼" /></div>
        </el-form-item>
        <el-form-item label="起飞时间（北京时间）">
          <el-date-picker v-model="form.departure_time" type="datetime" format="YYYY-MM-DD HH:mm:ss" value-format="YYYY-MM-DDTHH:mm:ss" />
        </el-form-item>
        <el-form-item label="到达时间（北京时间）">
          <el-date-picker v-model="form.arrival_time" type="datetime" format="YYYY-MM-DD HH:mm:ss" value-format="YYYY-MM-DDTHH:mm:ss" />
        </el-form-item>
        <el-form-item label="实际起飞（选填，北京时间）">
          <el-date-picker v-model="form.actual_departure_time" type="datetime" placeholder="按实际记录填写"
            format="YYYY-MM-DD HH:mm:ss" value-format="YYYY-MM-DDTHH:mm:ss" @change="setDeparted" />
        </el-form-item>
        <el-form-item label="实际到达（选填，北京时间）">
          <el-date-picker v-model="form.actual_arrival_time" type="datetime" placeholder="按实际记录填写"
            format="YYYY-MM-DD HH:mm:ss" value-format="YYYY-MM-DDTHH:mm:ss" />
        </el-form-item>
        <el-form-item label="登机时间（选填，北京时间）">
          <el-date-picker v-model="form.boarding_time" type="datetime" placeholder="未公布时留空"
            format="YYYY-MM-DD HH:mm:ss" value-format="YYYY-MM-DDTHH:mm:ss" />
        </el-form-item>
        <el-form-item label="登机口（选填）"><el-input v-model.trim="form.gate" maxlength="10" placeholder="未分配时留空" /></el-form-item>
        <el-form-item label="是否直飞">
          <el-select v-model="form.direct_flight" clearable :value-on-clear="null" placeholder="未确认">
            <el-option label="直飞" :value="true" />
            <el-option label="经停" :value="false" />
          </el-select>
        </el-form-item>
        <el-form-item label="航线类型"><el-switch v-model="form.is_international" active-text="国际" inactive-text="国内" /></el-form-item>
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
        <el-form-item label="每排座位数">
          <el-input-number v-model="form.seats_per_row" :min="1" :max="26" :precision="0" controls-position="right" />
        </el-form-item>
        <el-form-item label="行李额度（公斤）">
          <el-input-number v-model="form.baggage_allowance" :min="0" :precision="0" controls-position="right" />
        </el-form-item>
        <el-form-item label="客舱服务" class="wide">
          <el-checkbox v-model="form.meal_service">餐食</el-checkbox>
          <el-checkbox v-model="form.wifi">Wi-Fi</el-checkbox>
          <el-checkbox v-model="form.entertainment">机上娱乐</el-checkbox>
          <el-checkbox v-model="form.power_outlet">电源插座</el-checkbox>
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
import { exportCsv, downloadCsv } from '@/utils/exportCsv'
import '@/styles/admin.css'

function flightForm(row) {
  const dateTime = value => value ? shanghaiTime(value).replace(' ', 'T') + ':' + String(new Date(value).getSeconds()).padStart(2, '0') : ''
  return {
    flight_number: row?.flight_number || '', airline_name: row?.airline_name || '',
    departure_city: row?.departure_city || '', arrival_city: row?.arrival_city || '',
    departure_time: dateTime(row?.departure_time), arrival_time: dateTime(row?.arrival_time),
    departure_airport: row?.departure_airport || '', arrival_airport: row?.arrival_airport || '',
    departure_airport_code: row?.departure_airport_code || '', arrival_airport_code: row?.arrival_airport_code || '',
    departure_terminal: row?.departure_terminal || '', arrival_terminal: row?.arrival_terminal || '',
    boarding_time: dateTime(row?.boarding_time) || null,
    actual_departure_time: dateTime(row?.actual_departure_time) || null,
    actual_arrival_time: dateTime(row?.actual_arrival_time) || null,
    direct_flight: row?.direct_flight ?? null,
    gate: row?.gate || '', is_international: row?.is_international ?? false,
    seats_per_row: row?.seats_per_row || 6, baggage_allowance: row?.baggage_allowance ?? 20,
    meal_service: row?.meal_service ?? true, wifi: row?.wifi ?? false,
    entertainment: row?.entertainment ?? false, power_outlet: row?.power_outlet ?? false,
    aircraft_type: row?.aircraft_type || '', capacity: row?.capacity ?? 180,
    price: row ? Number(row.price) : undefined, discount: row ? Number(row.discount) : 1,
    status: row?.status === 'full' ? 'scheduled' : row?.status || 'scheduled'
  }
}

export default {
  name: 'AdminFlightsView',
  components: { AdminTable },
  data: () => ({
    file: null, preview: null, importOpen: false, importing: false, downloading: false, importError: '',
    flights: [], error: '', loading: false, saving: false, selected: null, form: flightForm(),
    query: '', status: '', date: '', visible: false, statuses: flightStatuses,
    total: 0, page: 1, ordering: '', timer: null, requestId: 0
  }),
  computed: {
    filters() {
      return { search: this.query, status: this.status, date: this.date || undefined,
        ordering: this.ordering ? this.ordering + ',id' : undefined }
    },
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
    template() {
      exportCsv('航班排班模板', ['flight_number', 'departure_city', 'arrival_city', 'departure_time',
        'arrival_time', 'price', 'capacity', 'aircraft_type', 'airline_name', 'discount', 'seats_per_row',
        'baggage_allowance', 'is_international', 'direct_flight', 'meal_service', 'wifi', 'entertainment', 'power_outlet', 'gate',
        'departure_airport', 'arrival_airport', 'departure_airport_code', 'arrival_airport_code',
        'departure_terminal', 'arrival_terminal', 'boarding_time', 'status', 'actual_departure_time', 'actual_arrival_time'], [])
    },
    resetImport() {
      this.file = null
      this.preview = null
      this.importError = ''
    },
    selectFile(event) {
      this.resetImport()
      this.file = event.target.files[0]
    },
    async upload(preview) {
      if (!this.file || this.importing) return
      this.importing = true
      this.importError = ''
      try {
        const result = await api.admin.flights.importSchedule(this.file, preview)
        if (preview) this.preview = result
        else {
          this.importOpen = false
          this.$message.success('已新增 ' + result.created + ' 班，更新 ' + result.updated + ' 班')
          await this.load(1)
        }
      } catch (e) {
        this.preview = null
        this.importError = e.status === 0 && !preview
          ? '未收到导入结果，请刷新核对后再操作' : e.message || '排班导入失败'
      } finally { this.importing = false }
    },
    async download() {
      this.downloading = true
      try {
        downloadCsv('航班排班', await api.admin.flights.exportSchedule(this.filters))
      } catch { this.$message.error('航班导出失败，请稍后重试') }
      finally { this.downloading = false }
    },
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
          page, page_size: 10, ...this.filters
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
    setDeparted(value) {
      if (value) this.form.status = 'departed'
    },
    async save() {
      if (this.saving) return
      const data = { ...this.form }
      const required = ['flight_number', 'departure_city', 'arrival_city', 'departure_time', 'arrival_time',
        'aircraft_type', 'capacity', 'price', 'discount', 'seats_per_row']
      if (required.some(key => !data[key]) || data.baggage_allowance == null) {
        return this.$message.warning('请补全航班信息和票价')
      }
      if (data.actual_arrival_time && (!data.actual_departure_time || data.actual_arrival_time <= data.actual_departure_time)) {
        return this.$message.warning('实际到达时间须晚于实际起飞时间')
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

<style scoped>
.airport { display: flex; gap: 8px; min-width: 0; width: 100%; }
.schedule-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; }
.schedule-actions .el-button { margin: 0; }
.import-hint { line-height: 1.7; margin-bottom: 10px; }
.file-control { margin: 16px 0; }
.file-control input { max-width: 100%; }
</style>
