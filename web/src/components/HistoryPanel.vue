<script setup lang="ts">
import { computed, ref } from 'vue'
import type { EventItem } from '../types'
import { relativeTime, typeDot } from '../utils'

const props = defineProps<{ events: EventItem[]; loading?: boolean }>()
const emit = defineEmits<{ select: [event: EventItem] }>()

const query = ref('')
const filtered = computed(() => {
  const q = query.value.trim().toLowerCase()
  if (!q) return props.events
  return props.events.filter(
    (e) =>
      e.title.toLowerCase().includes(q) ||
      e.content.toLowerCase().includes(q) ||
      e.tags.some((t) => t.toLowerCase().includes(q)),
  )
})
</script>

<template>
  <section class="flex h-full flex-col">
    <header class="mb-4 flex items-center justify-between px-1">
      <div class="flex items-center gap-2">
        <span class="flex h-7 w-7 items-center justify-center rounded-lg bg-black/5 dark:bg-white/10">
          <svg viewBox="0 0 24 24" class="h-4 w-4 text-black/60 dark:text-white/60" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M3 12a9 9 0 1 0 3-6.7L3 8" /><path d="M3 3v5h5" />
          </svg>
        </span>
        <h2 class="text-[15px] font-semibold tracking-tight">事件档案</h2>
      </div>
      <span class="rounded-full bg-black/5 px-2 py-0.5 text-[11px] font-medium text-black/45 dark:bg-white/10 dark:text-white/45">
        {{ events.length }}
      </span>
    </header>

    <!-- 搜索 -->
    <div class="mb-3 flex items-center gap-2 rounded-xl bg-black/[0.04] px-3 py-2 dark:bg-white/[0.06]">
      <svg viewBox="0 0 24 24" class="h-4 w-4 text-black/30 dark:text-white/30" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
        <circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" />
      </svg>
      <input
        v-model="query"
        placeholder="搜索记录"
        class="w-full bg-transparent text-[13px] outline-none placeholder:text-black/30 dark:placeholder:text-white/30"
      />
    </div>

    <!-- 列表 -->
    <div class="min-h-0 flex-1 space-y-2 overflow-y-auto pr-1">
      <div v-if="loading" class="space-y-2">
        <div v-for="i in 4" :key="i" class="h-16 animate-pulse rounded-2xl bg-black/5 dark:bg-white/5" />
      </div>

      <button
        v-for="event in filtered"
        :key="event.id"
        @click="emit('select', event)"
        class="group w-full rounded-2xl border border-transparent bg-white/50 p-3 text-left transition-all hover:-translate-y-0.5 hover:border-white/70 hover:bg-white/80 hover:shadow-md dark:bg-white/[0.04] dark:hover:bg-white/[0.08] dark:hover:border-white/10"
      >
        <div class="flex items-start gap-2.5">
          <span class="mt-1.5 h-2 w-2 shrink-0 rounded-full" :class="typeDot(event.type)" />
          <div class="min-w-0 flex-1">
            <p class="truncate text-[13px] font-medium text-black/85 dark:text-white/85">{{ event.title }}</p>
            <p class="mt-0.5 line-clamp-2 text-[12px] leading-snug text-black/45 dark:text-white/45">
              {{ event.content }}
            </p>
            <div class="mt-2 flex items-center gap-2">
              <span class="text-[11px] text-black/35 dark:text-white/35">{{ relativeTime(event.occurred_at) }}</span>
              <span
                v-for="tag in event.tags.slice(0, 2)"
                :key="tag"
                class="rounded-md bg-black/[0.04] px-1.5 py-0.5 text-[10px] text-black/40 dark:bg-white/10 dark:text-white/40"
              >#{{ tag }}</span>
            </div>
          </div>
        </div>
      </button>

      <div v-if="!loading && filtered.length === 0" class="px-2 py-10 text-center">
        <p class="text-[13px] text-black/40 dark:text-white/40">
          {{ query ? '没有匹配的记录' : '还没有记录' }}
        </p>
        <p class="mt-1 text-[11px] text-black/25 dark:text-white/25">随口说一件事，我会帮你记下来</p>
      </div>
    </div>
  </section>
</template>
