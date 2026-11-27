<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { createResourceApi, deleteResourceApi, listResourcesApi, type LearningResource } from '@/api/learning'

const CATEGORY_OPTIONS = ['工程', '编程语言', '框架', '数据库', '工具', '其他']

function resourceTypeLabel(type?: string | null) {
  const map: Record<string, string> = {
    doc: '文档',
    link: '链接',
    video: '视频',
    course: '课程',
  }
  const key = (type || '').trim()
  return map[key] || key || '—'
}

function sourceLabel(source?: string | null) {
  const map: Record<string, string> = {
    demo: '演示数据',
    user: '用户添加',
    resume: '简历解析',
  }
  const key = (source || '').trim()
  return map[key] || key || '—'
}

function errDetail(err: unknown, fallback: string) {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

function isHttpUrl(url?: string | null) {
  const u = (url || '').trim()
  return u.startsWith('http://') || u.startsWith('https://')
}

function shortUrl(url: string) {
  try {
    const u = new URL(url)
    const text = u.host + u.pathname
    return text.length > 24 ? `${text.slice(0, 24)}…` : text
  } catch {
    return url.length > 24 ? `${url.slice(0, 24)}…` : url
  }
}

const router = useRouter()
const loading = ref(false)
const loadFailed = ref(false)
const isNarrow = ref(false)
const items = ref<LearningResource[]>([])
const dialog = ref(false)
const form = ref({ name: '', url: '', category: '工程', description: '' })

let media: MediaQueryList | null = null

function onMediaChange(e: MediaQueryListEvent | MediaQueryList) {
  isNarrow.value = e.matches
}

async function load() {
  loading.value = true
  loadFailed.value = false
  try {
    const { data } = await listResourcesApi()
    items.value = data.data
  } catch (err: unknown) {
    items.value = []
    loadFailed.value = true
    ElMessage.error(errDetail(err, '学习资源加载失败'))
  } finally {
    loading.value = false
  }
}

async function create() {
  if (!form.value.name.trim()) {
    ElMessage.warning('请填写资源名称')
    return
  }
  const url = form.value.url.trim()
  if (url && !isHttpUrl(url)) {
    ElMessage.warning('链接需以 http/https 开头')
    return
  }
  try {
    await createResourceApi({
      ...form.value,
      url: url || undefined,
    })
    ElMessage.success('已添加')
    dialog.value = false
    form.value = { name: '', url: '', category: '工程', description: '' }
    await load()
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '添加失败'))
  }
}

async function remove(row: LearningResource) {
  try {
    await ElMessageBox.confirm(`删除「${row.name}」？`, '确认')
  } catch {
    return
  }
  try {
    await deleteResourceApi(row.id)
    ElMessage.success('已删除')
    await load()
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '删除失败'))
  }
}

onMounted(() => {
  media = window.matchMedia('(max-width: 900px)')
  onMediaChange(media)
  media.addEventListener('change', onMediaChange)
  void load()
})

onBeforeUnmount(() => {
  media?.removeEventListener('change', onMediaChange)
  media = null
})
</script>

<template>
  <div v-loading="loading" class="resources-page">
    <div class="page-hero">
      <div>
        <h1>学习资源</h1>
        <p>仅保存你添加的真实链接，系统不会编造课程地址。</p>
      </div>
      <div class="hero-actions">
        <el-button @click="router.push('/learning')">返回</el-button>
        <el-button type="primary" class="cp-btn-primary" @click="dialog = true">添加资源</el-button>
      </div>
    </div>
    <div class="cp-card section-card">
      <div v-if="!loading && loadFailed" class="empty resources-empty">
        <h4>加载失败，请重试</h4>
        <button class="btn btn-primary btn-sm" type="button" @click="load">重试</button>
      </div>
      <el-empty v-else-if="!loading && !loadFailed && !items.length" description="暂无资源" />
      <el-table v-else-if="items.length" :data="items" stripe>
        <el-table-column prop="name" label="名称" min-width="140" />
        <el-table-column label="类型" width="90">
          <template #default="{ row }">{{ resourceTypeLabel((row as LearningResource).resource_type) }}</template>
        </el-table-column>
        <el-table-column v-if="!isNarrow" prop="category" label="分类" width="100" />
        <el-table-column v-if="!isNarrow" label="来源" width="110">
          <template #default="{ row }">{{ sourceLabel((row as LearningResource).source) }}</template>
        </el-table-column>
        <el-table-column label="链接" min-width="160">
          <template #default="{ row }">
            <el-tooltip
              v-if="(row as LearningResource).url"
              :content="(row as LearningResource).url!"
              placement="top"
            >
              <a
                :href="(row as LearningResource).url!"
                target="_blank"
                rel="noopener"
                class="url-link"
              >{{ shortUrl((row as LearningResource).url!) }}</a>
            </el-tooltip>
            <span v-else class="faint">—</span>
          </template>
        </el-table-column>
        <el-table-column label="操作" width="100" fixed="right">
          <template #default="{ row }">
            <el-button link type="danger" @click="remove(row as LearningResource)">删除</el-button>
          </template>
        </el-table-column>
      </el-table>
    </div>
    <el-dialog v-model="dialog" title="添加资源" :width="'min(480px, 94vw)'">
      <el-form label-width="80px">
        <el-form-item label="名称"><el-input v-model="form.name" /></el-form-item>
        <el-form-item label="URL"><el-input v-model="form.url" placeholder="https://" /></el-form-item>
        <el-form-item label="分类">
          <el-select v-model="form.category" filterable allow-create class="full-select">
            <el-option v-for="c in CATEGORY_OPTIONS" :key="c" :label="c" :value="c" />
          </el-select>
        </el-form-item>
        <el-form-item label="说明"><el-input v-model="form.description" type="textarea" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" class="cp-btn-primary" @click="create">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.resources-page {
  min-width: 0;
}
.hero-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.resources-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 28px 16px;
}
.url-link {
  word-break: break-all;
}
.full-select {
  width: 100%;
}
</style>
