<template>
  <router-link class="back" :to="{ name: 'adminFlights' }">← 返回航班管理</router-link>
  <header class="heading">
    <h1>{{ title }}</h1>
    <slot />
  </header>
  <div v-if="flight" class="summary">
    <strong>{{ flight.flight_number }} · {{ flight.departure_city }} → {{ flight.arrival_city }}</strong>
    <span>{{ flight.airline_name }} {{ flight.aircraft_type }}</span>
    <span>{{ time(flight.departure_time) }} 起飞</span>
    <span>{{ time(flight.arrival_time) }} 到达</span>
    <span>{{ statuses[flight.status] }}</span>
  </div>
</template>

<script>
import { shanghaiTime, flightStatuses } from '@/utils/flightDisplay'
import '@/styles/admin.css'

export default {
  name: 'AdminFlightHeader',
  props: { title: String, flight: Object },
  data: () => ({ statuses: flightStatuses }),
  methods: { time: shanghaiTime }
}
</script>
