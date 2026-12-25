<template>
  <AdminOrdersView :user-id="$route.params.userId" />
</template>

<script>
import AdminOrdersView from './AdminOrdersView.vue'

export default {
  name: 'AdminUserOrdersView',
  components: { AdminOrdersView }
}
</script>
