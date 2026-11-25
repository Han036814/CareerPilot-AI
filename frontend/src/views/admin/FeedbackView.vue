<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { adminFeedbackApi, adminFeedbackPatchApi, type FeedbackItem } from '@/api/admin'

const items = ref<FeedbackItem[]>([])
const drawer = ref<FeedbackItem | null>(null)
const filters = reactive({ status: '' })

async function load() {
  try {
    const { data } = await adminFeedbackApi({
      status: filters.status || undefined,
      page: 1,
      page_size: 30,
    })
    items.value = data.data.items
  } catch {
    ElMessage.error('加载反馈失败')
  }
}

async function reply(fb: FeedbackItem) {
  const { value } = await ElMessageBox.prompt('回复内容', `处理 FB-${fb.id}`, {
    inputValue: fb.reply || '感谢反馈，我们已记录并跟进。',
  })
  await adminFeedbackPatchApi(fb.id, { status: '已处理', reply: value })
  ElMessage.success('已回复并标记处理')
  await load()
  drawer.value = items.value.find((x) => x.id === fb.id) || null
}

async function setStatus(fb: FeedbackItem, status: string) {
  await adminFeedbackPatchApi(fb.id, { status })
  ElMessage.success('状态已更新')
  await load()
  drawer.value = items.value.find((x) => x.id === fb.id) || null
}

onMounted(load)
</script>

<template>
  <div>
    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">SUPPORT</span></div>
        <h1>用户反馈</h1>
        <p class="sub">列表、详情、状态流转与回复。</p>
      </div>
    </div>

    <div class="card" style="margin-bottom: 14px">
      <div class="card-body row gap-10">
        <select v-model="filters.status" class="input" style="max-width: 160px" @change="load">
          <option value="">全部状态</option>
          <option>待处理</option>
          <option>处理中</option>
          <option>已处理</option>
        </select>
        <button class="btn btn-primary" type="button" @click="load">刷新</button>
      </div>
    </div>

    <div class="card">
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr><th>ID</th><th>用户</th><th>类型</th><th>内容</th><th>评分</th><th>状态</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="f in items" :key="f.id">
              <td class="mono">FB-{{ f.id }}</td>
              <td>{{ f.user_label }}</td>
              <td>{{ f.feedback_type }}</td>
              <td style="max-width: 280px">{{ f.content }}</td>
              <td class="num">{{ f.rating ?? '—' }}</td>
              <td>
                <span class="badge" :class="f.status === '已处理' ? 'badge-green' : f.status === '处理中' ? 'badge-blue' : 'badge-amber'">
                  {{ f.status }}
                </span>
              </td>
              <td><button class="btn btn-sm btn-ghost" type="button" @click="drawer = f">详情</button></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <div v-if="drawer" class="admin-drawer-mask" @click.self="drawer = null">
      <div class="admin-drawer">
        <div class="row-between" style="margin-bottom: 12px">
          <h3>FB-{{ drawer.id }}</h3>
          <button class="btn btn-sm btn-ghost" type="button" @click="drawer = null">关闭</button>
        </div>
        <div class="tiny faint" style="margin-bottom: 8px">{{ drawer.user_label }} · {{ drawer.feedback_type }}</div>
        <p style="line-height: 1.6; margin-bottom: 12px">{{ drawer.content }}</p>
        <div v-if="drawer.reply" class="card" style="padding: 10px; margin-bottom: 12px">
          <div class="tiny faint">回复</div>
          <div>{{ drawer.reply }}</div>
        </div>
        <div class="row gap-8 wrap">
          <button class="btn btn-sm btn-outline" type="button" @click="setStatus(drawer, '处理中')">标为处理中</button>
          <button class="btn btn-sm btn-primary" type="button" @click="reply(drawer)">回复并完成</button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.admin-drawer-mask {
  position: fixed;
  inset: 0;
  background: rgba(10, 23, 48, 0.28);
  z-index: 40;
  display: flex;
  justify-content: flex-end;
}
.admin-drawer {
  width: min(420px, 100%);
  background: #fff;
  padding: 20px;
  box-shadow: -8px 0 30px rgba(10, 23, 48, 0.12);
}
</style>
