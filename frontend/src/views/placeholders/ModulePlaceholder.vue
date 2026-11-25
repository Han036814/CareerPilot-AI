<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

const route = useRoute()
const router = useRouter()

const title = computed(() => String(route.meta.title || '功能模块'))
const phase = computed(() => Number(route.meta.phase || 0))
</script>

<template>
  <div class="cp-card placeholder-box">
    <el-tag type="warning" effect="plain" round style="margin-bottom: 14px">
      Phase {{ phase || '后续' }} 待实现
    </el-tag>
    <h2>{{ title }}</h2>
    <p class="muted" style="max-width: 520px; margin: 0 auto 18px; line-height: 1.7">
      该模块已在导航中预留，对应墨刀原型页面。当前 Phase 1 仅完成认证与基础布局，不会伪造业务成功结果。请等待对应阶段开发完成后使用真实 API。
    </p>
    <el-button type="primary" class="cp-btn-primary" @click="router.push('/dashboard')">返回工作台</el-button>
  </div>
</template>
