<template>
  <section class="admin-work">
    <header class="heading">
      <h1>用户管理</h1>
      <el-button type="primary" @click="edit()">添加用户</el-button>
    </header>
    <div class="tools">
      <el-input v-model.trim="query" clearable placeholder="搜索用户名、邮箱或手机号" prefix-icon="Search" />
      <el-radio-group v-model="role" aria-label="角色">
        <el-radio-button value="">全部角色</el-radio-button>
        <el-radio-button value="user">普通用户</el-radio-button>
        <el-radio-button value="admin">管理员</el-radio-button>
      </el-radio-group>
      <el-select v-model="active" aria-label="账号状态">
        <el-option label="全部状态" value="" />
        <el-option label="正常" value="active" />
        <el-option label="已停用" value="inactive" />
      </el-select>
    </div>
    <el-alert v-if="error" type="error" :closable="false">
      {{ error }} <el-button link type="primary" @click="load">重新加载</el-button>
    </el-alert>
    <AdminTable v-else v-loading="loading" :rows="rows">
      <el-table-column label="ID" prop="id" sortable="custom" width="76" />
      <el-table-column label="用户名" prop="username" sortable="custom" min-width="124" />
      <el-table-column label="邮箱" prop="email" sortable="custom" min-width="196" show-overflow-tooltip />
      <el-table-column label="手机号" prop="phone" sortable="custom" min-width="128" />
      <el-table-column label="角色" prop="is_admin" sortable="custom" min-width="106">
        <template #default="{ row }">{{ row.is_admin ? '管理员' : '普通用户' }}</template>
      </el-table-column>
      <el-table-column label="状态" width="90">
        <template #default="{ row }">
          <el-tag :type="row.is_active ? 'success' : 'info'">{{ row.is_active ? '正常' : '已停用' }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column label="注册时间" prop="date_joined" sortable="custom" min-width="126">
        <template #default="{ row }">{{ time(row.date_joined).slice(0, 10) }}</template>
      </el-table-column>
      <el-table-column label="操作" fixed="right" width="180">
        <template #default="{ row }">
          <el-button link type="primary" :disabled="!row.can_edit" @click="edit(row)">编辑</el-button>
          <el-button link type="primary" @click="$router.push({ name: 'adminUserOrders', params: { userId: row.id } })">订单</el-button>
          <el-button link type="primary" @click="notify(row)">发通知</el-button>
        </template>
      </el-table-column>
    </AdminTable>
    <el-dialog v-model="editing" width="550px" :title="selected ? '编辑用户' : '添加用户'"
      :close-on-click-modal="false" :close-on-press-escape="!saving" :show-close="!saving" @closed="form.password = ''">
      <el-form label-position="top" class="editor" :disabled="saving" @submit.prevent="save">
        <el-form-item label="用户名"><el-input v-model.trim="form.username" maxlength="150" /></el-form-item>
        <el-form-item :label="selected ? '新密码（留空保持原密码）' : '初始密码'">
          <el-input v-model="form.password" type="password" autocomplete="new-password" show-password />
        </el-form-item>
        <el-form-item label="邮箱"><el-input v-model.trim="form.email" type="email" /></el-form-item>
        <el-form-item label="手机号"><el-input v-model.trim="form.phone" type="tel" maxlength="20" /></el-form-item>
        <el-form-item label="真实姓名"><el-input v-model.trim="form.real_name" /></el-form-item>
        <el-form-item label="角色">
          <el-select v-model="form.role" :disabled="!canAssign">
            <el-option label="普通用户" value="user" /><el-option label="管理员" value="admin" />
          </el-select>
        </el-form-item>
        <el-form-item label="地址" class="wide"><el-input v-model.trim="form.address" /></el-form-item>
        <el-form-item v-if="selected" label="账号状态" class="wide">
          <el-switch v-model="form.is_active" active-text="正常" inactive-text="停用" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="saving" @click="editing = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save">保存用户</el-button>
      </template>
    </el-dialog>
    <el-dialog v-model="notifying" width="490px" :title="'发送站内通知给 ' + (selected?.username || '')"
      :close-on-click-modal="false" :close-on-press-escape="!saving" :show-close="!saving">
      <el-form label-position="top" :disabled="saving">
        <el-form-item label="通知类型">
          <el-select v-model="notice.type">
            <el-option v-for="(label, key) in types" :key="key" :label="label" :value="key" />
          </el-select>
        </el-form-item>
        <el-form-item label="标题"><el-input v-model.trim="notice.title" maxlength="100" show-word-limit /></el-form-item>
        <el-form-item label="内容"><el-input v-model="notice.message" type="textarea" :rows="5" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button :disabled="saving" @click="notifying = false">取消</el-button>
        <el-button type="primary" :loading="saving" :disabled="!notice.title || !notice.message.trim()" @click="send">发送通知</el-button>
      </template>
    </el-dialog>
  </section>
</template>

<script>
import AdminTable from '@/components/AdminTable.vue'
import { shanghaiTime } from '@/utils/flightDisplay'
import api from '@/services/api'
import '@/styles/admin.css'

export default {
  name: 'AdminUsersView',
  components: { AdminTable },
  data: () => ({
    loading: false, saving: false, error: '', users: [], query: '', role: '', active: '',
    editing: false, selected: null, form: {}, notifying: false, notice: { title: '', message: '' },
    types: { system: '系统通知', order: '订单更新', flight: '航班变动', payment: '支付通知', refund: '退款通知', info: '信息', warning: '警告' }
  }),
  computed: {
    rows() {
      const search = this.query.toLowerCase()
      return this.users.filter(user =>
        (!this.role || (user.is_admin ? 'admin' : 'user') === this.role) &&
        (!this.active || user.is_active === (this.active === 'active')) &&
        [user.username, user.email, user.phone].some(value => value?.toLowerCase().includes(search)))
    },
    canAssign() { return Boolean(this.users[0]?.can_assign_role) }
  },
  mounted() { this.load() },
  methods: {
    time: shanghaiTime,
    async load() {
      this.loading = true
      this.error = ''
      try {
        this.users = await api.admin.users.getList()
      } catch (error) {
        this.error = error.message || '无法加载用户'
      } finally { this.loading = false }
    },
    edit(user) {
      this.selected = user || null
      this.form = {
        username: user?.username || '', password: '', email: user?.email || '',
        phone: user?.phone || '', real_name: user?.real_name || '', address: user?.address || '',
        role: user?.role || 'user', is_active: user?.is_active ?? true
      }
      this.editing = true
    },
    async save() {
      if (this.saving) return
      const data = { ...this.form }
      if (!data.username || (!this.selected && !data.password)) return this.$message.warning('请填写用户名和初始密码')
      if (!data.password) delete data.password
      if (this.selected && this.selected.is_active && !data.is_active) {
        const ok = await this.$confirm('停用后该用户将退出登录，历史订单会保留。', '确认停用账号',
          { confirmButtonText: '停用', cancelButtonText: '返回', type: 'warning' }).catch(() => false)
        if (!ok) return
      }
      this.saving = true
      try {
        if (this.selected) await api.admin.users.update(this.selected.id, data)
        else await api.admin.users.create(data)
        this.editing = false
        this.$message.success('用户已保存')
        await this.load()
      } catch { /* 校验失败时保留输入。 */ }
      finally { this.saving = false }
    },
    notify(user) {
      this.selected = user
      this.notice = { title: '', message: '', type: 'system' }
      this.notifying = true
    },
    async send() {
      if (this.saving || !this.notice.title || !this.notice.message.trim()) return
      this.saving = true
      try {
        await api.admin.users.sendNotification(this.selected.id, this.notice)
        this.notifying = false
        this.$message.success('站内通知已发送')
      } catch { /* 接口失败时保留草稿。 */ }
      finally { this.saving = false }
    }
  }
}
</script>
