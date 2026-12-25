<template>
  <div class="admin-work">
    <div class="heading">
      <h1>系统日志</h1>
      <div>
        <el-button :loading="loading" @click="load">刷新</el-button>
        <el-button type="primary" :disabled="loading || !filteredLogs.length" @click="exportLogs">
          导出筛选结果
        </el-button>
      </div>
    </div>
    <div class="tools">
      <el-date-picker v-model="dates" type="daterange" range-separator="至"
        start-placeholder="开始日期" end-placeholder="结束日期" value-format="YYYY-MM-DD" @change="load" />
      <el-select v-model="level" placeholder="全部级别" clearable aria-label="日志级别" @change="load">
        <el-option v-for="(label, key) in levels" :key="key" :value="key" :label="label + ' ' + key" />
      </el-select>
      <el-select v-model="limit" aria-label="读取数量" @change="load">
        <el-option v-for="n in [100, 500, 1000]" :key="n" :value="n" :label="'最新 ' + n + ' 条'" />
      </el-select>
      <el-select v-model="source" placeholder="全部组件" aria-label="来源组件" clearable filterable>
        <el-option v-for="name in sources" :key="name" :value="name" :label="name" />
      </el-select>
      <el-input v-model.trim="search" clearable placeholder="搜索已加载的日志内容" />
      <el-button @click="reset">重置</el-button>
    </div>
    <div class="summary">
      <span>已加载 {{ logs.length }} 条，筛选后 {{ filteredLogs.length }} 条</span>
      <span class="sub">导出包含筛选结果的全部分页</span>
    </div>
    <el-alert v-if="notice" :title="notice" type="warning" :closable="false" show-icon />
    <AdminTable v-loading="loading" :rows="filteredLogs">
      <el-table-column prop="timestamp" label="记录时间" width="210" sortable="custom" />
      <el-table-column prop="level" label="级别" width="122" sortable="custom">
        <template #default="{ row }">
          <el-tag :type="tags[row.level]">{{ row.level }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column prop="source" label="组件" width="146" sortable="custom" show-overflow-tooltip />
      <el-table-column prop="message" label="日志内容" min-width="250" show-overflow-tooltip />
      <el-table-column label="操作" fixed="right" width="80">
        <template #default="{ row }"><el-button link type="primary" @click="detail = row">详情</el-button></template>
      </el-table-column>
    </AdminTable>
    <el-dialog :model-value="!!detail" title="日志详情" width="660px" @close="detail = null">
      <template v-if="detail">
        <div class="summary">{{ detail.timestamp }} · {{ detail.level }} · {{ detail.source }}</div>
        <pre class="log-message">{{ detail.message }}</pre>
      </template>
    </el-dialog>
  </div>
</template>

<script>
import api from '@/services/api'
import AdminTable from '@/components/AdminTable.vue'
import { exportCsv } from '@/utils/exportCsv'
import { shanghaiTime } from '@/utils/flightDisplay'
import '@/styles/admin.css'

function recentWeek() {
  const now = Date.now()
  return [now - 6 * 86400000, now].map(t => shanghaiTime(t).slice(0, 10))
}

export default {
  name: 'AdminSystemLogsView',
  components: { AdminTable },
  data: () => ({
    levels: { INFO: '信息', WARNING: '警告', ERROR: '错误' },
    tags: { INFO: 'info', WARNING: 'warning', ERROR: 'danger' },
    dates: recentWeek(), level: '', limit: 100, source: '', search: '',
    logs: [], loading: false, notice: '', detail: null, requestId: 0
  }),
  computed: {
    sources() { return [...new Set(this.logs.map(log => log.source))].sort() },
    filteredLogs() {
      const query = this.search.toLowerCase()
      return this.logs.filter(log => (!this.source || this.source === log.source) &&
        (!query || [log.source, log.message, log.level].join(' ').toLowerCase().includes(query)))
    }
  },
  mounted() { this.load() },
  methods: {
    async load() {
      const id = ++this.requestId
      this.loading = true
      this.notice = ''
      this.logs = []
      try {
        const result = await api.admin.logs.getSystemLogs({
          start_date: this.dates?.[0], end_date: this.dates?.[1],
          level: this.level || undefined, limit: this.limit
        })
        if (id !== this.requestId) return
        this.logs = result.logs.map((log, i) => ({
          ...log, id: i, timestamp: log.timestamp.replace('T', ' ')
        }))
        this.notice = result.message || ''
        if (!this.sources.includes(this.source)) this.source = ''
      } catch (error) {
        if (id === this.requestId) this.notice = error.message || '日志加载失败，请刷新重试'
      } finally {
        if (id === this.requestId) this.loading = false
      }
    },
    reset() {
      this.level = this.source = this.search = ''
      this.limit = 100
      this.dates = recentWeek()
      this.load()
    },
    exportLogs() {
      exportCsv('系统日志_' + shanghaiTime(new Date()).slice(0, 10),
        ['记录时间', '级别', '组件', '日志内容'],
        this.filteredLogs.map(log => [log.timestamp, log.level, log.source, log.message]))
    }
  }
}
</script>

<style scoped>
.log-message { white-space: pre-wrap; overflow-wrap: anywhere; max-height: 55vh; overflow: auto; line-height: 1.7; }
</style>
