<template>
  <div class="message-center-container">
    <div class="message-header">
      <h3>消息中心</h3>
      <div class="message-actions">
        <el-button type="primary" size="small" @click="markAllAsRead" :loading="markingAllRead">全部已读</el-button>
        <el-button type="danger" size="small" @click="deleteSelected" :loading="deleting" :disabled="selectedMessages.length === 0">删除选中</el-button>
      </div>
    </div>

    <el-tabs v-model="activeMessageTab" class="message-tabs" @tab-change="handleTabChange">
      <el-tab-pane v-for="(label, name) in tabs" :key="name" :label="label" :name="name">
        <div v-if="activeMessageTab === name" v-loading="loading">
          <el-alert v-if="loadError" type="error" :closable="false">
            {{ loadError }} <el-button link type="primary" @click="fetchMessages">重试</el-button>
          </el-alert>
          <message-list v-else :messages="messages" @select-change="handleSelectChange"
            @mark-read="handleMarkRead" @delete-message="handleDeleteMessage" />
        </div>
      </el-tab-pane>
    </el-tabs>

    <!-- 分页 -->
    <el-pagination 
      v-if="totalMessages > pageSize" 
      background 
      layout="prev, pager, next" 
      :total="totalMessages"
      :page-size="pageSize" 
      :current-page="currentPage" 
      @current-change="handlePageChange" 
      class="message-pagination" 
    />
  </div>
</template>

<script>
import { ref, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import MessageList from './message/MessageList.vue'
import api from '@/services/api'

export default {
  name: 'MessageCenterTab',
  components: {
    MessageList
  },
  setup() {
    const activeMessageTab = ref('all')
    const messages = ref([])
    const selectedMessages = ref([])
    const loading = ref(false)
    const markingAllRead = ref(false)
    const deleting = ref(false)
    const currentPage = ref(1)
    const pageSize = ref(10)
    const totalMessages = ref(0)

    const tabs = { all: '全部消息', system: '系统通知', order: '订单更新', flight: '航班变动', payment: '支付通知', refund: '退款通知' }
    const loadError = ref('')
    const refreshCount = () => window.dispatchEvent(new Event('ifly-messages-changed'))
    let requestId = 0
    const fetchMessages = async () => {
      const id = ++requestId
      loading.value = true
      loadError.value = ''
      selectedMessages.value = []
      messages.value = []
      try {
        const response = await api.userMessages.getMessages({
          page: currentPage.value, page_size: pageSize.value,
          type: activeMessageTab.value === 'all' ? undefined : activeMessageTab.value
        })
        if (id !== requestId) return
        const items = response.results || response
        messages.value = items.map(msg => ({
          id: msg.id, type: msg.notif_type, title: msg.title, content: msg.message,
          isRead: msg.is_read, createTime: msg.created_at
        }))
        totalMessages.value = response.count ?? items.length
      } catch (error) {
        if (id !== requestId) return
        loadError.value = error.message || '获取消息列表失败'
        totalMessages.value = 0
      } finally {
        if (id === requestId) loading.value = false
      }
    }

    const afterDelete = async count => {
      const lastPage = Math.max(1, Math.ceil((totalMessages.value - count) / pageSize.value))
      currentPage.value = Math.min(currentPage.value, lastPage)
      refreshCount()
      await fetchMessages()
    }

    // 处理标签页切换
    const handleTabChange = () => {
      currentPage.value = 1
      selectedMessages.value = []
      fetchMessages()
    }

    // 处理页码变化
    const handlePageChange = (page) => {
      currentPage.value = page
      selectedMessages.value = []
      fetchMessages()
    }

    // 处理选中消息变化
    const handleSelectChange = (selected) => {
      selectedMessages.value = selected
    }

    // 处理标记消息已读/未读
    const handleMarkRead = async (messageId) => {
      const message = messages.value.find(msg => msg.id === messageId)
      if (!message) return
      
      const newReadStatus = !message.isRead
      try {
        await api.userMessages.markAsRead(messageId, newReadStatus)
        message.isRead = newReadStatus
        refreshCount()
        ElMessage.success(`已标记为${newReadStatus ? '已读' : '未读'}`)
      } catch (error) {
        console.error('操作失败:', error)
        ElMessage.error('操作失败，请稍后重试')
      }
    }

    // 处理删除消息
    const handleDeleteMessage = async (messageId) => {
      try {
        await api.userMessages.deleteMessage(messageId)
        await afterDelete(1)
        ElMessage.success('删除成功')
      } catch (error) {
        console.error('删除失败:', error)
        ElMessage.error('删除失败，请稍后重试')
      }
    }

    // 标记所有消息为已读
    const markAllAsRead = async () => {
      markingAllRead.value = true
      try {
        await api.userMessages.markAllAsRead()
        messages.value.forEach(msg => { msg.isRead = true })
        refreshCount()
        ElMessage.success('已将所有消息标记为已读')
      } catch (error) {
        console.error('操作失败:', error)
        ElMessage.error('操作失败，请稍后重试')
      } finally {
        markingAllRead.value = false
      }
    }

    // 删除选中消息
    const deleteSelected = async () => {
      if (selectedMessages.value.length === 0) {
        ElMessage.warning('请先选择要删除的消息')
        return
      }

      const ids = [...selectedMessages.value]
      const confirmed = await ElMessageBox.confirm('确定删除选中的 ' + ids.length + ' 条消息？', '删除消息', {
        confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning'
      }).catch(() => false)
      if (!confirmed) return
      deleting.value = true
      try {
        await api.userMessages.deleteMultiple(ids)
        await afterDelete(ids.length)
        ElMessage.success('删除成功')
      } catch (error) {
        console.error('删除失败:', error)
        ElMessage.error('删除失败，请稍后重试')
      } finally {
        deleting.value = false
      }
    }

    onMounted(() => {
      refreshCount()
      fetchMessages()
    })

    return {
      activeMessageTab, tabs, loadError, fetchMessages,
      messages,
      selectedMessages,
      loading,
      markingAllRead,
      deleting,
      currentPage,
      pageSize,
      totalMessages,
      handleTabChange,
      handlePageChange,
      handleSelectChange,
      handleMarkRead,
      handleDeleteMessage,
      markAllAsRead,
      deleteSelected
    }
  }
}
</script>

<style scoped>
.message-center-container {
  padding: 10px 0;
}

.message-header {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 20px;
}

.message-header h3 {
  margin: 0;
}

.message-actions {
  display: flex;
  gap: 10px;
}

.message-tabs {
  margin-bottom: 20px;
}

.message-pagination {
  margin-top: 20px;
  text-align: center;
  display: flex;
  justify-content: center;
}
</style>
