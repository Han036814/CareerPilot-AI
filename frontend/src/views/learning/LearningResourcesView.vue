<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { createResourceApi, deleteResourceApi, listResourcesApi, type LearningResource } from '@/api/learning'

const router = useRouter()
const items = ref<LearningResource[]>([])
const dialog = ref(false)
const form = ref({ name: '', url: '', category: 'backend', description: '' })

async function load() {
  const { data } = await listResourcesApi()
  items.value = data.data
}

async function create() {
  if (!form.value.name.trim()) return
  await createResourceApi(form.value)
  ElMessage.success('已添加')
  dialog.value = false
  await load()
}

async function remove(row: LearningResource) {
  await ElMessageBox.confirm(`删除「${row.name}」？`, '确认')
  await deleteResourceApi(row.id)
  await load()
}

onMounted(load)
</script>

<template>
  <div>
    <div class="page-hero">
      <div>
        <h1>学习资源</h1>
        <p>仅保存你添加的真实链接，系统不会编造课程地址。</p>
      </div>
      <div style="display: flex; gap: 8px">
        <el-button @click="router.push('/learning')">返回</el-button>
        <el-button type="primary" class="cp-btn-primary" @click="dialog = true">添加资源</el-button>
      </div>
    </div>
    <div class="cp-card section-card">
      <el-empty v-if="!items.length" description="暂无资源" />
      <el-table v-else :data="items" stripe>
        <el-table-column prop="name" label="名称" min-width="140" />
        <el-table-column prop="category" label="分类" width="100" />
        <el-table-column label="链接" min-width="200">
          <template #default="{ row }">
            <a v-if="(row as LearningResource).url" :href="(row as LearningResource).url!" target="_blank" rel="noopener">{{ (row as LearningResource).url }}</a>
            <span v-else class="faint">—</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="100">
          <template #default="{ row }">
            <el-button link type="danger" @click="remove(row as LearningResource)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>
    <el-dialog v-model="dialog" title="添加资源" width="480px">
      <el-form label-width="80px">
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="URL"><el-input v-model="form.url" placeholder="https://" /></el-form-item>
        <el-form-item label="分类"><el-input v-model="form.category" /></el-form-item>
        <el-form-item label="说明"><el-input v-model="form.description" type="textarea" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" class="cp-btn-primary" @click="create">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>
