import { reactive } from 'vue'
import api from './api'

export const site = reactive({
  demo_data: false, site_name: 'iFly', logo_url: '', favicon_url: '', contact_email: '', contact_phone: '',
  contact_address: '', icp_number: '', copyright_text: '', max_passengers_per_order: 9
})

let version = 0

export async function refreshSite() {
  const current = ++version
  const data = await api.core.getSite()
  if (current !== version) return
  Object.assign(site, data)
  document.title = site.site_name + ' · 机票预订'
  const icon = document.querySelector('link[rel="icon"]')
  if (icon) icon.href = site.favicon_url || process.env.BASE_URL + 'favicon.ico'
}
