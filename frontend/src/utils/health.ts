import { ref } from 'vue'

export const apiOk = ref<boolean | null>(null)

export function markApiResult(ok: boolean) {
  apiOk.value = ok
}
