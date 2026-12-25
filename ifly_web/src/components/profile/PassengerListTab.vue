<template>
    <div class="passenger-list-tab">
        <div class="passenger-header">
            <h3>我的常用乘客</h3>
            <el-button type="primary" @click="showAddDialog">添加乘客</el-button>
        </div>

        <el-table :data="passengers" style="width: 100%" v-loading="loading" empty-text="暂无常用乘客，请点击添加乘客按钮添加">
            <el-table-column prop="name" label="姓名" min-width="100" />
            <el-table-column label="身份证号码" min-width="175">
                <template #default="{ row }">{{ mask(row.id_card) }}</template>
            </el-table-column>
            <el-table-column label="护照号码" min-width="122">
                <template #default="{ row }">{{ mask(row.passport_number) || '—' }}</template>
            </el-table-column>
            <el-table-column label="性别" min-width="80">
                <template #default="{ row }">{{ genders[row.gender] }}</template>
            </el-table-column>
            <el-table-column label="出生日期" prop="birth_date" min-width="116" />
            <el-table-column label="操作" width="150" fixed="right">
                <template #default="scope">
                    <el-button type="primary" size="small" @click="handleEdit(scope.row)" text>
                        编辑
                    </el-button>
                    <el-button type="danger" size="small" @click="handleDelete(scope.row)" text>
                        删除
                    </el-button>
                </template>
            </el-table-column>
        </el-table>
        <el-pagination v-if="total > 10" :current-page="page" :total="total" :page-size="10"
            layout="prev, pager, next" @current-change="load" />

        <!-- 添加/编辑乘客对话框 -->
        <el-dialog v-model="dialogVisible" :title="isEdit ? '编辑乘客' : '添加乘客'" width="min(500px, 94vw)">
            <el-form ref="passengerFormRef" :model="passengerForm" :rules="rules" label-width="100px"
                label-position="right">
                <el-form-item label="姓名" prop="name">
                    <el-input v-model="passengerForm.name" placeholder="请输入乘客姓名" />
                </el-form-item>

                <el-form-item label="身份证号码" prop="id_card">
                    <el-input v-model.trim="passengerForm.id_card" maxlength="18" placeholder="18 位身份证号码" />
                </el-form-item>
                <el-form-item label="护照号码" prop="passport_number">
                    <el-input v-model.trim="passengerForm.passport_number" maxlength="20" placeholder="选填" />
                </el-form-item>
                <el-form-item label="性别" prop="gender">
                    <el-radio-group v-model="passengerForm.gender">
                        <el-radio v-for="(label, key) in genders" :key="key" :value="key">{{ label }}</el-radio>
                    </el-radio-group>
                </el-form-item>
                <el-form-item label="出生日期" prop="birth_date">
                    <el-date-picker v-model="passengerForm.birth_date" type="date" :disabled-date="future"
                        value-format="YYYY-MM-DD" placeholder="选择出生日期" style="width: 100%" />
                </el-form-item>
            </el-form>

            <template #footer>
                <span class="dialog-footer">
                    <el-button @click="dialogVisible = false">取消</el-button>
                    <el-button type="primary" @click="submitPassenger" :loading="submitting">
                        {{ isEdit ? '保存' : '添加' }}
                    </el-button>
                </span>
            </template>
        </el-dialog>

        <!-- 删除确认对话框 -->
        <el-dialog v-model="deleteDialogVisible" title="确认删除" width="min(400px, 94vw)">
            <div>确定要删除乘客 "{{ currentPassenger?.name || '' }}" 吗？</div>
            <template #footer>
                <span class="dialog-footer">
                    <el-button @click="deleteDialogVisible = false">取消</el-button>
                    <el-button type="danger" @click="confirmDelete" :loading="deleting">
                        删除
                    </el-button>
                </span>
            </template>
        </el-dialog>
    </div>
</template>

<script>
import api from '@/services/api'
import { maskIdNumber } from '@/utils/idMasking'

const blank = () => ({ name: '', id_card: '', passport_number: '', gender: '', birth_date: '' })
export default {
    name: 'PassengerListTab',
    data: () => ({
        page: 1, total: 0, passengers: [], currentPassenger: null, passengerForm: blank(),
        loading: false, submitting: false, deleting: false, dialogVisible: false, deleteDialogVisible: false,
        genders: { male: '男', female: '女', other: '其他' },
        rules: {
            name: [{ required: true, whitespace: true, message: '请输入姓名' }],
            id_card: [{ required: true, pattern: /^[1-9][0-9]{16}[0-9Xx]$/, message: '请输入 18 位身份证号码' }],
            gender: [{ required: true, message: '请选择性别' }],
            birth_date: [{ required: true, message: '请选择出生日期' }]
        }
    }),
    computed: { isEdit() { return Boolean(this.currentPassenger) } },
    mounted() { this.load() },
    methods: {
        mask: maskIdNumber,
        future: date => date.getTime() > Date.now(),
        async load(page = this.page) {
            this.loading = true
            try {
                const data = await api.passengers.getAll({ page, page_size: 10 })
                this.passengers = data.results || data
                this.total = data.count ?? this.passengers.length
                this.page = page
            } catch { this.passengers = [] }
            finally { this.loading = false }
        },
        showAddDialog() { this.handleEdit(null) },
        handleEdit(row) {
            this.currentPassenger = row
            this.passengerForm = row ? { ...row } : blank()
            this.dialogVisible = true
            this.$nextTick(() => this.$refs.passengerFormRef?.clearValidate())
        },
        async submitPassenger() {
            if (this.submitting || !await this.$refs.passengerFormRef.validate().catch(() => false)) return
            this.submitting = true
            try {
                const data = { ...this.passengerForm, id_card: this.passengerForm.id_card.toUpperCase() }
                if (this.currentPassenger) await api.passengers.update(this.currentPassenger.id, data)
                else await api.passengers.create(data)
                this.dialogVisible = false
                this.$message.success('常用乘客已保存')
                await this.load()
            } catch { /* 保留未保存的表单内容。 */ }
            finally { this.submitting = false }
        },
        handleDelete(row) {
            this.currentPassenger = row
            this.deleteDialogVisible = true
        },
        async confirmDelete() {
            if (this.deleting || !this.currentPassenger) return
            this.deleting = true
            try {
                await api.passengers.delete(this.currentPassenger.id)
                this.deleteDialogVisible = false
                this.$message.success('已删除常用乘客')
                await this.load(this.passengers.length === 1 ? Math.max(1, this.page - 1) : this.page)
            } catch { /* 删除失败时保留原记录。 */ }
            finally { this.deleting = false }
        }
    }
}
</script>

<style scoped>
.passenger-list-tab {
    padding: 10px;
}

.passenger-header {
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 20px;
}

.passenger-header h3 {
    margin: 0;
}
</style>