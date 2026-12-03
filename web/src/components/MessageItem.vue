<script setup lang="ts">
import type { ChatMessage } from '../types'

defineProps<{ message: ChatMessage }>()
</script>

<template>
  <div class="fade-up flex gap-3" :class="message.role === 'user' ? 'justify-end' : 'justify-start'">
    <!-- 助理头像 -->
    <div
      v-if="message.role === 'assistant'"
      class="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-[#007aff] to-[#5e5ce6] text-white shadow-sm"
    >
      <svg viewBox="0 0 24 24" class="h-[18px] w-[18px]" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
        <path d="M12 3a6 6 0 0 0-6 6c0 2 .8 3.5 2 4.5V17a2 2 0 0 0 2 2h4a2 2 0 0 0 2-2v-3.5c1.2-1 2-2.5 2-4.5a6 6 0 0 0-6-6Z" />
        <path d="M9 21h6" />
      </svg>
    </div>

    <div class="max-w-[min(720px,80%)]">
      <div
        class="rounded-[20px] px-4 py-3 text-[15px] leading-[1.7] shadow-sm"
        :class="message.role === 'user'
          ? 'rounded-br-md bg-[#007aff] text-white'
          : 'rounded-bl-md glass text-black/85 dark:text-white/85'"
      >
        <div v-if="message.pending" class="flex items-center gap-1.5 py-1">
          <span class="h-1.5 w-1.5 animate-bounce rounded-full bg-black/30 dark:bg-white/40" style="animation-delay: 0ms" />
          <span class="h-1.5 w-1.5 animate-bounce rounded-full bg-black/30 dark:bg-white/40" style="animation-delay: 150ms" />
          <span class="h-1.5 w-1.5 animate-bounce rounded-full bg-black/30 dark:bg-white/40" style="animation-delay: 300ms" />
        </div>
        <p v-else class="whitespace-pre-wrap break-words">{{ message.content }}</p>
      </div>
      <p
        class="mt-1 px-1 text-[10px] text-black/25 dark:text-white/25"
        :class="message.role === 'user' ? 'text-right' : 'text-left'"
      >
        {{ new Date(message.created_at).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' }) }}
      </p>
    </div>

    <!-- 用户头像 -->
    <div
      v-if="message.role === 'user'"
      class="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-black/10 text-[13px] font-semibold text-black/60 dark:bg-white/15 dark:text-white/70"
    >我</div>
  </div>
</template>
