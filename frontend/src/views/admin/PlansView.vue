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
  quota: 60,
  resume_limit: 3,
  featuresText: '',
  status: '启用',
  sort_order: 0,
})

function buildLabels(price_month: number, price_year: number) {
  const price_label = price_month > 0 ? `¥${price_month} / 月` : '¥0'
  const period_label = price_year > 0 ? `月付 · 年付 ¥${price_year}` : '—'
  return { price_label, period_label }
}

function priceDisplay(p: AdminPlan) {
  const month = Number(p.price_month) || 0
  const year = Number(p.price_year) || 0
  const monthLine = month > 0 ? `¥${month} / 月` : '免费'
  let yearLine = '不支持年付'
  let saveText = ''
  if (year > 0) {
    yearLine = `年付 ¥${year}`
    if (month > 0) {
      const save = month * 12 - year
      if (save > 0) saveText = `（较月付省 ¥${save}）`
    }
  }
  return { monthLine, yearLine, saveText }
}

function isNonNegInt(v: unknown): boolean {
  const n = Number(v)
  return Number.isInteger(n) && n >= 0
}

function parseFeatures(text: string): string[] {
  return text
    .split(/[,，\n]+/)
    .map((s) => s.trim())
    .filter(Boolean)
}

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
  try {
    await ElMessageBox.confirm(
      next === '停用' ? `停用套餐「${p.name}」？` : `启用套餐「${p.name}」？`,
      '确认操作',
      { type: 'warning', confirmButtonText: '确认', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await adminPlanPatchApi(p.id, { status: next })
    ElMessage.success(`已${next}`)
    await load()
  } catch {
    ElMessage.error('操作失败')
  }
}

async function editPrice(p: AdminPlan) {
  let value: string
  try {
    const res = await ElMessageBox.prompt('月付价格（整数，元）', `编辑 ${p.name}`, {
      inputValue: String(p.price_month),
    })
    value = res.value
  } catch {
    return
  }
  const price_month = Number(value)
  if (value.trim() === '' || Number.isNaN(price_month) || price_month < 0 || !Number.isInteger(price_month)) {
    ElMessage.warning('请输入非负整数')
    return
  }
  const labels = buildLabels(price_month, p.price_year)
  try {
    await adminPlanPatchApi(p.id, {
      price_month,
      price_label: labels.price_label,
      period_label: labels.period_label,
    })
    ElMessage.success('价格已更新')
    await load()
  } catch {
    ElMessage.error('操作失败')
  }
}

async function createPlan() {
  if (!form.code.trim() || !form.name.trim()) {
    ElMessage.warning('请填写 code 与名称')
    return
  }
  if (
    !isNonNegInt(form.price_month) ||
    !isNonNegInt(form.price_year) ||
    !isNonNegInt(form.quota) ||
    !isNonNegInt(form.resume_limit)
  ) {
    ElMessage.warning('月价、年价、额度、简历上限须为非负整数')
    return
  }
  const price_month = Number(form.price_month)
  const price_year = Number(form.price_year)
  const labels = buildLabels(price_month, price_year)
  try {
    await adminPlanCreateApi({
      code: form.code.trim(),
      name: form.name.trim(),
      price_month,
      price_year,
      price_label: labels.price_label,
      period_label: labels.period_label,
      quota: Number(form.quota),
      resume_limit: Number(form.resume_limit),
      features: parseFeatures(form.featuresText),
      status: form.status,
      sort_order: Number(form.sort_order) || 0,
    })
    ElMessage.success('套餐已创建')
    showCreate.value = false
    await load()
  } catch {
    ElMessage.error('创建失败')
  }
}

onMounted(load)
</script>

<template>
  <div class="plans-page">
    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">MONETIZATION</span></div>
        <h1>会员套餐</h1>
        <p class="sub">新建套餐、调整价格与启停状态（暂不支持删除）。</p>
      </div>
      <div class="page-actions">
        <button class="btn btn-primary" type="button" @click="showCreate = !showCreate">新建套餐</button>
      </div>
    </div>

    <div v-if="showCreate" class="card create-card">
      <div class="card-body create-grid">
        <input v-model="form.code" class="input" placeholder="code，如 campus2" />
        <input v-model="form.name" class="input" placeholder="名称" />
        <input v-model.number="form.price_month" class="input" type="number" min="0" placeholder="月价" />
        <input v-model.number="form.price_year" class="input" type="number" min="0" placeholder="年付价" />
        <input v-model.number="form.quota" class="input" type="number" min="0" placeholder="额度" />
        <input v-model.number="form.resume_limit" class="input" type="number" min="0" placeholder="简历上限" />
        <input v-model.number="form.sort_order" class="input" type="number" placeholder="排序" />
        <select v-model="form.status" class="input">
          <option value="启用">启用</option>
          <option value="停用">停用</option>
        </select>
        <textarea
          v-model="form.featuresText"
          class="textarea create-features"
          rows="2"
          placeholder="权益（逗号或换行分隔）"
        />
        <button class="btn btn-primary" type="button" :disabled="loading" @click="createPlan">保存</button>
      </div>
    </div>

    <div class="card">
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>套餐</th>
              <th>价格</th>
              <th>额度</th>
              <th>简历上限</th>
              <th>权益</th>
              <th>用户数</th>
              <th>状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="p in items" :key="p.id">
              <td>
                <b>{{ p.name }}</b>
                <div class="tiny faint mono">{{ p.code }}</div>
              </td>
              <td>
                <template v-for="d in [priceDisplay(p)]" :key="p.id + '-price'">
                  {{ d.monthLine }}
                  <div class="tiny faint">
                    {{ d.yearLine }}<span v-if="d.saveText">{{ d.saveText }}</span>
                  </div>
                </template>
              </td>
              <td class="num">{{ p.quota }}</td>
              <td class="num">{{ p.resume_limit }}</td>
              <td>
                <div class="tiny faint">{{ p.features?.length || 0 }} 条</div>
                <div class="row gap-6 wrap feat-chips">
                  <span v-for="(f, i) in (p.features || []).slice(0, 2)" :key="i" class="chip">{{ f }}</span>
                  <span v-if="(p.features?.length || 0) > 2" class="chip">+{{ p.features.length - 2 }}</span>
                </div>
              </td>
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

<style scoped>
.plans-page {
  min-width: 0;
}
.create-card {
  margin-bottom: 14px;
}
.create-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.create-features {
  grid-column: 1 / -1;
}
.feat-chips {
  margin-top: 4px;
}

@media (max-width: 768px) {
  .create-grid {
    grid-template-columns: 1fr;
  }
}
</style>
