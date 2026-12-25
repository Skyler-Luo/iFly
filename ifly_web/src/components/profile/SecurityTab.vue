<template>
  <div class="security-tab">
    <el-card class="security-card">
      <template #header>
        <div class="security-header">
          <h3>密码修改</h3>
        </div>
      </template>

      <el-form
        ref="passwordFormRef"
        :model="passwordForm"
        :rules="passwordRules"
        label-width="120px"
        v-loading="submitting"
      >
        <el-form-item label="当前密码" prop="old_password">
          <el-input
            v-model="passwordForm.old_password" autocomplete="current-password"
            type="password"
            placeholder="请输入当前密码"
            show-password
          />
        </el-form-item>

        <el-form-item label="新密码" prop="new_password">
          <el-input
            v-model="passwordForm.new_password" autocomplete="new-password"
            type="password"
            placeholder="请输入新密码"
            show-password
          />
        </el-form-item>

        <el-form-item label="确认新密码" prop="new_password2">
          <el-input
            v-model="passwordForm.new_password2" autocomplete="new-password"
            type="password"
            placeholder="请再次输入新密码"
            show-password
          />
        </el-form-item>

        <el-form-item>
          <el-button type="primary" :loading="submitting" @click="changePassword">修改密码</el-button>
          <el-button @click="resetPasswordForm">重置</el-button>
        </el-form-item>
      </el-form>
    </el-card>

    <el-card class="security-card">
      <template #header><h3>联系信息</h3></template>
      <div v-if="user" class="contacts">
        <span>联系电话</span>
        <strong>{{ maskedPhone }}</strong>
        <el-button link type="primary" @click="$emit('edit-phone')">编辑个人信息</el-button>
        <span>账户邮箱</span>
        <strong>{{ maskedEmail }}</strong>
      </div>
      <p v-else>可在个人信息页重新加载联系信息。</p>
      <p class="hint">联系方式用于个人资料展示。手机和邮箱尚未接入验证码服务。</p>
    </el-card>
    <el-card class="security-card" v-loading="busy">
      <template #header>
        <div class="session-header">
          <h3>网页登录记录</h3>
          <div>
            <el-button link type="primary" @click="loadSessions">刷新</el-button>
            <el-button plain type="danger" size="small" @click="revoke()">退出其他登录</el-button>
          </div>
        </div>
      </template>
      <el-alert v-if="sessionError" type="error" :closable="false" title="无法加载登录记录，请重新刷新。" />
      <template v-else>
        <el-alert v-if="legacy" type="info" :closable="false"
          title="当前使用旧版共享凭据，使用同一凭据的设备无法区分。请退出后重新登录。" />
        <div class="session" v-for="row in sessions" :key="row.id">
          <div>
            <strong>{{ row.device }}</strong>
            <el-tag v-if="row.current" size="small" type="success">当前登录</el-tag>
            <p>登录 {{ time(row.created_at) }} · 最近活动 {{ time(row.last_seen_at) }}</p>
            <p>到期 {{ time(row.expires_at) }}</p>
          </div>
          <el-button v-if="!row.current" link type="danger" @click="revoke(row)">退出</el-button>
        </div>
        <p class="hint">仅列出尚未到期的网页登录，时间为北京时间。设备名称由浏览器提供，同一设备可有多条记录。</p>
      </template>
    </el-card>
  </div>
</template>

<script>
import { reactive, ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useStore } from 'vuex'
import { ElMessage, ElMessageBox } from 'element-plus'
import { shanghaiTime } from '@/utils/flightDisplay'
import api from '@/services/api'

