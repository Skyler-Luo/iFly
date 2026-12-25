<template>
  <div class="user-info-tab">
    <el-skeleton :loading="loading" animated>
      <template #template>
        <div style="padding: 20px">
          <el-skeleton-item
            variant="image"
            style="width: 100px; height: 100px; border-radius: 50%"
          />
          <div style="margin-top: 20px">
            <el-skeleton-item variant="p" style="width: 50%" />
            <el-skeleton-item variant="p" style="width: 70%" />
            <el-skeleton-item variant="p" style="width: 80%" />
          </div>
        </div>
      </template>

      <template #default>
        <el-form
          ref="formRef"
          :model="form"
          :rules="rules"
          label-position="top"
          class="user-form"
          v-loading="submitting"
        >
          <div class="form-header">
            <div class="avatar-container">
              <el-avatar :size="100" :src="avatarPreview" class="user-avatar">
                {{
                  form.username
                    ? form.username.substring(0, 1).toUpperCase()
                    : 'U'
                }}
              </el-avatar>
              <div class="avatar-actions">
                <el-upload
                  class="avatar-uploader"
                  action="#"
                  :auto-upload="false"
                  :show-file-list="false"
                  :on-change="handleAvatarChange"
                  accept="image/jpeg,image/png,image/gif"
                >
                  <el-button size="small" type="primary">上传头像</el-button>
                </el-upload>
                <el-button
                  v-if="avatarPreview"
                  size="small"
                  type="danger"
                  @click="removeAvatar"
                >
                  删除头像
                </el-button>
              </div>
            </div>
            <div v-if="avatarUploading" class="avatar-uploading">
              <el-icon class="is-loading" :size="40">
                <Loading />
              </el-icon>
              <span style="margin-top: 8px; color: #909399">上传中...</span>
            </div>
          </div>

          <el-row :gutter="20">
            <el-col :span="12">
              <el-form-item label="用户名" prop="username">
                <el-input v-model="form.username" disabled />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="邮箱" prop="email">
                <el-input v-model="form.email" disabled />
              </el-form-item>
            </el-col>
          </el-row>

          <el-row :gutter="20">
            <el-col :span="12">
              <el-form-item label="真实姓名" prop="real_name">
                <el-input
                  v-model="form.real_name"
                  placeholder="请输入真实姓名"
                />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="手机号码" prop="phone">
                <el-input v-model="form.phone" placeholder="请输入手机号码" />
              </el-form-item>
            </el-col>
          </el-row>

          <el-row :gutter="20">
            <el-col :span="12">
              <el-form-item label="身份证号" prop="id_card">
                <el-input v-model="form.id_card" placeholder="请输入身份证号" />
              </el-form-item>
            </el-col>
            <el-col :span="12">
              <el-form-item label="性别" prop="gender">
                <el-select
                  v-model="form.gender"
                  placeholder="请选择性别"
                  style="width: 100%"
                >
                  <el-option label="男" value="male" />
                  <el-option label="女" value="female" />
                  <el-option label="其他" value="other" />
                </el-select>
              </el-form-item>
            </el-col>
          </el-row>

          <el-row :gutter="20">
            <el-col :span="24">
              <el-form-item label="地址" prop="address">
                <el-input v-model="form.address" placeholder="请输入地址" />
              </el-form-item>
            </el-col>
          </el-row>

          <el-form-item>
            <el-button type="primary" @click="submitForm" :loading="submitting"
              >保存信息</el-button
            >
            <el-button @click="resetForm">重置</el-button>
          </el-form-item>
        </el-form>
      </template>
    </el-skeleton>
  </div>
</template>

<script>
import { ref, reactive, watch, computed } from 'vue'
import { ElMessage } from 'element-plus'
import { Loading } from '@element-plus/icons-vue'
import api from '@/services/api'

