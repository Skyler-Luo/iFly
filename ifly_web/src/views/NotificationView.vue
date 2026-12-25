<template>
  <section class="notification-container">
    <MessageCenterTab />
  </section>
</template>

<script>
import MessageCenterTab from '@/components/profile/MessageCenterTab.vue'

export default {
  name: 'NotificationView',
  components: { MessageCenterTab }
}
</script>

<style scoped>
.notification-container {
  width: 100%;
  max-width: 1080px;
  margin: 0 auto;
  padding: 20px clamp(14px, 4vw, 44px);
  box-sizing: border-box;
  min-width: 0;
}
</style>
