<template>
  <div class="tools report-filters">
    <el-select v-model="preset" aria-label="时间范围" @change="switchPreset">
      <el-option label="最近七天" value="week" />
      <el-option label="本月" value="month" />
      <el-option label="本季度" value="quarter" />
      <el-option label="今年" value="year" />
      <el-option label="自定义" value="custom" />
    </el-select>
    <el-date-picker v-model="dates" type="daterange" range-separator="至" :clearable="false"
      start-placeholder="开始日期" end-placeholder="结束日期" value-format="YYYY-MM-DD"
      @change="changeRange(true)" />
    <el-select v-model="route" clearable filterable placeholder="所有航线" aria-label="航线" @change="submit">
      <el-option v-for="row in routes" :key="key(row)" :label="row.departure_city + ' → ' + row.arrival_city"
        :value="key(row)" />
    </el-select>
    <el-select v-if="showCabin" v-model="cabin" clearable placeholder="全部舱位" aria-label="舱位" @change="submit">
      <el-option v-for="(name, code) in cabinNames" :key="code" :label="name" :value="code" />
    </el-select>
    <el-radio-group v-model="unit" aria-label="趋势粒度" @change="submit">
      <el-radio-button value="day">日</el-radio-button>
      <el-radio-button value="week">周</el-radio-button>
      <el-radio-button value="month">月</el-radio-button>
    </el-radio-group>
    <el-button :loading="loading" @click="submit">刷新</el-button>
  </div>
</template>

<script>
import { ref, onMounted } from 'vue'
import { format, parseISO, startOfMonth, startOfQuarter, startOfYear, subDays } from 'date-fns'
import { shanghaiTime, cabinNames } from '@/utils/flightDisplay'

export default {
  name: 'ReportFilters',
  props: { showCabin: Boolean, loading: Boolean, routes: { type: Array, default: () => [] } },
  emits: ['request'],
  setup(props, { emit }) {
    const preset = ref('week')
    const dates = ref([])
    const route = ref('')
    const cabin = ref('')
    const unit = ref('day')
    const key = row => JSON.stringify([row.departure_city, row.arrival_city])

    function switchPreset() {
      if (preset.value === 'custom') return
      const today = parseISO(shanghaiTime(new Date()).slice(0, 10))
      const start = { week: subDays(today, 6), month: startOfMonth(today),
        quarter: startOfQuarter(today), year: startOfYear(today) }[preset.value]
      dates.value = [start, today].map(date => format(date, 'yyyy-MM-dd'))
      changeRange()
    }

    function changeRange(custom = false) {
      if (custom) preset.value = 'custom'
      route.value = ''
      submit()
    }

    function submit() {
      const [departure, arrival] = route.value ? JSON.parse(route.value) : []
      emit('request', {
        start_date: dates.value[0], end_date: dates.value[1], time_unit: unit.value,
        departure_city: departure, arrival_city: arrival, cabin_class: cabin.value || undefined
      })
    }

    onMounted(switchPreset)
    return { preset, dates, route, cabin, unit, cabinNames, key, switchPreset, changeRange, submit }
  }
}
</script>

<style scoped>
.admin-work .report-filters > .el-select:nth-of-type(3) { width: 195px; }
</style>
