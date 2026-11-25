<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import {
  analyzeResumeApi,
  DEFAULT_RESUME_PHOTO,
  emptyContent,
  getResumeApi,
  updateResumeApi,
  type ResumeDetail,
  type ResumeStructuredContent,
} from '@/api/resume'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const saving = ref(false)
const detail = ref<ResumeDetail | null>(null)
const title = ref('')
const changeNote = ref('手动保存')
const content = reactive<ResumeStructuredContent>(emptyContent())
const activeTab = ref('basic')

const resumeId = Number(route.params.id)

function assignContent(c: ResumeStructuredContent) {
  Object.assign(content.basic, c.basic)
  if (!content.basic.photo_url) content.basic.photo_url = DEFAULT_RESUME_PHOTO
  content.education = c.education.map((x) => ({ ...x }))
  content.work_experience = c.work_experience.map((x) => ({ ...x }))
  content.projects = c.projects.map((x) => ({ ...x }))
  content.skills = c.skills.map((x) => ({ ...x }))
  content.certificates = c.certificates.map((x) => ({ ...x }))
  content.self_evaluation = c.self_evaluation || ''
  content.extraction_notes = [...(c.extraction_notes || [])]
}

const photoSrc = () => content.basic.photo_url || DEFAULT_RESUME_PHOTO

async function load() {
  loading.value = true
  try {
    const { data } = await getResumeApi(resumeId)
    detail.value = data.data
    title.value = data.data.title
    assignContent(data.data.content)
  } catch {
    ElMessage.error('简历不存在或无权访问')
    router.replace('/resumes')
  } finally {
    loading.value = false
  }
}

async function save() {
  saving.value = true
  try {
    const { data } = await updateResumeApi(resumeId, {
      title: title.value,
      content: {
        basic: { ...content.basic },
        education: content.education,
        work_experience: content.work_experience,
        projects: content.projects,
        skills: content.skills,
        certificates: content.certificates,
        self_evaluation: content.self_evaluation,
        extraction_notes: content.extraction_notes,
      },
      change_note: changeNote.value || '手动保存',
    })
    detail.value = data.data
    ElMessage.success(`已保存为 v${data.data.current_version}`)
  } catch (err: unknown) {
    const detailMsg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail
    ElMessage.error(detailMsg || '保存失败')
  } finally {
    saving.value = false
  }
}

