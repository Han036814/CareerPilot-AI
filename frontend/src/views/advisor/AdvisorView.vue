<script setup lang="ts">
import { computed, nextTick, onActivated, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
import { useTaskBadgeStore } from '@/stores/taskBadge'
import {
  advisorStatusApi,
  createConversationApi,
  deleteConversationApi,
  getConversationApi,
  listConversationsApi,
  renameConversationApi,
  sendAdvisorMessageApi,
  type AdvisorMessage,
  type AdvisorStatus,
  type ConversationItem,
} from '@/api/advisor'

defineOptions({ name: 'AdvisorView' })

type AdvisorStatusView = AdvisorStatus & { disclaimer?: string | null }

const TOOL_LABELS: { keys: string[]; label: string }[] = [
  { keys: ['list_user_resumes', 'get_resume_detail'], label: '简历' },
  { keys: ['list_user_jobs'], label: '岗位' },
  { keys: ['get_job_match_history'], label: '匹配记录' },
  { keys: ['list_job_applications', 'get_application_statistics'], label: '投递记录' },
  { keys: ['list_mock_interviews'], label: '模拟面试' },
  { keys: ['get_skill_gaps'], label: '技能差距' },
  { keys: ['get_user_profile'], label: '个人资料' },
]

function statusLabel(status?: string | null) {
  const map: Record<string, string> = {
    received: '已发送',
    llm_generated: '大模型生成',
    rule_generated: '规则生成',
    error: '回复失败',
    pending: '生成中',
  }
  const key = (status || '').trim()
  return map[key] || key || '—'
}

function sourceBadgeText(m: AdvisorMessage) {
  if (m.status === 'llm_generated') return m.model_name || '大模型生成'
  if (m.status === 'rule_generated') return '规则生成'
  if (m.status === 'error') return '回复失败'
  return statusLabel(m.status)
}

function sourceTooltip(m: AdvisorMessage) {
  const parts = [`来源状态：${statusLabel(m.status)}`]
  if (m.model_name) parts.push(m.model_name)
  return parts.join(' · ')
}

function errDetail(err: unknown, fallback: string) {
  const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : fallback
}

function isCancel(err: unknown) {
  return err === 'cancel' || err === 'close'
}

function lastUserContentBefore(messages: AdvisorMessage[], errorId: number) {
  const idx = messages.findIndex((m) => m.id === errorId)
  if (idx < 0) return ''
  for (let i = idx - 1; i >= 0; i -= 1) {
    if (messages[i].role === 'user' && messages[i].content.trim()) {
      return messages[i].content
    }
  }
  return ''
}

const auth = useAuthStore()
const route = useRoute()
const taskBadge = useTaskBadgeStore()
const status = ref<AdvisorStatusView | null>(null)
const conversations = ref<ConversationItem[]>([])
const activeId = ref<number | null>(null)
const messages = ref<AdvisorMessage[]>([])
const input = ref('')
const sending = ref(false)
const listLoading = ref(false)
const sideOpen = ref(false)
const chatRef = ref<HTMLElement | null>(null)
const inputRef = ref<HTMLTextAreaElement | null>(null)

let msgSeq = 0

const activeConversation = computed(() => conversations.value.find((c) => c.id === activeId.value))
const suggestions = [
  '简历如何优化？',
  '我适合什么岗位？',
  '我还缺哪些技术能力？',
  '两周面试计划',
]

const serviceLabel = computed(() => {
  const s = status.value
  if (!s) return '检测中…'
  if (s.configured && s.provider && s.model) return `${s.provider} · ${s.model}`
  if (s.configured) return '已配置'
  return '规则顾问'
})

const serviceBadge = computed(() => (status.value?.configured ? '大模型在线' : '规则模式'))
const serviceBadgeClass = computed(() => (status.value?.configured ? 'badge-green' : 'badge-violet'))

const toolsLine = computed(() => {
  const tools = status.value?.tools_available || []
  if (!tools.length) return ''
  const seen = new Set<string>()
  const labels: string[] = []
  for (const group of TOOL_LABELS) {
    if (group.keys.some((k) => tools.includes(k)) && !seen.has(group.label)) {
      seen.add(group.label)
      labels.push(group.label)
    }
  }
  return labels.length ? `可访问资料：${labels.join('、')}` : ''
})

function formatTime(iso: string) {
  if (!iso) return ''
  return iso.replace('T', ' ').slice(5, 16)
}

async function loadStatus() {
  try {
    const { data } = await advisorStatusApi()
    status.value = data.data as AdvisorStatusView
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '顾问状态加载失败'))
  }
}

