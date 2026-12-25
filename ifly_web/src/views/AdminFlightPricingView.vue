<template>
  <section class="admin-work pricing" v-loading="loading">
    <AdminFlightHeader title="航班票价管理" :flight="flight" />
    <el-alert v-if="error" type="error" :closable="false">
      {{ error }} <el-button type="primary" link @click="load">重新加载</el-button>
    </el-alert>
    <div v-else-if="flight" class="price-sheet">
      <el-form label-position="top" :disabled="saving" @submit.prevent="save">
        <div class="editor">
          <el-form-item label="经济舱基准票价（元）">
            <el-input-number v-model="price" :precision="2" :min="0.01" :step="10" controls-position="right" />
          </el-form-item>
          <el-form-item label="折扣率（0.90 为九折，1 为原价）">
            <el-input-number v-model="discount" :precision="2" :min="0.01" :max="1" :step="0.01" controls-position="right" />
          </el-form-item>
        </div>
        <p class="hint">每位乘客另收机建费 {{ yuan(flight.airport_fee) }}、燃油附加费 {{ yuan(flight.fuel_fee) }}。已生成订单的金额保持不变。</p>
        <div class="fare-scroll">
          <table>
            <caption>各舱位单人票价（人民币）</caption>
            <thead>
              <tr><th>舱位</th><th>倍率</th><th>当前票价</th><th>调整后票价</th><th>含税费合计</th></tr>
            </thead>
            <tbody>
              <tr v-for="row in fares" :key="row.cabin">
                <th scope="row">{{ row.cabin }}</th><td>× {{ row.multiplier }}</td>
                <td>{{ yuan(row.original) }}</td>
                <td>{{ valid ? yuan(row.price) : '—' }}</td>
                <td><strong>{{ valid ? yuan(row.total) : '—' }}</strong></td>
              </tr>
            </tbody>
          </table>
        </div>
        <footer>
          <span role="status">{{ !valid ? '请填写票价和折扣率' : dirty ? '调整尚未保存' : '当前生效票价' }}</span>
          <el-button :disabled="!dirty" @click="reset">恢复当前价格</el-button>
          <el-button type="primary" native-type="submit" :disabled="!dirty || !valid" :loading="saving">保存调价</el-button>
        </footer>
      </el-form>
    </div>
  </section>
</template>

<script>
import AdminFlightHeader from '@/components/AdminFlightHeader.vue'
import { yuan, cabinNames } from '@/utils/flightDisplay'
import api from '@/services/api'

export default {
  name: 'AdminFlightPricingView',
  components: { AdminFlightHeader },
  data: () => ({ flight: null, price: null, discount: null, error: '', loading: false, saving: false }),
  computed: {
    valid() {
      return this.price > 0 && this.discount > 0 && this.discount <= 1
    },
    dirty() {
      return this.flight && (this.price !== Number(this.flight.price) || this.discount !== Number(this.flight.discount))
    },
    fares() {
      const cents = Math.round(this.price * 100)
      const percent = Math.round(this.discount * 100)
      const fees = Math.round((Number(this.flight.airport_fee) + Number(this.flight.fuel_fee)) * 100)
      return Object.entries(this.flight.cabin_multipliers).map(([key, multiplier]) => {
        // 先以分为单位计算，最后四舍五入一次，与出票规则一致。
        const fare = Math.round(cents * percent * multiplier / 100)
        return {
          cabin: cabinNames[key], multiplier, original: this.flight.cabin_fares[key],
          price: fare / 100, total: (fare + fees) / 100
        }
      })
    }
  },
  watch: {
    '$route.params.flightId': { immediate: true, handler(id) { if (id) this.load() } }
  },
  methods: {
    yuan,
    reset() {
      this.price = Number(this.flight.price)
      this.discount = Number(this.flight.discount)
    },
    async load() {
      const id = this.$route.params.flightId
      this.loading = true
      this.flight = null
      this.error = ''
      try {
        const flight = await api.admin.flights.getPricing(id)
        if (id !== this.$route.params.flightId) return
        this.flight = flight
        this.reset()
      } catch (error) {
        if (id === this.$route.params.flightId) this.error = error.message || '无法加载当前票价'
      } finally {
        if (id === this.$route.params.flightId) this.loading = false
      }
    },
    async save() {
      if (!this.valid || !this.dirty || this.saving) return
      this.saving = true
      try {
        const data = { price: this.price.toFixed(2), discount: this.discount.toFixed(2) }
        const flight = await api.admin.flights.updatePricing(this.flight.id, data)
        if (this.flight?.id !== flight.id) return
        this.flight = flight
        this.reset()
        this.$message.success('新票价已生效')
      } catch { /* 校验失败后保留输入。 */ }
      finally { this.saving = false }
    }
  }
}
</script>

<style scoped>
.pricing { max-width: 1080px; }
.price-sheet { background: #fff; border: 1px solid #dce6ef; border-radius: 8px; padding: clamp(16px, 3vw, 30px); }
.hint { font-size: 14px; line-height: 1.7; color: #52697e; margin: 2px 0 20px; }
.fare-scroll { overflow-x: auto; }
table { width: 100%; border-collapse: collapse; font-variant-numeric: tabular-nums; text-align: right; }
caption { font-size: 17px; color: #153f63; text-align: left; padding-bottom: 14px; font-weight: 600; }
th, td { white-space: nowrap; padding: 16px 12px; border-bottom: 1px solid #e0e9f0; }
thead { color: #415d75; font-size: 14px; background: #f4f8fc; }
th:first-child { text-align: left; }
strong { color: #00468c; }
footer { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; padding-top: 24px; }
footer span { color: #52697e; font-size: 14px; margin-right: auto; }
footer .el-button { margin-left: 0; }
</style>