async function tryAnalyze() {
  try {
    const { data } = await analyzeResumeApi(resumeId)
    ElMessage.success(
      `规则分析完成，完整度 ${data.data?.completeness_score ?? '-'} / 100`,
    )
    router.push({ path: '/analysis', query: { resumeId: String(resumeId) } })
  } catch (err: unknown) {
    const msg =
      (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail ||
      '分析失败'
    ElMessage.error(typeof msg === 'string' ? msg : '分析失败')
  }
}

function addEdu() {
  content.education.push({ school: '', degree: '', major: '', start_date: '', end_date: '', description: '' })
}
function addWork() {
  content.work_experience.push({ company: '', title: '', start_date: '', end_date: '', description: '' })
}
function addProject() {
  content.projects.push({ name: '', role: '', start_date: '', end_date: '', description: '' })
}
function addSkill() {
  content.skills.push({ name: '', level: '' })
}
function addCert() {
  content.certificates.push({ name: '', issuer: '', date: '' })
}

onMounted(load)
</script>

<template>
  <div v-loading="loading">
    <div class="page-hero">
      <div>
        <h1>简历编辑</h1>
        <p>
          当前版本
          <b>v{{ detail?.current_version || '-' }}</b>
          · 解析状态 {{ detail?.parse_status || '-' }}
          <span v-if="detail?.parse_error" style="color: var(--red)"> · {{ detail.parse_error }}</span>
        </p>
      </div>
      <div style="display: flex; gap: 8px; flex-wrap: wrap">
        <el-button @click="router.push('/resumes')">返回列表</el-button>
        <el-button @click="router.push(`/resumes/${resumeId}/versions`)">版本管理</el-button>
        <el-button @click="tryAnalyze">AI 分析</el-button>
        <el-button type="primary" class="cp-btn-primary" :loading="saving" @click="save">保存为新版本</el-button>
      </div>
    </div>

    <el-alert
      v-if="content.extraction_notes?.length"
      type="info"
      :closable="false"
      show-icon
      style="margin-bottom: 14px"
      title="结构化提取说明（非 AI）"
      :description="content.extraction_notes.join('；')"
    />

    <div class="grid-2">
      <div class="cp-card section-card">
        <el-form label-width="88px">
          <el-form-item label="标题">
            <el-input v-model="title" />
          </el-form-item>
          <el-form-item label="变更说明">
            <el-input v-model="changeNote" placeholder="本次保存说明" />
          </el-form-item>
        </el-form>

        <el-tabs v-model="activeTab">
          <el-tab-pane label="基本信息" name="basic">
            <el-form label-width="88px">
              <el-form-item label="证件照">
                <div class="photo-edit">
                  <img class="id-photo" :src="photoSrc()" alt="证件照" />
                  <div class="photo-meta">
                    <div class="tiny faint">演示占位证件照，后续可替换为实际上传</div>
                    <el-input
                      v-model="content.basic.photo_url"
                      placeholder="图片 URL，留空则用演示图"
                      style="margin-top: 8px"
                    />
                    <el-button
                      size="small"
                      style="margin-top: 8px"
                      @click="content.basic.photo_url = DEFAULT_RESUME_PHOTO"
                    >
                      恢复演示图
                    </el-button>
                  </div>
                </div>
              </el-form-item>
              <el-form-item label="姓名"><el-input v-model="content.basic.name" /></el-form-item>
              <el-form-item label="手机"><el-input v-model="content.basic.phone" /></el-form-item>
              <el-form-item label="邮箱"><el-input v-model="content.basic.email" /></el-form-item>
              <el-form-item label="城市"><el-input v-model="content.basic.city" /></el-form-item>
              <el-form-item label="目标岗位"><el-input v-model="content.basic.target_position" /></el-form-item>
            </el-form>
          </el-tab-pane>

          <el-tab-pane label="教育经历" name="education">
            <el-button size="small" @click="addEdu">添加</el-button>
            <div v-for="(item, idx) in content.education" :key="'e'+idx" class="block">
              <el-input v-model="item.school" placeholder="学校" />
              <el-input v-model="item.degree" placeholder="学历" style="margin-top: 8px" />
              <el-input v-model="item.major" placeholder="专业" style="margin-top: 8px" />
              <div style="display: flex; gap: 8px; margin-top: 8px">
                <el-input v-model="item.start_date" placeholder="开始" />
                <el-input v-model="item.end_date" placeholder="结束" />
              </div>
              <el-input v-model="item.description" type="textarea" :rows="2" style="margin-top: 8px" />
              <el-button link type="danger" @click="content.education.splice(idx, 1)">删除</el-button>
            </div>
          </el-tab-pane>

          <el-tab-pane label="工作经历" name="work">
            <el-button size="small" @click="addWork">添加</el-button>
            <div v-for="(item, idx) in content.work_experience" :key="'w'+idx" class="block">
              <el-input v-model="item.company" placeholder="公司" />
              <el-input v-model="item.title" placeholder="职位" style="margin-top: 8px" />
              <div style="display: flex; gap: 8px; margin-top: 8px">
                <el-input v-model="item.start_date" placeholder="开始" />
                <el-input v-model="item.end_date" placeholder="结束" />
              </div>
              <el-input v-model="item.description" type="textarea" :rows="3" style="margin-top: 8px" />
              <el-button link type="danger" @click="content.work_experience.splice(idx, 1)">删除</el-button>
            </div>
          </el-tab-pane>

          <el-tab-pane label="项目经历" name="projects">
            <el-button size="small" @click="addProject">添加</el-button>
            <div v-for="(item, idx) in content.projects" :key="'p'+idx" class="block">
              <el-input v-model="item.name" placeholder="项目名称" />
              <el-input v-model="item.role" placeholder="角色" style="margin-top: 8px" />
              <div style="display: flex; gap: 8px; margin-top: 8px">
                <el-input v-model="item.start_date" placeholder="开始" />
                <el-input v-model="item.end_date" placeholder="结束" />
              </div>
              <el-input v-model="item.description" type="textarea" :rows="3" style="margin-top: 8px" />
              <el-button link type="danger" @click="content.projects.splice(idx, 1)">删除</el-button>
            </div>
          </el-tab-pane>

          <el-tab-pane label="技能/证书" name="skills">
            <el-button size="small" @click="addSkill">添加技能</el-button>
            <div v-for="(item, idx) in content.skills" :key="'s'+idx" class="block rowish">
              <el-input v-model="item.name" placeholder="技能" />
              <el-input v-model="item.level" placeholder="水平（可选）" />
              <el-button link type="danger" @click="content.skills.splice(idx, 1)">删</el-button>
            </div>
            <el-divider />
            <el-button size="small" @click="addCert">添加证书</el-button>
            <div v-for="(item, idx) in content.certificates" :key="'c'+idx" class="block">
              <el-input v-model="item.name" placeholder="证书名称" />
              <el-button link type="danger" @click="content.certificates.splice(idx, 1)">删除</el-button>
            </div>
          </el-tab-pane>

          <el-tab-pane label="自我评价" name="eval">
            <el-input v-model="content.self_evaluation" type="textarea" :rows="8" />
          </el-tab-pane>
        </el-tabs>
      </div>

      <div class="cp-card section-card preview-panel">
        <div class="row-between" style="margin-bottom: 12px">
          <h3>简历预览</h3>
          <span class="tiny faint">含证件照位</span>
        </div>
        <div class="paper-doc">
          <div class="pd-head">
            <div class="grow" style="min-width: 0">
              <div class="pd-name">
                <span>{{ content.basic.name || '姓名待完善' }}</span>
              </div>
              <div class="pd-role">{{ content.basic.target_position || '目标岗位待完善' }}</div>
              <div class="pd-contact">
                <span v-if="content.basic.phone">{{ content.basic.phone }}</span>
                <span v-if="content.basic.email">{{ content.basic.email }}</span>
                <span v-if="content.basic.city">{{ content.basic.city }}</span>
              </div>
            </div>
            <img class="pd-photo" :src="photoSrc()" alt="证件照" />
          </div>

          <div class="pd-sec">
            <h4>教育经历</h4>
            <div v-if="!content.education.length" class="pd-empty">暂无教育经历</div>
            <div v-for="(item, idx) in content.education" :key="'pe'+idx" class="pd-item">
              <b>{{ item.school || '学校' }}</b>
              <div class="pd-meta">
                <span>{{ item.degree }} {{ item.major }}</span>
                <span>{{ item.start_date }} — {{ item.end_date }}</span>
              </div>
            </div>
          </div>

          <div class="pd-sec">
            <h4>工作经历</h4>
            <div v-if="!content.work_experience.length" class="pd-empty">暂无工作经历</div>
            <div v-for="(item, idx) in content.work_experience" :key="'pw'+idx" class="pd-item">
              <b>{{ item.company || '公司' }} · {{ item.title || '职位' }}</b>
              <div class="pd-meta">
                <span>{{ item.start_date }} — {{ item.end_date }}</span>
              </div>
              <p v-if="item.description">{{ item.description }}</p>
            </div>
          </div>

          <div class="pd-sec">
            <h4>技能</h4>
            <div v-if="!content.skills.length" class="pd-empty">暂无技能</div>
            <div v-else class="pd-tags">
              <span v-for="(s, idx) in content.skills" :key="'ps'+idx">{{ s.name }}{{ s.level ? ` · ${s.level}` : '' }}</span>
            </div>
          </div>

          <div v-if="detail?.raw_text" class="pd-sec">
            <h4>原始解析文本（摘录）</h4>
            <p class="pd-empty" style="font-style: normal; white-space: pre-wrap; max-height: 120px; overflow: auto">
              {{ detail.raw_text.slice(0, 400) }}{{ detail.raw_text.length > 400 ? '…' : '' }}
            </p>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.block {
  margin-top: 12px;
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--surface-2);
}
.rowish {
  display: grid;
  grid-template-columns: 1fr 1fr auto;
  gap: 8px;
  align-items: center;
}
.photo-edit {
  display: flex;
  gap: 14px;
  align-items: flex-start;
  width: 100%;
}
.id-photo {
  width: 86px;
  height: 114px;
  object-fit: cover;
  border-radius: 6px;
  border: 1px solid var(--line);
  background: #eef2f8;
  flex: none;
}
.photo-meta {
  flex: 1;
  min-width: 0;
}
.pd-head {
  display: flex;
  gap: 14px;
  align-items: flex-start;
  padding-bottom: 10px;
  border-bottom: 1px solid #e6edf7;
}
.pd-photo {
  width: 72px;
  height: 96px;
  object-fit: cover;
  border-radius: 4px;
  border: 1px solid #d7e0ef;
  flex: none;
  background: #eef2f8;
}
</style>
