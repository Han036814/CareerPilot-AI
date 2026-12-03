import { defineStore } from 'pinia'
import { ref } from 'vue'

export const useTaskBadgeStore = defineStore('taskBadge', () => {
  const badges = ref<Record<string, number>>({})

  function markDone(key: string) {
    const k = key.trim()
    if (!k) return
    badges.value = { ...badges.value, [k]: (badges.value[k] || 0) + 1 }
  }

  function clear(key: string) {
    const k = key.trim()
    if (!k || !(k in badges.value)) return
    const next = { ...badges.value }
    delete next[k]
    badges.value = next
  }

  function has(key: string) {
    return (badges.value[key] || 0) > 0
  }

  return { badges, markDone, clear, has }
})
