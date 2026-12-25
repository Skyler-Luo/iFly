import { ref, shallowRef } from 'vue'

export function useReport(fetch) {
  const data = shallowRef(null)
  const routes = shallowRef([])
  const loading = ref(false)
  const error = ref('')
  const range = ref('')
  let requestId = 0

  async function load(params) {
    const request = ++requestId
    error.value = ''
    loading.value = true
    data.value = null
    range.value = params.start_date + ' 至 ' + params.end_date
    try {
      const result = await fetch(params)
      if (request !== requestId) return
      routes.value = result.routes
      data.value = result
    } catch (e) {
      if (request === requestId) error.value = e.message || '加载失败，请点击刷新重试'
    } finally {
      if (request === requestId) loading.value = false
    }
  }
  return { data, routes, loading, error, range, load }
}

export function reportTrend(rows, series, unit) {
  return {
    tooltip: { trigger: 'axis', confine: true },
    legend: { top: 4 },
    grid: { top: 54, left: 14, right: 24, bottom: 12, containLabel: true },
    xAxis: { type: 'category', data: rows.map(row => row.date), axisLabel: { hideOverlap: true } },
    yAxis: { type: 'value', name: unit, minInterval: unit === '人次' ? 1 : undefined },
    series: series.map(([field, name, color], index) => ({
      type: index ? 'line' : 'bar', name, itemStyle: { color }, barMaxWidth: 46,
      data: rows.map(row => row[field]), showSymbol: rows.length < 40
    }))
  }
}
