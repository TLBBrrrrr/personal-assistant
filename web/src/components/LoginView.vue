<script setup lang="ts">
import { ref } from 'vue'
import { login, register } from '../api'

const emit = defineEmits<{ success: [] }>()

const mode = ref<'login' | 'register'>('login')
const username = ref('')
const password = ref('')
const loading = ref(false)
const error = ref('')

function switchMode(m: 'login' | 'register') {
  mode.value = m
  error.value = ''
}

async function submit() {
  if (loading.value || !username.value.trim() || !password.value) return
  if (mode.value === 'register' && password.value.length < 6) {
    error.value = '密码至少 6 位'
    return
  }
  loading.value = true
  error.value = ''
  try {
    if (mode.value === 'register') {
      await register(username.value.trim(), password.value)
    } else {
      await login(username.value.trim(), password.value)
    }
    emit('success')
  } catch (e) {
    error.value = e instanceof Error ? e.message : (mode.value === 'register' ? '注册失败' : '登录失败')
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="flex h-screen items-center justify-center px-4">
    <div class="glass fade-up w-full max-w-[380px] rounded-[28px] p-8 shadow-xl shadow-black/5">
      <!-- 图标 -->
      <div class="mb-6 flex justify-center">
        <div class="flex h-16 w-16 items-center justify-center rounded-[22px] bg-gradient-to-br from-[#007aff] to-[#5e5ce6] text-white shadow-lg shadow-blue-500/20">
          <svg viewBox="0 0 24 24" class="h-9 w-9" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">
            <path d="M12 3a6 6 0 0 0-6 6c0 2 .8 3.5 2 4.5V17a2 2 0 0 0 2 2h4a2 2 0 0 0 2-2v-3.5c1.2-1 2-2.5 2-4.5a6 6 0 0 0-6-6Z" /><path d="M9 21h6" />
          </svg>
        </div>
      </div>

      <h1 class="text-center text-[24px] font-semibold tracking-tight">个人助理</h1>
      <p class="mt-1.5 text-center text-[13px] text-black/45 dark:text-white/45">登录后开始记录与对话，每人数据独立</p>

      <!-- 登录 / 注册 切换 -->
      <div class="mt-6 flex items-center rounded-xl bg-black/[0.04] p-1 dark:bg-white/[0.06]">
        <button
          type="button"
          @click="switchMode('login')"
          class="flex-1 rounded-lg py-2 text-[13px] font-medium transition-colors"
          :class="mode === 'login' ? 'bg-white text-black/85 shadow-sm dark:bg-white/15 dark:text-white/90' : 'text-black/45 dark:text-white/45'"
        >登录</button>
        <button
          type="button"
          @click="switchMode('register')"
          class="flex-1 rounded-lg py-2 text-[13px] font-medium transition-colors"
          :class="mode === 'register' ? 'bg-white text-black/85 shadow-sm dark:bg-white/15 dark:text-white/90' : 'text-black/45 dark:text-white/45'"
        >注册</button>
      </div>

      <form class="mt-5 space-y-3" @submit.prevent="submit">
        <div>
          <label class="mb-1.5 block px-1 text-[12px] font-medium text-black/55 dark:text-white/55">账号</label>
          <input
            v-model="username"
            type="text"
            autocomplete="username"
            placeholder="账号"
            class="w-full rounded-xl border border-black/10 bg-white/70 px-4 py-3 text-[15px] outline-none transition-colors placeholder:text-black/30 focus:border-[#007aff] focus:ring-4 focus:ring-[#007aff]/10 dark:border-white/10 dark:bg-white/[0.06] dark:placeholder:text-white/30"
          />
        </div>
        <div>
          <label class="mb-1.5 block px-1 text-[12px] font-medium text-black/55 dark:text-white/55">密码</label>
          <input
            v-model="password"
            type="password"
            autocomplete="current-password"
            placeholder="密码"
            class="w-full rounded-xl border border-black/10 bg-white/70 px-4 py-3 text-[15px] outline-none transition-colors placeholder:text-black/30 focus:border-[#007aff] focus:ring-4 focus:ring-[#007aff]/10 dark:border-white/10 dark:bg-white/[0.06] dark:placeholder:text-white/30"
          />
        </div>

        <p v-if="error" class="flex items-center gap-1.5 px-1 text-[12px] text-red-500">
          <svg viewBox="0 0 24 24" class="h-3.5 w-3.5 shrink-0" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9" /><path d="M12 8v5M12 16h.01" stroke-linecap="round" /></svg>
          {{ error }}
        </p>

        <button
          type="submit"
          :disabled="loading"
          class="mt-2 flex w-full items-center justify-center gap-2 rounded-xl bg-[#007aff] py-3 text-[15px] font-medium text-white shadow-sm transition-all hover:bg-[#0067db] active:scale-[0.99] disabled:opacity-60"
        >
          <svg v-if="loading" viewBox="0 0 24 24" class="h-4 w-4 animate-spin" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M12 3a9 9 0 1 0 9 9" /></svg>
          {{ loading ? (mode === 'register' ? '注册中…' : '登录中…') : (mode === 'register' ? '注册并进入' : '登录') }}
        </button>
      </form>
    </div>
  </div>
</template>
