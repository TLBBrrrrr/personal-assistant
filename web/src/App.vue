<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { checkSession, fetchBootstrap, garminSyncStatus, logout, makeSessionId, sendChat, triggerGarminSync } from './api'
import type { BootstrapData, ChatMessage, EventItem } from './types'
import { greeting, uid } from './utils'
import ComposerBox from './components/ComposerBox.vue'
import HistoryPanel from './components/HistoryPanel.vue'
import InsightsPanel from './components/InsightsPanel.vue'
import LoginView from './components/LoginView.vue'
import MessageItem from './components/MessageItem.vue'
import PoetryView from './components/PoetryView.vue'

const view = ref<'chat' | 'poetry'>('chat')
const authed = ref(false)
const username = ref('')
const isOwner = ref(false)
const authChecking = ref(true)
const sessionId = makeSessionId()
const boot = ref<BootstrapData>({
  events: [], recommendations: [], metrics: [], stats: { event_count: 0, metric_count: 0 },
})
const bootLoading = ref(true)
const messages = ref<ChatMessage[]>([])
const sending = ref(false)
const error = ref('')
const showHistory = ref(false) // 手机端抽屉
const showInsights = ref(false)
const chatScroll = ref<HTMLElement | null>(null)
const garminSyncing = ref(false)
const garminToast = ref('')
let garminToastTimer: ReturnType<typeof setTimeout> | null = null
// 左侧档案栏常驻开关：默认常驻，用户选择写入 localStorage，跨刷新保持
const LEFT_PIN_KEY = 'pa.leftSidebarPinned'
const leftPinned = ref(localStorage.getItem(LEFT_PIN_KEY) !== '0')
const isPhone = ref(false) // <768px 时侧栏只能做抽屉（避免挤扁对话区）
let phoneMq: MediaQueryList | null = null

function syncPhone() {
  isPhone.value = phoneMq?.matches ?? false
  if (!isPhone.value) showHistory.value = false // 离开手机宽度时收掉抽屉，避免残留遮罩
}

function toggleLeft() {
  if (isPhone.value) {
    showHistory.value = !showHistory.value
    return
  }
  leftPinned.value = !leftPinned.value
  localStorage.setItem(LEFT_PIN_KEY, leftPinned.value ? '1' : '0')
}

const suggestions = [
  { icon: '📝', text: '帮我记一件事：明天下午三点开会' },
  { icon: '🔍', text: '我上周做了什么？' },
  { icon: '💪', text: '根据我的健康数据给我一些建议' },
  { icon: '🗓️', text: '总结一下我最近的工作' },
]

async function loadBoot() {
  bootLoading.value = true
  boot.value = await fetchBootstrap()
  bootLoading.value = false
}

function scrollToBottom() {
  requestAnimationFrame(() => {
    chatScroll.value?.scrollTo({ top: chatScroll.value.scrollHeight, behavior: 'smooth' })
  })
}

async function handleSend(text: string) {
  if (sending.value) return
  error.value = ''
  const now = new Date().toISOString()
  messages.value.push({ id: uid(), role: 'user', content: text, created_at: now })
  const pendingId = uid()
  messages.value.push({
    id: pendingId, role: 'assistant', content: '', created_at: now, pending: true,
  })
  sending.value = true
  scrollToBottom()
  try {
    const result = await sendChat(text, sessionId)
    const idx = messages.value.findIndex((m) => m.id === pendingId)
    if (idx >= 0) {
      messages.value[idx] = {
        ...messages.value[idx], content: result.reply, pending: false,
      }
    }
    // 可能记录了新事件，刷新侧栏
    await loadBoot()
  } catch (e) {
    const idx = messages.value.findIndex((m) => m.id === pendingId)
    if (idx >= 0) messages.value.splice(idx, 1)
    error.value = e instanceof Error ? e.message : '出了点问题，请重试'
  } finally {
    sending.value = false
    scrollToBottom()
  }
}

function handleEventSelect(event: EventItem) {
  handleSend(`回忆一下这件事：${event.title}。${event.content}`)
  showHistory.value = false
}

async function onLoginSuccess() {
  const info = await checkSession()
  username.value = info.username ?? ''
  isOwner.value = info.is_owner === true
  authed.value = true
  await loadBoot()
}

