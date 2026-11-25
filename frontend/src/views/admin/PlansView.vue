<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { adminPlanCreateApi, adminPlanPatchApi, adminPlansApi, type AdminPlan } from '@/api/admin'

const items = ref<AdminPlan[]>([])
const loading = ref(false)
const showCreate = ref(false)
const form = reactive({
  code: '',
  name: '',
  price_month: 0,
  price_year: 0,
  price_label: '¥0',
  period_label: '—',
  quota: 60,
  resume_limit: 3,
  status: '启用',
})

async function load() {
  loading.value = true
  try {
    const { data } = await adminPlansApi()
    items.value = data.data
  } catch {
    ElMessage.error('加载套餐失败')
  } finally {
    loading.value = false
  }
}

async function toggleStatus(p: AdminPlan) {
  const next = p.status === '启用' ? '停用' : '启用'
  await adminPlanPatchApi(p.id, { status: next })
  ElMessage.success(`已${next}`)
  await load()
}

async function editPrice(p: AdminPlan) {
  const { value } = await ElMessageBox.prompt('月付价格（整数，元）', `编辑 ${p.name}`, {
    inputValue: String(p.price_month),
  })
  const price_month = Number(value)
  if (Number.isNaN(price_month)) return
  await adminPlanPatchApi(p.id, {
    price_month,
    price_label: price_month ? `¥${price_month} / 月` : '¥0',
  })
  ElMessage.success('价格已更新')
  await load()
}

async function createPlan() {
  if (!form.code || !form.name) {
    ElMessage.warning('请填写 code 与名称')
    return
  }
  await adminPlanCreateApi({ ...form })
  ElMessage.success('套餐已创建')
  showCreate.value = false
  await load()
}

onMounted(load)
</script>

<template>
  <div>
    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">MONETIZATION</span></div>
        <h1>会员套餐</h1>
        <p class="sub">套餐 CRUD、启停与价格调整。</p>
      </div>
      <div class="page-actions">
        <button class="btn btn-primary" type="button" @click="showCreate = !showCreate">新建套餐</button>
      </div>
    </div>

    <div v-if="showCreate" class="card" style="margin-bottom: 14px">
      <div class="card-body grid g-2">
        <input v-model="form.code" class="input" placeholder="code，如 campus2" />
        <input v-model="form.name" class="input" placeholder="名称" />
        <input v-model.number="form.price_month" class="input" type="number" placeholder="月价" />
        <input v-model.number="form.quota" class="input" type="number" placeholder="额度" />
        <button class="btn btn-primary" type="button" @click="createPlan">保存</button>
      </div>
    </div>

    <div class="card">
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr><th>套餐</th><th>价格</th><th>额度</th><th>用户数</th><th>状态</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="p in items" :key="p.id">
              <td>
                <b>{{ p.name }}</b>
                <div class="tiny faint mono">{{ p.code }}</div>
              </td>
              <td>{{ p.price_label }}<div class="tiny faint">{{ p.period_label }}</div></td>
              <td class="num">{{ p.quota }}</td>
              <td class="num">{{ p.user_count }}</td>
              <td>
                <span class="badge" :class="p.status === '启用' ? 'badge-green' : ''">{{ p.status }}</span>
              </td>
              <td class="row gap-6">
                <button class="btn btn-sm btn-ghost" type="button" @click="editPrice(p)">改价</button>
                <button class="btn btn-sm btn-outline" type="button" @click="toggleStatus(p)">
                  {{ p.status === '启用' ? '停用' : '启用' }}
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>
