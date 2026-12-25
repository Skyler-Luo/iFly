// 服务端按北京时间归属航班日期。当地凌晨的班次不可按 UTC 日期筛选。
const formatter = new Intl.DateTimeFormat('sv-SE', {
  timeZone: 'Asia/Shanghai',
  year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
})

export function shanghaiTime(value) {
  return value ? formatter.format(new Date(value)) : ''
}

export const flightStatuses = {
  scheduled: '已计划', full: '已满', departed: '已起飞', canceled: '已取消'
}

export const cabinNames = {
  economy: '经济舱', business: '商务舱', first: '头等舱'
}

const money = new Intl.NumberFormat('zh-CN', { style: 'currency', currency: 'CNY' })
export const yuan = amount => money.format(Number(amount))
