<template>
  <div class="admin-table">
    <el-table :data="pageRows" row-key="id" empty-text="暂无符合条件的记录" @sort-change="sort">
      <slot />
    </el-table>
    <div class="pager">
      <span>共 {{ total ?? rows.length }} 条</span>
      <el-pagination :current-page="remote ? currentPage : page" :total="total ?? rows.length"
        :page-size="size" @update:current-page="goTo"
        :pager-count="5" background layout="prev, pager, next" />
    </div>
  </div>
</template>

<script>
export default {
  name: 'AdminTable',
  props: {
    rows: { type: Array, required: true },
    total: { type: Number, default: null },
    currentPage: { type: Number, default: 1 }
  },
  emits: ['page', 'sort'],
  data: () => ({ page: 1, size: 10, field: '', direction: 0 }),
  computed: {
    remote() { return this.total !== null },
    pageRows() {
      if (this.remote) return this.rows
      const rows = this.rows.slice()
      if (this.direction) {
        rows.sort((a, b) => {
          const left = a[this.field] ?? ''
          const right = b[this.field] ?? ''
          const cmp = typeof left === 'number' && typeof right === 'number'
            ? left - right
            : String(left).localeCompare(String(right), 'zh-CN', { numeric: true })
          return this.direction * cmp
        })
      }
      return rows.slice((this.page - 1) * this.size, this.page * this.size)
    }
  },
  watch: {
    rows() { this.page = 1 }
  },
  methods: {
    goTo(page) {
      if (this.remote) this.$emit('page', page)
      else this.page = page
    },
    sort({ prop, order }) {
      if (this.remote) {
        this.$emit('sort', order ? (order === 'descending' ? '-' : '') + prop : '')
        return
      }
      this.field = prop
      this.direction = order === 'ascending' ? 1 : order === 'descending' ? -1 : 0
      this.page = 1
    }
  }
}
</script>

<style scoped>
.admin-table {
  min-width: 0;
  border: 1px solid #dce6ef;
  border-radius: 8px;
  overflow: hidden;
  background: white;
  --el-table-header-bg-color: #f4f8fc;
}
.admin-table :deep(.el-table) {
  --el-table-header-bg-color: #f4f8fc;
  --el-table-header-text-color: #415d75;
  --el-table-text-color: #192f46;
  --el-table-row-hover-bg-color: #f5faff;
  font-variant-numeric: tabular-nums;
}
.admin-table :deep(.el-table__cell) { padding-block: 12px; }
.pager {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
  padding: 16px;
  color: #52697e;
  font-size: 14px;
}
</style>