async function loadConversations() {
  listLoading.value = true
  try {
    const { data } = await listConversationsApi()
    conversations.value = data.data
    if (!activeId.value && conversations.value.length) {
      activeId.value = conversations.value[0].id
    }
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '会话列表加载失败'))
  } finally {
    listLoading.value = false
  }
}

async function scrollBottom() {
  await nextTick()
  if (chatRef.value) chatRef.value.scrollTop = chatRef.value.scrollHeight
}

async function loadMessages() {
  if (!activeId.value) {
    messages.value = []
    return
  }
  const seq = ++msgSeq
  const cid = activeId.value
  try {
    const { data } = await getConversationApi(cid)
    if (seq !== msgSeq || activeId.value !== cid) return
    messages.value = data.data.messages
    await scrollBottom()
  } catch (err: unknown) {
    if (seq !== msgSeq) return
    ElMessage.error(errDetail(err, '消息加载失败'))
  }
}

async function createConversation() {
  try {
    const { data } = await createConversationApi('新求职咨询')
    conversations.value.unshift(data.data)
    activeId.value = data.data.id
    messages.value = []
    sideOpen.value = false
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '创建会话失败'))
  }
}

async function renameConversation(c: ConversationItem) {
  try {
    const { value } = await ElMessageBox.prompt('会话标题', '重命名', { inputValue: c.title })
    const { data } = await renameConversationApi(c.id, value)
    const idx = conversations.value.findIndex((x) => x.id === c.id)
    if (idx >= 0) conversations.value[idx] = data.data
  } catch (err: unknown) {
    if (isCancel(err)) return
    ElMessage.error(errDetail(err, '重命名失败'))
  }
}

async function removeConversation(c: ConversationItem) {
  try {
    await ElMessageBox.confirm(`删除会话「${c.title}」？`, '确认')
  } catch (err: unknown) {
    if (isCancel(err)) return
    return
  }
  try {
    await deleteConversationApi(c.id)
    conversations.value = conversations.value.filter((x) => x.id !== c.id)
    if (activeId.value === c.id) {
      activeId.value = conversations.value[0]?.id ?? null
    }
  } catch (err: unknown) {
    ElMessage.error(errDetail(err, '删除失败'))
  }
}

async function send(text?: string) {
  const content = (text ?? input.value).trim()
  if (!content || sending.value) return
  if (!activeId.value) {
    await createConversation()
  }
  if (!activeId.value) return
  sending.value = true
  input.value = ''
  if (inputRef.value) {
    inputRef.value.style.height = 'auto'
  }
  try {
    await sendAdvisorMessageApi(activeId.value, content)
    await loadMessages()
    await loadConversations()
    if (route.name !== 'advisor') {
      taskBadge.markDone('advisor')
    }
  } catch (err: unknown) {
    if (route.name === 'advisor') {
      ElMessage.error(errDetail(err, '发送失败，请稍后重试'))
    }
    await loadMessages()
  } finally {
    sending.value = false
    await scrollBottom()
  }
}

function retryError(m: AdvisorMessage) {
  const prev = lastUserContentBefore(messages.value, m.id)
  if (!prev) return
  void send(prev)
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    void send()
  }
}