export default {
  name: 'SecurityTab',
  props: { user: { type: Object, default: null } },
  emits: ['edit-phone'],
  setup(props) {
    const router = useRouter()
    const store = useStore()
    const sessions = ref([])
    const legacy = ref(false)
    const sessionError = ref(false)
    const busy = ref(false)

    async function loadSessions() {
      busy.value = true
      try {
        const data = await api.auth.sessions()
        sessions.value = data.sessions
        legacy.value = data.legacy
        sessionError.value = false
      } catch {
        sessionError.value = true
      } finally {
        busy.value = false
      }
    }
    onMounted(loadSessions)

    async function revoke(row) {
      if (busy.value) return
      const question = row ? '退出 ' + row.device + ' 在 ' + shanghaiTime(row.created_at) + ' 的登录？'
        : '保留当前登录，退出其他网页登录？' + (legacy.value ? '旧版共享凭据仍可用。' : '旧版共享凭据也会失效。')
      const confirmed = await ElMessageBox.confirm(question, '退出登录', {
        type: 'warning', confirmButtonText: '确认退出', cancelButtonText: '取消'
      }).catch(() => false)
      if (!confirmed) return
      busy.value = true
      try {
        if (row) await api.auth.revokeSession(row.id)
        else await api.auth.revokeOthers()
        ElMessage.success('已退出所选登录')
      } catch {
        // 拦截器显示具体原因，刷新以呈现当前状态。
      } finally {
        await loadSessions()
      }
    }

    const submitting = ref(false)
    const passwordFormRef = ref(null)
    const passwordForm = reactive({ old_password: '', new_password: '', new_password2: '' })
    const maskedPhone = computed(() => {
      const phone = props.user?.phone
      return phone ? phone.slice(0, 3) + '****' + phone.slice(-4) : '未填写'
    })
    const maskedEmail = computed(() => {
      const email = props.user?.email
      return email ? email[0] + '***@' + email.split('@').pop() : '未填写'
    })
    const passwordRules = {
      old_password: [
        { required: true, message: '请输入当前密码', trigger: 'blur' }
      ],
      new_password: [
        { required: true, message: '请输入新密码', trigger: 'blur' },
        { min: 8, message: '密码长度不能小于8个字符', trigger: 'blur' }
      ],
      new_password2: [
        { required: true, message: '请再次输入新密码', trigger: 'blur' },
        {
          validator: (rule, value, callback) => {
            if (value !== passwordForm.new_password) {
              callback(new Error('两次输入的密码不一致'))
            } else {
              callback()
            }
          },
          trigger: 'blur'
        }
      ]
    }

    const resetPasswordForm = () => passwordFormRef.value?.resetFields()
    const changePassword = async () => {
      if (submitting.value || !passwordFormRef.value) return
      submitting.value = true
      try {
        if (!await passwordFormRef.value.validate().catch(() => false)) return
        await api.auth.changePassword({ ...passwordForm })
        resetPasswordForm()
        await store.dispatch('logout')
        window.dispatchEvent(new CustomEvent('user-logout'))
        ElMessage.success('密码修改成功，请重新登录')
        await router.replace({ name: 'login' })
      } catch {
        // 请求拦截器已显示具体的密码校验错误。
      } finally {
        submitting.value = false
      }
    }
    return {
      sessions, legacy, busy, sessionError, loadSessions, revoke, time: shanghaiTime,
      submitting, passwordFormRef, passwordForm, passwordRules, maskedPhone, maskedEmail,
      changePassword, resetPasswordForm
    }
  }
}
</script>

<style scoped>
.security-tab { display: grid; gap: 20px; }
.session-header, .session { display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap; }
.session { padding: 12px 0; border-bottom: 1px solid #e7edf4; color: #233f5c; font-size: 14px; }
.session .el-tag { margin-left: 10px; }
.session p { margin: 5px 0 0; color: #52647b; font-size: 13px; }
.security-card h3 { margin: 0; font-size: 17px; color: #193952; }
.security-card :deep(.el-form) { max-width: 580px; }
.contacts {
  display: grid;
  align-items: center;
  grid-template-columns: auto minmax(130px, 1fr) auto;
  gap: 18px;
  max-width: 580px;
  font-size: 14px;
}
.contacts strong { overflow-wrap: anywhere; font-weight: 500; }
.hint { margin: 20px 0 0; color: #586d80; font-size: 14px; line-height: 1.6; }
@media (max-width: 560px) {
  .contacts { grid-template-columns: auto 1fr; gap: 12px; }
  .contacts .el-button { grid-column: 2; justify-self: start; }
}
</style>
