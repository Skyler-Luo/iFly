<template>
    <div class="user-profile-container">
        <el-card class="profile-card">
            <template #header>
                <div class="profile-header">
                    <h2>个人中心</h2>
                </div>
            </template>

            <el-tabs v-model="activeTab" class="profile-tabs">
                <el-tab-pane label="个人信息" name="info">
                    <el-skeleton v-if="loading" animated :rows="5" />
                    <user-info-tab v-else-if="user" :user="user" @update-success="profileSaved" />
                    <el-empty v-else description="个人资料加载失败">
                        <el-button @click="loadUserProfile">重新加载</el-button>
                    </el-empty>
                </el-tab-pane>
                <el-tab-pane label="常用乘客" name="passengers" lazy>
                    <passenger-list-tab />
                </el-tab-pane>
                <el-tab-pane label="我的订单" name="orders" lazy>
                    <order-history-tab />
                </el-tab-pane>
                <el-tab-pane label="我的机票" name="tickets" lazy>
                    <ticket-list-tab />
                </el-tab-pane>
                <el-tab-pane label="消息中心" name="messages" lazy>
                    <message-center-tab />
                </el-tab-pane>
                <el-tab-pane label="账户安全" name="security" lazy>
                    <security-tab :user="user" @edit-phone="activeTab = 'info'" />
                </el-tab-pane>
            </el-tabs>
        </el-card>
    </div>
</template>

<script>
import { ref, onMounted, computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import api from '@/services/api'
import UserInfoTab from '@/components/profile/UserInfoTab.vue'
import PassengerListTab from '@/components/profile/PassengerListTab.vue'
import OrderHistoryTab from '@/components/profile/OrderHistoryTab.vue'
import TicketListTab from '@/components/profile/TicketListTab.vue'
import SecurityTab from '@/components/profile/SecurityTab.vue'
import MessageCenterTab from '@/components/profile/MessageCenterTab.vue'

export default {
    name: 'UserProfileView',
    components: {
        UserInfoTab,
        PassengerListTab,
        OrderHistoryTab,
        TicketListTab,
        SecurityTab,
        MessageCenterTab
    },
    setup() {
        const router = useRouter()
        const route = useRoute()
        const tabs = ['info', 'passengers', 'orders', 'tickets', 'messages', 'security']
        const activeTab = computed({
            get: () => tabs.includes(route.query.tab) ? route.query.tab : 'info',
            set: tab => router.replace({ query: { ...route.query, tab } })
        })
        const user = ref(null)
        const loading = ref(true)

        const loadUserProfile = async () => {
            loading.value = true
            try {
                user.value = await api.auth.getProfile()
            } catch {
                user.value = null
            } finally {
                loading.value = false
            }
        }

        const profileSaved = data => {
            user.value = data
            window.dispatchEvent(new CustomEvent('ifly-avatar-changed', {
                detail: { id: data.id, avatar: data.avatar_url || data.avatar || '' }
            }))
        }

        onMounted(loadUserProfile)
        return { activeTab, user, loading, loadUserProfile, profileSaved }
    }
}
</script>

<style scoped>
.user-profile-container {
    width: 100%;
    padding: 20px 40px;
    box-sizing: border-box;
}

.profile-card {
    border-radius: 8px;
    box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
}

.profile-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
}

.profile-tabs {
    margin-top: 20px;
}

.profile-tabs :deep(.el-tabs__content) {
    padding: 20px 0;
}
</style>