async function handleLogout() {
  await logout()
  authed.value = false
  username.value = ''
  isOwner.value = false
  messages.value = []
  boot.value = { events: [], recommendations: [], metrics: [], stats: { event_count: 0, metric_count: 0 } }
}

function flashGarminToast(text: string) {
  garminToast.value = text
  if (garminToastTimer) clearTimeout(garminToastTimer)
  garminToastTimer = setTimeout(() => { garminToast.value = '' }, 6000)
}

/** 手动触发一次佳明后台同步，轮询直到完成，然后刷新指标概览。 */
async function handleGarminSync() {
  if (garminSyncing.value) return
  garminSyncing.value = true
  try {
    await triggerGarminSync()
    // 轮询后端状态（同步在服务端后台线程执行，前台不做任何定时调度）
    for (let i = 0; i < 90; i++) {
      await new Promise((r) => setTimeout(r, 2000))
      const status = await garminSyncStatus()
      if (!status.running) {
        await loadBoot()
        flashGarminToast(status.last_error
          ? `同步完成（部分失败）：${status.last_error}`
          : status.last_summary || '佳明数据已刷新')
        return
      }
    }
    flashGarminToast('同步仍在后台进行，稍后点此查看最新数据')
  } catch (e) {
    flashGarminToast(e instanceof Error ? e.message : '触发刷新失败')
  } finally {
    garminSyncing.value = false
  }
}

onMounted(async () => {
  phoneMq = window.matchMedia('(max-width: 767px)')
  syncPhone()
  phoneMq.addEventListener('change', syncPhone)
  const info = await checkSession()
  authed.value = info.authenticated
  username.value = info.username ?? ''
  isOwner.value = info.is_owner === true
  authChecking.value = false
  if (authed.value) await loadBoot()
})

onUnmounted(() => {
  phoneMq?.removeEventListener('change', syncPhone)
  if (garminToastTimer) clearTimeout(garminToastTimer)
})
</script>

