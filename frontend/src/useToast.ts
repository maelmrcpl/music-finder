import { ref } from 'vue'

interface Toast {
  message: string
  undo?: () => void
}

const toast = ref<Toast | null>(null)
let timer: ReturnType<typeof setTimeout> | undefined

function show(message: string, undo?: () => void) {
  clearTimeout(timer)
  toast.value = { message, undo }
  timer = setTimeout(() => (toast.value = null), undo ? 8000 : Math.max(3500, message.length * 65))
}

function dismiss() {
  clearTimeout(timer)
  toast.value = null
}

export const useToast = () => ({ toast, show, dismiss })
