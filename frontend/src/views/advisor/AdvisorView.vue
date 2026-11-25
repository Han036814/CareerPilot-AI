<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useAuthStore } from '@/stores/auth'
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

const auth = useAuthStore()
const route = useRoute()
const status = ref<AdvisorStatus | null>(null)
const conversations = ref<ConversationItem[]>([])
const activeId = ref<number | null>(null)
const messages = ref<AdvisorMessage[]>([])
const input = ref('')
const sending = ref(false)
const listLoading = ref(false)
const sideOpen = ref(false)
const chatRef = ref<HTMLElement | null>(null)

const activeConversation = computed(() => conversations.value.find((c) => c.id === activeId.value))
const suggestions = [
  '简历如何优化？',
  '我适合什么岗位？',
  '我还缺哪些技术能力？',
  '两周面试计划',
]

function formatTime(iso: string) {
  if (!iso) return ''
  return iso.replace('T', ' ').slice(5, 16)
}

async function loadStatus() {
  const { data } = await advisorStatusApi()
  status.value = data.data
}

async function loadConversations() {
  listLoading.value = true
  try {
    const { data } = await listConversationsApi()
    conversations.value = data.data
    if (!activeId.value && conversations.value.length) {
      activeId.value = conversations.value[0].id
    }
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
  const { data } = await getConversationApi(activeId.value)
  messages.value = data.data.messages
  await scrollBottom()
}

async function createConversation() {
  const { data } = await createConversationApi('新求职咨询')
  conversations.value.unshift(data.data)
  activeId.value = data.data.id
  messages.value = []
  sideOpen.value = false
}

async function renameConversation(c: ConversationItem) {
  const { value } = await ElMessageBox.prompt('会话标题', '重命名', { inputValue: c.title })
  const { data } = await renameConversationApi(c.id, value)
  const idx = conversations.value.findIndex((x) => x.id === c.id)
  if (idx >= 0) conversations.value[idx] = data.data
}

async function removeConversation(c: ConversationItem) {
  await ElMessageBox.confirm(`删除会话「${c.title}」？`, '确认')
  await deleteConversationApi(c.id)
  conversations.value = conversations.value.filter((x) => x.id !== c.id)
  if (activeId.value === c.id) {
    activeId.value = conversations.value[0]?.id ?? null
  }
}

async function send(text?: string) {
  const content = (text ?? input.value).trim()
  if (!content) return
  if (!activeId.value) {
    await createConversation()
  }
  if (!activeId.value) return
  sending.value = true
  input.value = ''
  try {
    await sendAdvisorMessageApi(activeId.value, content)
    await loadMessages()
    await loadConversations()
  } catch (err: unknown) {
    const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(typeof detail === 'string' ? detail : '发送失败，请稍后重试')
    await loadMessages()
  } finally {
    sending.value = false
    await scrollBottom()
  }
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault()
    send()
  }
}

function autoGrow(e: Event) {
  const el = e.target as HTMLTextAreaElement
  el.style.height = 'auto'
  el.style.height = Math.min(el.scrollHeight, 140) + 'px'
}

watch(activeId, loadMessages)
onMounted(async () => {
  await loadStatus()
  await loadConversations()
  await loadMessages()
  const preset = String(route.query.q || '').trim()
  if (preset) {
    input.value = preset
    await send(preset)
  }
})
</script>

<template>
  <div class="advisor-page">
    <div class="page-head">
      <div class="grow">
        <div class="page-eyebrow"><span class="eyebrow">CAREER COPILOT</span></div>
        <h1>AI 求职顾问</h1>
        <p class="sub">
          结合你的简历、匹配报告与投递进度给出建议。会话已持久化；当前默认规则顾问回复，并明确标注来源，不会伪称大模型输出。
        </p>
      </div>
      <div class="page-actions">
        <span class="badge badge-violet">引用你的资料</span>
        <span class="demo-note">{{ status?.configured ? '服务已配置' : '规则顾问' }}</span>
      </div>
    </div>

    <div class="banner" :class="status?.configured ? 'banner-ok' : 'banner-info'" style="margin-bottom: 14px">
      <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.7">
        <circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16.5v.5" />
      </svg>
      <div>{{ status?.message || '正在检测 AI 服务状态…' }}</div>
    </div>

    <div class="chat-shell">
      <aside class="chat-side" :class="{ 'is-open': sideOpen }">
        <div class="chat-side-head">
          <button class="btn btn-primary btn-sm btn-block" type="button" @click="createConversation">
            新建会话
          </button>
        </div>
        <div class="chat-sessions" v-loading="listLoading">
          <div class="eyebrow" style="padding: 6px 10px 4px">最近会话</div>
          <div v-if="!conversations.length" class="empty" style="padding: 16px">暂无会话</div>
          <div
            v-for="c in conversations"
            :key="c.id"
            class="session-item"
            :class="{ 'is-active': c.id === activeId }"
            @click="activeId = c.id; sideOpen = false"
          >
            <b>{{ c.title }}</b>
            <span>{{ formatTime(c.updated_at) }} · {{ c.message_count }} 条</span>
            <div class="row gap-6" style="margin-top: 4px" @click.stop>
              <button class="btn btn-sm btn-ghost" type="button" style="height: 22px; padding: 0 6px" @click="renameConversation(c)">重命名</button>
              <button class="btn btn-sm btn-ghost" type="button" style="height: 22px; padding: 0 6px; color: var(--red)" @click="removeConversation(c)">删除</button>
            </div>
          </div>
        </div>
        <div class="chat-side-foot">
          <div class="row gap-6" style="margin-bottom: 6px">仅你可见</div>
          对话不会用于模型训练。规则顾问回复会标注「规则生成」。
        </div>
      </aside>

      <section class="chat-main">
        <div class="chat-head">
          <span
            class="avatar"
            style="background: linear-gradient(150deg, #2e5ff9, #12328f); color: #fff; border: 0"
          >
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
          <span class="badge badge-green"><i class="dot" />在线</span>
          <button class="icon-btn" type="button" aria-label="会话列表" @click="sideOpen = !sideOpen">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.7">
              <path d="M4 7h16M4 12h16M4 17h16" />
            </svg>
          </button>
        </div>

        <div ref="chatRef" class="chat-scroll">
          <div v-if="!activeId" class="empty" style="padding: 48px 20px; text-align: center">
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
                  <span class="badge badge-demo" style="height: 17px; font-size: 9px">规则顾问</span>
                </div>
                <div class="msg-bubble">
                  <p>新会话已开始。我可以结合你的简历、岗位匹配报告和投递记录回答。想先聊哪一块？</p>
                </div>
                <div class="chat-suggest">
                  <button v-for="s in suggestions" :key="s" type="button" @click="send(s)">{{ s }}</button>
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
                  <span
                    v-if="m.role !== 'user'"
                    class="badge badge-demo"
                    style="height: 17px; font-size: 9px"
                  >
                    {{ m.model_name || '规则生成' }}
                  </span>
                  <span v-if="m.status && m.status !== 'sent'" class="tiny faint" style="margin-left: 6px">{{ m.status }}</span>
                </div>
                <div class="msg-bubble"><p style="white-space: pre-wrap; margin: 0">{{ m.content }}</p></div>
                <div v-if="m.error_message" class="tiny" style="color: var(--amber); margin-top: 4px">{{ m.error_message }}</div>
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
              <span class="tiny kbd" style="border: 0; box-shadow: none">Enter 发送 · Shift+Enter 换行</span>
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
