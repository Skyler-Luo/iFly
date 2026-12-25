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
      <p class="hint">联系方式用于个人资料展示。手机和邮箱验证码绑定、登录设备管理及自助注销暂未开放。</p>
    </el-card>
  </div>
</template>

<script>
import { reactive, ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useStore } from 'vuex'
import { ElMessage } from 'element-plus'
import api from '@/services/api'

export default {
  name: 'SecurityTab',
  props: { user: { type: Object, default: null } },
  emits: ['edit-phone'],
  setup(props) {
    const router = useRouter()
    const store = useStore()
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
      submitting, passwordFormRef, passwordForm, passwordRules, maskedPhone, maskedEmail,
      changePassword, resetPasswordForm
    }
  }
}
</script>

<style scoped>
.security-tab { display: grid; gap: 20px; }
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