function autoGrow() {
  const el = inputRef.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight, 140)}px`
}

watch(activeId, () => {
  void loadMessages()
})

let lastAppliedPreset = ''

async function applyPresetQuery() {
  const preset = String(route.query.q || '').trim()
  if (!preset || preset === lastAppliedPreset) return
  lastAppliedPreset = preset
  input.value = preset
  await send(preset)
}

watch(
  () => String(route.query.q || '').trim(),
  () => {
    void applyPresetQuery()
  },
)

onActivated(async () => {
  taskBadge.clear('advisor')
  await loadMessages()
})

onMounted(async () => {
  await loadStatus()
  await loadConversations()
  await loadMessages()
  await applyPresetQuery()
})
</script>

<template>
  <div class="advisor-page">
    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">CAREER COPILOT</span></div>
        <h1>AI 求职顾问</h1>
        <p class="sub">
          结合你的简历、岗位匹配报告与投递记录给出建议。会话已持久化；每条回答都会按真实来源标注（大模型 / 规则），不会伪称。
        </p>
      </div>
      <div class="page-actions">
        <span class="badge badge-violet">引用你的资料</span>
        <span class="demo-note">{{ serviceLabel }}</span>
      </div>
    </div>

    <div class="banner banner-row" :class="status?.configured ? 'banner-ok' : 'banner-info'">
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
        <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
      </svg>
      <div class="banner-body">
        <div>{{ status?.message || '正在检测 AI 服务状态…' }}</div>
        <div v-if="status?.disclaimer" class="tiny faint banner-disclaimer">{{ status.disclaimer }}</div>
        <div v-if="toolsLine" class="tiny faint banner-tools">{{ toolsLine }}</div>
      </div>
    </div>

    <div class="chat-shell">
      <aside class="chat-side" :class="{ 'is-open': sideOpen }">
        <div class="chat-side-head">
          <button class="btn btn-primary btn-sm btn-block" type="button" @click="createConversation">
            新建会话
          </button>
        </div>
        <div class="chat-sessions" v-loading="listLoading">
          <div class="eyebrow side-eyebrow">最近会话</div>
          <div v-if="!conversations.length" class="empty side-empty">暂无会话</div>
          <div
            v-for="c in conversations"
            :key="c.id"
            class="session-item"
            :class="{ 'is-active': c.id === activeId }"
            @click="activeId = c.id; sideOpen = false"
          >
            <b>{{ c.title }}</b>
            <span>{{ formatTime(c.updated_at) }} · {{ c.message_count }} 条</span>
            <div class="row gap-6 session-actions" @click.stop>
              <button class="btn btn-sm btn-ghost mini-btn" type="button" @click="renameConversation(c)">重命名</button>
              <button class="btn btn-sm btn-ghost mini-btn mini-btn-danger" type="button" @click="removeConversation(c)">删除</button>
            </div>
          </div>
        </div>
        <div class="chat-side-foot side-note">
          <div class="row gap-6 side-note-title">仅你可见</div>
          对话不会用于模型训练。规则顾问回复会标注「规则生成」。
        </div>
      </aside>

      <section class="chat-main">
        <div class="chat-head">
          <span class="avatar ai-avatar">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
              <path d="M12 3l2 5 5 .5-4 3.5 1.5 5L12 14.5 7.5 17l1.5-5-4-3.5 5-.5z" />
            </svg>
          </span>
          <div class="grow">
            <h3>CareerPilot 顾问</h3>
            <div class="sub">
              {{ activeConversation?.title || '选择或新建会话' }}
              <span v-if="status?.provider"> · {{ status.provider }}</span>
            </div>
          </div>
          <span class="badge" :class="serviceBadgeClass"><i class="dot" />{{ serviceBadge }}</span>
          <button class="icon-btn" type="button" aria-label="会话列表" @click="sideOpen = !sideOpen">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.7">
              <path d="M4 7h16M4 12h16M4 17h16" />
            </svg>
          </button>
        </div>

        <div ref="chatRef" class="chat-scroll">
          <div v-if="!activeId" class="empty empty-center">
            选择或新建一个会话开始咨询
          </div>
          <template v-else>
            <div v-if="!messages.length" class="msg msg-ai">
              <span class="avatar">
                <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7">
                  <path d="M12 3l2 5 5 .5-4 3.5 1.5 5L12 14.5 7.5 17l1.5-5-4-3.5 5-.5z" />
                </svg>
              </span>
              <div class="msg-body">
                <div class="msg-who">
                  CareerPilot 顾问
                  <span class="badge source-badge" :class="serviceBadgeClass">{{ serviceBadge }}</span>
                </div>
                <div class="msg-bubble">
                  <p>新会话已开始。我可以结合你的简历、岗位匹配报告和投递记录回答。想先聊哪一块？</p>
                </div>
                <div class="chat-suggest">
                  <button
                    v-for="s in suggestions"
                    :key="s"
                    type="button"
                    :disabled="sending"
                    @click="send(s)"
                  >
                    {{ s }}
                  </button>
                </div>
              </div>
            </div>

            <div
              v-for="m in messages"
              :key="m.id"
              class="msg"
              :class="m.role === 'user' ? 'msg-user' : 'msg-ai'"
            >
              <span v-if="m.role === 'user'" class="avatar">{{ auth.initial }}</span>
              <span v-else class="avatar">
                <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7">
                  <path d="M12 3l2 5 5 .5-4 3.5 1.5 5L12 14.5 7.5 17l1.5-5-4-3.5 5-.5z" />
                </svg>
              </span>
              <div class="msg-body">
                <div class="msg-who">
                  {{ m.role === 'user' ? '你' : m.role === 'assistant' ? 'CareerPilot 顾问' : '系统' }}
                  <el-tooltip
                    v-if="m.role !== 'user'"
                    :content="sourceTooltip(m)"
                    placement="top"
                  >
                    <span
                      class="badge source-badge"
                      :class="m.status === 'error' ? 'badge-amber source-error' : 'badge-demo'"
                    >
                      {{ sourceBadgeText(m) }}
                    </span>
                  </el-tooltip>
                  <span v-if="m.role !== 'user' && m.status === 'error'" class="tiny faint status-hint">
                    {{ statusLabel(m.status) }}
                  </span>
                </div>
                <div class="msg-bubble"><p class="msg-text">{{ m.content }}</p></div>
                <div v-if="m.error_message" class="tiny err-text">{{ m.error_message }}</div>
                <button
                  v-if="m.status === 'error' && lastUserContentBefore(messages, m.id)"
                  class="btn btn-sm btn-outline retry-btn"
                  type="button"
                  :disabled="sending"
                  @click="retryError(m)"
                >
                  重试
                </button>
              </div>
            </div>

            <div v-if="sending" class="msg msg-ai">
              <span class="avatar">
                <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7">
                  <path d="M12 3l2 5 5 .5-4 3.5 1.5 5L12 14.5 7.5 17l1.5-5-4-3.5 5-.5z" />
                </svg>
              </span>
              <div class="msg-body">
                <div class="msg-who">CareerPilot 顾问</div>
                <div class="typing"><i /><i /><i /></div>
              </div>
            </div>
          </template>
        </div>

        <div class="chat-input-wrap">
          <div class="chat-input">
            <textarea
              ref="inputRef"
              v-model="input"
              rows="1"
              placeholder="问点什么，比如：我的简历还差什么？"
              aria-label="输入消息"
              :disabled="sending"
              @input="autoGrow"
              @keydown="onKeydown"
            />
            <div class="chat-input-bar">
              <span class="tiny">可引用简历、岗位、报告</span>
              <span class="spacer" />
              <span class="tiny kbd kbd-tip">Enter 发送 · Shift+Enter 换行</span>
              <button class="btn btn-primary btn-sm" type="button" :disabled="sending || !input.trim()" @click="send()">
                发送
              </button>
            </div>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.advisor-page {
  min-width: 0;
}
.banner-row {
  margin-bottom: 14px;
  align-items: flex-start;
}
.banner-body {
  min-width: 0;
}
.banner-disclaimer,
.banner-tools {
  margin-top: 4px;
}
.side-eyebrow {
  padding: 6px 10px 4px;
}
.side-empty {
  padding: 16px;
}
.empty-center {
  padding: 48px 20px;
  text-align: center;
}
.session-actions {
  margin-top: 4px;
}
.mini-btn {
  height: 22px;
  padding: 0 6px;
}
.mini-btn-danger {
  color: var(--red);
}
.ai-avatar {
  background: linear-gradient(150deg, #2e5ff9, #12328f);
  color: #fff;
  border: 0;
}
.source-badge {
  height: 17px;
  font-size: 9px;
}
.source-error {
  color: #8a5b00;
}
.status-hint {
  margin-left: 6px;
}
.msg-text {
  white-space: pre-wrap;
  margin: 0;
  word-break: break-word;
}
.err-text {
  color: var(--amber);
  margin-top: 4px;
}
.retry-btn {
  margin-top: 8px;
}
.kbd-tip {
  border: 0;
  box-shadow: none;
}
.side-note {
  font-size: 11px;
  line-height: 1.5;
}
.side-note-title {
  margin-bottom: 6px;
}
</style>
