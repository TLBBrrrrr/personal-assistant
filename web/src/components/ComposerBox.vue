<script setup lang="ts">
import { ref } from 'vue'

const props = defineProps<{
  loading?: boolean
  placeholder?: string
}>()
const emit = defineEmits<{ send: [text: string] }>()

const text = ref('')

function submit() {
  const value = text.value.trim()
  if (!value || props.loading) return
  emit('send', value)
  text.value = ''
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault()
    submit()
  }
}
</script>

<template>
  <div class="composer focus-ring rounded-[22px] glass px-5 py-4">
    <textarea
      v-model="text"
      :placeholder="placeholder || '问点什么，或随口记一件事…'"
      rows="2"
      :disabled="loading"
      @keydown="onKeydown"
      class="w-full resize-none bg-transparent text-[16px] leading-relaxed outline-none placeholder:text-black/35 dark:placeholder:text-white/30 disabled:opacity-60"
    />
    <div class="mt-2 flex items-center justify-between">
      <span class="text-[12px] text-black/35 dark:text-white/30">
        按 Enter 发送 · Shift + Enter 换行
      </span>
      <button
        type="button"
        :disabled="!text.trim() || loading"
        @click="submit"
        class="flex h-9 w-9 items-center justify-center rounded-full bg-[#007aff] text-white shadow-sm transition-all hover:scale-105 hover:bg-[#0067db] active:scale-95 disabled:scale-100 disabled:bg-black/10 disabled:text-black/30 dark:disabled:bg-white/10 dark:disabled:text-white/25"
        aria-label="发送"
      >
        <svg v-if="!loading" viewBox="0 0 24 24" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M5 12h14M13 6l6 6-6 6" />
        </svg>
        <svg v-else viewBox="0 0 24 24" class="h-4 w-4 animate-spin" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round">
          <path d="M12 3a9 9 0 1 0 9 9" />
        </svg>
      </button>
    </div>
  </div>
</template>