<template>
  <!-- 会话探测中 -->
  <div v-if="authChecking" class="flex h-screen items-center justify-center">
    <div class="h-8 w-8 animate-spin rounded-full border-2 border-black/10 border-t-[#007aff] dark:border-white/15 dark:border-t-[#007aff]" />
  </div>

  <!-- 未登录：登录页 -->
  <LoginView v-else-if="!authed" @success="onLoginSuccess" />

  <!-- 已登录：主界面 -->
  <div v-else class="flex h-screen flex-col overflow-hidden">
    <!-- 顶栏 -->
    <header class="glass z-20 flex h-14 shrink-0 items-center justify-between border-b border-black/5 px-4 dark:border-white/5 md:px-6">
      <div class="flex items-center gap-3">
        <button
          @click="toggleLeft"
          class="flex h-8 w-8 items-center justify-center rounded-lg hover:bg-black/5 dark:hover:bg-white/10"
          :class="!isPhone && leftPinned ? 'text-[#007aff]' : 'text-black/55 dark:text-white/60'"
          :aria-label="!isPhone && leftPinned ? '收起事件档案栏' : '常驻显示事件档案栏'"
          :title="!isPhone && leftPinned ? '收起事件档案栏' : '常驻显示事件档案栏'"
        >
          <svg viewBox="0 0 24 24" class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
            <rect x="3" y="4" width="18" height="16" rx="2" />
            <path d="M9 4v16" />
          </svg>
        </button>
        <div class="flex h-8 w-8 items-center justify-center rounded-[10px] bg-gradient-to-br from-[#007aff] to-[#5e5ce6] text-white shadow-sm">
          <svg viewBox="0 0 24 24" class="h-[19px] w-[19px]" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 3a6 6 0 0 0-6 6c0 2 .8 3.5 2 4.5V17a2 2 0 0 0 2 2h4a2 2 0 0 0 2-2v-3.5c1.2-1 2-2.5 2-4.5a6 6 0 0 0-6-6Z" /><path d="M9 21h6" />
          </svg>
        </div>
        <div>
          <h1 class="text-[15px] font-semibold leading-tight tracking-tight">个人助理</h1>
          <p class="text-[11px] leading-tight text-black/40 dark:text-white/40">随时记录，随时想起</p>
        </div>
      </div>
      <div class="flex items-center gap-2">
        <!-- 对话 / 诗词 切换 -->
        <div class="flex items-center rounded-lg bg-black/[0.04] p-0.5 dark:bg-white/[0.06]">
          <button
            @click="view = 'chat'"
            class="rounded-md px-2.5 py-1.5 text-[12px] transition-colors"
            :class="view === 'chat' ? 'bg-white text-black/80 shadow-sm dark:bg-white/10 dark:text-white/85' : 'text-black/45 dark:text-white/45'"
          >对话</button>
          <button
            @click="view = 'poetry'"
            class="rounded-md px-2.5 py-1.5 text-[12px] transition-colors"
            :class="view === 'poetry' ? 'bg-white text-black/80 shadow-sm dark:bg-white/10 dark:text-white/85' : 'text-black/45 dark:text-white/45'"
          >诗词</button>
        </div>
        <span v-if="username" class="hidden items-center gap-1 rounded-full bg-black/[0.04] px-2.5 py-1 text-[11px] font-medium text-black/55 dark:bg-white/[0.08] dark:text-white/60 sm:flex">
          {{ username }}
        </span>
        <span class="hidden items-center gap-1.5 rounded-full bg-green-500/10 px-2.5 py-1 text-[11px] font-medium text-green-600 dark:text-green-400 sm:flex">
          <span class="h-1.5 w-1.5 rounded-full bg-green-500" />
          在线
        </span>
        <button
          v-if="isOwner"
          @click="handleGarminSync"
          :disabled="garminSyncing"
          class="flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-[12px] font-medium text-black/55 hover:bg-black/5 disabled:opacity-50 dark:text-white/60 dark:hover:bg-white/10"
          aria-label="刷新佳明数据"
          title="刷新佳明数据"
        >
          <svg viewBox="0 0 24 24" class="h-4 w-4" :class="garminSyncing ? 'animate-spin' : ''" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a9 9 0 1 1-2.6-6.4" /><path d="M21 3v6h-6" /></svg>
          <span class="hidden sm:inline">{{ garminSyncing ? '同步中…' : '刷新佳明' }}</span>
        </button>
        <button
          @click="showInsights = !showInsights"
          class="flex h-8 w-8 items-center justify-center rounded-lg hover:bg-black/5 dark:hover:bg-white/10 xl:hidden"
          aria-label="推荐"
        >
          <svg viewBox="0 0 24 24" class="h-5 w-5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="3" /><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1" /></svg>
        </button>
        <button
          @click="handleLogout"
          class="flex h-8 w-8 items-center justify-center rounded-lg text-black/45 hover:bg-black/5 hover:text-black/70 dark:text-white/45 dark:hover:bg-white/10 dark:hover:text-white/70"
          aria-label="登出"
          title="登出"
        >
          <svg viewBox="0 0 24 24" class="h-[18px] w-[18px]" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" /><path d="m16 17 5-5-5-5M21 12H9" /></svg>
        </button>
      </div>
    </header>

    <!-- 佳明同步结果轻提示 -->
    <div
      v-if="garminToast"
      class="pointer-events-none fixed left-1/2 top-16 z-50 -translate-x-1/2 rounded-full bg-black/80 px-4 py-2 text-[12px] text-white shadow-lg dark:bg-white/90 dark:text-black/80"
    >{{ garminToast }}</div>

    <!-- 主体 -->
    <div class="relative flex min-h-0 flex-1">
      <!-- 左侧：事件档案（桌面按按钮常驻/收起；手机端为抽屉） -->
      <aside
        class="glass w-[290px] shrink-0 border-r border-black/5 p-4 dark:border-white/5"
        :class="isPhone
          ? ['absolute inset-y-0 left-0 z-30 w-[300px] transition-transform', showHistory ? 'translate-x-0' : '-translate-x-full']
          : [leftPinned ? 'relative' : 'hidden']"
      >
        <HistoryPanel :events="boot.events" :loading="bootLoading" @select="handleEventSelect" @changed="loadBoot" />
      </aside>

      <!-- 中间：对话 -->
      <main v-show="view === 'chat'" class="flex min-w-0 flex-1 flex-col">
        <div ref="chatScroll" class="min-h-0 flex-1 overflow-y-auto px-4 py-6 md:px-8">
          <div class="mx-auto max-w-[760px]">
            <!-- 欢迎态 -->
            <div v-if="messages.length === 0" class="fade-up flex min-h-[60vh] flex-col items-center justify-center pb-8 text-center">
              <div class="mb-5 flex h-16 w-16 items-center justify-center rounded-[22px] bg-gradient-to-br from-[#007aff] to-[#5e5ce6] text-white shadow-lg shadow-blue-500/20">
                <svg viewBox="0 0 24 24" class="h-9 w-9" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
                  <path d="M12 3a6 6 0 0 0-6 6c0 2 .8 3.5 2 4.5V17a2 2 0 0 0 2 2h4a2 2 0 0 0 2-2v-3.5c1.2-1 2-2.5 2-4.5a6 6 0 0 0-6-6Z" /><path d="M9 21h6" />
                </svg>
              </div>
              <h2 class="text-[30px] font-semibold tracking-tight md:text-[34px]">{{ greeting() }}，我是你的助理</h2>
              <p class="mt-2 text-[15px] text-black/45 dark:text-white/45">记下每一件小事，也需要时帮你找到它们</p>

              <div class="mt-8 grid w-full max-w-[560px] grid-cols-1 gap-2 sm:grid-cols-2">
                <button
                  v-for="s in suggestions"
                  :key="s.text"
                  @click="handleSend(s.text)"
                  class="group flex items-center gap-3 rounded-2xl border border-black/5 bg-white/50 px-3.5 py-3 text-left text-[13px] transition-all hover:-translate-y-0.5 hover:border-black/10 hover:bg-white/80 hover:shadow-md dark:border-white/5 dark:bg-white/[0.03] dark:hover:bg-white/[0.07]"
                >
                  <span class="text-lg">{{ s.icon }}</span>
                  <span class="flex-1 text-black/65 dark:text-white/65">{{ s.text }}</span>
                  <svg viewBox="0 0 24 24" class="h-3.5 w-3.5 text-black/20 transition-transform group-hover:translate-x-0.5 dark:text-white/20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="m9 6 6 6-6 6" /></svg>
                </button>
              </div>
            </div>

            <!-- 对话消息 -->
            <div v-else class="space-y-6 pb-4">
              <MessageItem v-for="m in messages" :key="m.id" :message="m" />
            </div>
          </div>
        </div>

        <!-- 输入区 -->
        <div class="shrink-0 px-4 pb-5 pt-2 md:px-8">
          <div class="mx-auto max-w-[760px]">
            <p v-if="error" class="mb-2 flex items-center gap-1.5 px-2 text-[12px] text-red-500">
              <svg viewBox="0 0 24 24" class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16h.01" stroke-linecap="round" /></svg>
              {{ error }}
            </p>
            <ComposerBox :loading="sending" @send="handleSend" />
            <p class="mt-2 text-center text-[10px] text-black/25 dark:text-white/25">回复由 AI 生成，重要信息请核对</p>
          </div>
        </div>
      </main>

      <!-- 中间：诗词 -->
      <main v-show="view === 'poetry'" class="flex min-w-0 flex-1 flex-col">
        <PoetryView />
      </main>

      <!-- 右侧：推荐 -->
      <aside
        class="glass w-[300px] shrink-0 border-l border-black/5 p-4 dark:border-white/5 max-xl:absolute max-xl:inset-y-0 max-xl:right-0 max-xl:z-30 max-xl:w-[300px] max-xl:transition-transform"
        :class="showInsights ? 'max-xl:translate-x-0' : 'max-xl:translate-x-full'"
      >
        <InsightsPanel :recommendations="boot.recommendations" :metrics="boot.metrics" :loading="bootLoading" />
      </aside>

      <!-- 移动端遮罩 -->
      <div
        v-if="showHistory || showInsights"
        @click="showHistory = false; showInsights = false"
        class="absolute inset-0 z-20 bg-black/20 backdrop-blur-sm xl:hidden"
      />
    </div>
  </div>
</template>
