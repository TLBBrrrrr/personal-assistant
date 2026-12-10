<script setup lang="ts">
import { computed, ref } from 'vue'
import type { EventItem } from '../types'
import { relativeTime, typeDot } from '../utils'
import { deleteEvent, updateEvent } from '../api'

const props = defineProps<{ events: EventItem[]; loading?: boolean }>()
const emit = defineEmits<{ select: [event: EventItem]; changed: [] }>()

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

const busy = ref(false)
const actionError = ref('')
const editing = ref<EventItem | null>(null)
const editTitle = ref('')
const editContent = ref('')
const editTags = ref('')

function openEdit(e: EventItem) {
  editing.value = e
  editTitle.value = e.title
  editContent.value = e.content
  editTags.value = e.tags.join('、')
  actionError.value = ''
}

function closeEdit() {
  editing.value = null
  actionError.value = ''
}

async function saveEdit() {
  if (!editing.value || busy.value || !editTitle.value.trim()) return
  busy.value = true
  actionError.value = ''
  try {
    const tags = editTags.value
      .split(/[、,，\s]+/)
      .map((t) => t.trim())
      .filter(Boolean)
      .slice(0, 20)
    await updateEvent(editing.value.id, {
      title: editTitle.value.trim(),
      content: editContent.value.trim(),
      tags,
    })
    closeEdit()
    emit('changed')
  } catch (e) {
    actionError.value = e instanceof Error ? e.message : '编辑失败'
  } finally {
    busy.value = false
  }
}

async function remove(e: EventItem) {
  if (busy.value) return
  if (!window.confirm(`确定删除这条记录吗？\n\n「${e.title}」`)) return
  busy.value = true
  actionError.value = ''
  try {
    await deleteEvent(e.id)
    emit('changed')
  } catch (err) {
    actionError.value = err instanceof Error ? err.message : '删除失败'
  } finally {
    busy.value = false
  }
}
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

    <p v-if="actionError" class="mb-2 px-1 text-[12px] text-red-500">{{ actionError }}</p>

    <!-- 列表 -->
    <div class="min-h-0 flex-1 space-y-2 overflow-y-auto pr-1">
      <div v-if="loading" class="space-y-2">
        <div v-for="i in 4" :key="i" class="h-16 animate-pulse rounded-2xl bg-black/5 dark:bg-white/5" />
      </div>

      <div
        v-for="event in filtered"
        :key="event.id"
        class="group rounded-2xl border border-transparent bg-white/50 p-3 transition-all hover:-translate-y-0.5 hover:border-white/70 hover:bg-white/80 hover:shadow-md dark:bg-white/[0.04] dark:hover:bg-white/[0.08] dark:hover:border-white/10"
      >
        <div class="flex items-start gap-2.5">
          <span class="mt-1.5 h-2 w-2 shrink-0 rounded-full" :class="typeDot(event.type)" />
          <button class="min-w-0 flex-1 text-left" @click="emit('select', event)">
            <p class="truncate text-[13px] font-medium text-black/85 dark:text-white/85">{{ event.title }}</p>
            <p class="mt-0.5 line-clamp-2 text-[12px] leading-snug text-black/45 dark:text-white/45">
              {{ event.content }}
            </p>
          </button>
          <div class="flex shrink-0 gap-0.5 opacity-0 transition-opacity group-hover:opacity-100 focus-within:opacity-100">
            <button
              @click="openEdit(event)"
              class="flex h-7 w-7 items-center justify-center rounded-lg text-black/40 hover:bg-black/5 hover:text-[#007aff] dark:text-white/40 dark:hover:bg-white/10"
              :aria-label="`编辑 ${event.title}`"
              title="编辑"
            >
              <svg viewBox="0 0 24 24" class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M12 20h9" /><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z" />
              </svg>
            </button>
            <button
              @click="remove(event)"
              class="flex h-7 w-7 items-center justify-center rounded-lg text-black/40 hover:bg-red-50 hover:text-red-500 dark:text-white/40 dark:hover:bg-red-500/10"
              :aria-label="`删除 ${event.title}`"
              title="删除"
            >
              <svg viewBox="0 0 24 24" class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                <path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6" /><path d="M10 11v5M14 11v5" />
              </svg>
            </button>
          </div>
        </div>
        <div class="mt-2 flex items-center gap-2 pl-[18px]">
          <span class="text-[11px] text-black/35 dark:text-white/35">{{ relativeTime(event.occurred_at) }}</span>
          <span
            v-for="tag in event.tags.slice(0, 2)"
            :key="tag"
            class="rounded-md bg-black/[0.04] px-1.5 py-0.5 text-[10px] text-black/40 dark:bg-white/10 dark:text-white/40"
          >#{{ tag }}</span>
        </div>
      </div>

      <div v-if="!loading && filtered.length === 0" class="px-2 py-10 text-center">
        <p class="text-[13px] text-black/40 dark:text-white/40">
          {{ query ? '没有匹配的记录' : '还没有记录' }}
        </p>
        <p class="mt-1 text-[11px] text-black/25 dark:text-white/25">随口说一件事，我会帮你记下来</p>
      </div>
    </div>

    <!-- 编辑弹窗 -->
    <div
      v-if="editing"
      class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      @click.self="closeEdit"
    >
      <div class="glass fade-up w-full max-w-[420px] rounded-[24px] p-6 shadow-2xl">
        <h3 class="text-[16px] font-semibold">编辑记录</h3>
        <div class="mt-4 space-y-3">
          <div>
            <label class="mb-1 block px-1 text-[12px] font-medium text-black/55 dark:text-white/55">标题</label>
            <input
              v-model="editTitle"
              class="w-full rounded-xl border border-black/10 bg-white/70 px-3 py-2.5 text-[14px] outline-none focus:border-[#007aff] focus:ring-4 focus:ring-[#007aff]/10 dark:border-white/10 dark:bg-white/[0.06]"
            />
          </div>
          <div>
            <label class="mb-1 block px-1 text-[12px] font-medium text-black/55 dark:text-white/55">内容</label>
            <textarea
              v-model="editContent"
              rows="4"
              class="w-full resize-none rounded-xl border border-black/10 bg-white/70 px-3 py-2.5 text-[14px] outline-none focus:border-[#007aff] focus:ring-4 focus:ring-[#007aff]/10 dark:border-white/10 dark:bg-white/[0.06]"
            />
          </div>
          <div>
            <label class="mb-1 block px-1 text-[12px] font-medium text-black/55 dark:text-white/55">标签（用、或逗号分隔）</label>
            <input
              v-model="editTags"
              class="w-full rounded-xl border border-black/10 bg-white/70 px-3 py-2.5 text-[14px] outline-none focus:border-[#007aff] focus:ring-4 focus:ring-[#007aff]/10 dark:border-white/10 dark:bg-white/[0.06]"
            />
          </div>
        </div>
        <p v-if="actionError" class="mt-2 text-[12px] text-red-500">{{ actionError }}</p>
        <div class="mt-5 flex justify-end gap-2">
          <button
            @click="closeEdit"
            class="rounded-xl px-4 py-2 text-[14px] text-black/60 hover:bg-black/5 dark:text-white/60 dark:hover:bg-white/10"
          >取消</button>
          <button
            @click="saveEdit"
            :disabled="busy || !editTitle.trim()"
            class="rounded-xl bg-[#007aff] px-4 py-2 text-[14px] font-medium text-white hover:bg-[#0067db] disabled:opacity-50"
          >{{ busy ? '保存中…' : '保存' }}</button>
        </div>
      </div>
    </div>
  </section>
</template>