export default {
  name: 'UserInfoTab',
  components: {
    Loading
  },
  props: {
    user: {
      type: Object,
      default: () => ({})
    }
  },
  emits: ['update-success'],
  setup(props, { emit }) {
    const formRef = ref(null)
    const loading = ref(false)
    const submitting = ref(false)
    const avatarUploading = ref(false)
    const avatarFile = ref(null)

    // 表单数据
    const form = reactive({
      username: '',
      email: '',
      real_name: '',
      phone: '',
      id_card: '',
      gender: '',
      address: '',
      avatar: ''
    })

    const previewUrl = ref('')
    watch(avatarFile, (file, oldFile, onCleanup) => {
      const url = file ? URL.createObjectURL(file) : ''
      previewUrl.value = url
      if (url) onCleanup(() => URL.revokeObjectURL(url))
    })
    const avatarPreview = computed(() => previewUrl.value || form.avatar || '')

    // 表单验证规则
    const rules = {
      phone: [
        {
          pattern: /^1[3456789]\d{9}$/,
          message: '请输入正确的手机号码',
          trigger: 'blur'
        }
      ],
      id_card: [
        {
          pattern: /(^\d{15}$)|(^\d{18}$)|(^\d{17}(\d|X|x)$)/,
          message: '请输入正确的身份证号',
          trigger: 'blur'
        }
      ]
    }

    // 监听用户数据变化，更新表单
    const updateFormWithUserData = () => {
      if (props.user) {
        Object.keys(form).forEach(key => {
          if (props.user[key] !== undefined) {
            form[key] = props.user[key] ?? ''
          }
        })

        // 处理头像URL
        if (props.user.avatar_url) {
          form.avatar = props.user.avatar_url
        }
      }
    }

    // 处理头像上传
    const handleAvatarChange = file => {
      const isImage = ['image/jpeg', 'image/png', 'image/gif'].includes(file.raw.type)
      if (!isImage) {
        ElMessage.error('请选择 JPG、PNG 或 GIF 图片')
        return
      }

      const isLt2M = file.size / 1024 / 1024 < 2
      if (!isLt2M) {
        ElMessage.error('头像图片不能超过2MB！')
        return
      }

      avatarFile.value = file.raw
    }

    // 删除头像
    const removeAvatar = () => {
      avatarFile.value = null
      form.avatar = ''
    }

    const submitForm = async () => {
      if (!formRef.value || submitting.value || !props.user.id) return
      submitting.value = true
      try {
        if (!await formRef.value.validate().catch(() => false)) return
        const data = {
          real_name: form.real_name,
          phone: form.phone,
          id_card: form.id_card.trim() || null,
          gender: form.gender,
          address: form.address
        }
        if (avatarFile.value) {
          avatarUploading.value = true
          const reader = new FileReader()
          data.avatar = await new Promise((resolve, reject) => {
            reader.onload = () => resolve(reader.result)
            reader.onerror = () => reject(reader.error)
            reader.readAsDataURL(avatarFile.value)
          })
        } else if (!form.avatar && (props.user.avatar || props.user.avatar_url)) {
          data.avatar = null
        }
        // 头像和资料一次提交，避免头像上传失败后仍显示保存成功。
        const response = await api.auth.updateProfile(data)
        emit('update-success', response)
        ElMessage.success('个人信息更新成功')
      } catch (error) {
        if (error.status == null) ElMessage.error('无法读取头像或保存资料，请重试')
      } finally {
        avatarUploading.value = false
        submitting.value = false
      }
    }

    const resetForm = () => {
      avatarFile.value = null
      updateFormWithUserData()
      formRef.value?.clearValidate()
    }
    watch(() => props.user, resetForm, { immediate: true })

    return {
      formRef,
      form,
      rules,
      loading,
      submitting,
      avatarUploading,
      avatarPreview,
      handleAvatarChange,
      removeAvatar,
      submitForm,
      resetForm
    }
  }
}
</script>

<style scoped>
.user-info-tab {
  padding: 10px;
}

.user-form {
  max-width: 800px;
  margin: 0 auto;
}

.form-header {
  display: flex;
  align-items: center;
  margin-bottom: 30px;
  position: relative;
}

.avatar-container {
  display: flex;
  flex-direction: column;
  align-items: center;
  margin-right: 20px;
}

.user-avatar {
  border: 2px solid var(--el-color-primary);
  box-shadow: 0 2px 12px 0 rgba(0, 0, 0, 0.1);
}

.avatar-actions {
  margin-top: 10px;
  display: flex;
  gap: 10px;
}

.avatar-uploading {
  position: absolute;
  top: 50%;
  left: 50%;
  transform: translate(-50%, -50%);
  background: rgba(255, 255, 255, 0.8);
  border-radius: 50%;
  padding: 20px;
  z-index: 2;
}
</style>
