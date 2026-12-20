<script setup lang="ts">
import { onMounted, ref } from 'vue'
import {
  poetryDaily, poetryFavorites, poetryFeihualing, poetryFavorite,
  poetryMeta, poetrySearch, poetryUnfavorite,
} from '../api'
import type { FeihuaLine, Poem, PoetryMeta } from '../types'

const tab = ref<'daily' | 'search' | 'feihua' | 'favs'>('daily')
const daily = ref<Poem | null>(null)
const meta = ref<PoetryMeta>({ authors: [], dynasties: [], total: 0 })
const loading = ref(false)
const error = ref('')

// 检索
const q = ref('')
const author = ref('')
const dynasty = ref('')
const results = ref<Poem[]>([])

// 飞花令
const feiChar = ref('')
const feiResults = ref<FeihuaLine[]>([])

// 收藏
const favorites = ref<Poem[]>([])

// 详情展开
const expanded = ref<string | null>(null)

onMounted(async () => {
  loading.value = true
  try {
    const [d, m] = await Promise.all([poetryDaily(), poetryMeta()])
    daily.value = d
    meta.value = m
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
})

async function doSearch() {
  if (!q.value && !author.value && !dynasty.value) return
  loading.value = true
  error.value = ''
  try {
    results.value = await poetrySearch(q.value, author.value, dynasty.value)
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
}

async function doFeihua() {
  const ch = feiChar.value.trim().slice(0, 1)
  if (!ch) return
  loading.value = true
  error.value = ''
  try {
    feiResults.value = await poetryFeihualing(ch)
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
}

async function loadFavorites() {
  loading.value = true
  error.value = ''
  try {
    favorites.value = await poetryFavorites()
  } catch (e) {
    error.value = (e as Error).message
  } finally {
    loading.value = false
  }
}

function switchTab(t: typeof tab.value) {
  tab.value = t
  error.value = ''
  if (t === 'favs') loadFavorites()
}

async function toggleFav(poem: Poem) {
  try {
    if (poem.favorited) {
      await poetryUnfavorite(poem.id)
      poem.favorited = false
      if (tab.value === 'favs') favorites.value = favorites.value.filter(p => p.id !== poem.id)
    } else {
      await poetryFavorite(poem.id)
      poem.favorited = true
    }
  } catch (e) {
    error.value = (e as Error).message
  }
}

function toggleDetail(id: string) {
  expanded.value = expanded.value === id ? null : id
}
</script>

<template>
  <div class="flex h-full flex-col">
    <!-- 标签栏 -->
    <div class="shrink-0 border-b border-black/5 px-4 dark:border-white/5 md:px-8">
      <div class="mx-auto flex max-w-[760px] gap-1">
        <button
          v-for="t in ([
            { key: 'daily', label: '每日一首' },
            { key: 'search', label: '检索' },
            { key: 'feihua', label: '飞花令' },
            { key: 'favs', label: '收藏' },
          ] as const)"
          :key="t.key"
          @click="switchTab(t.key)"
          class="relative px-3 py-3 text-[13px] transition-colors"
          :class="tab === t.key ? 'font-medium text-[#007aff]' : 'text-black/45 hover:text-black/70 dark:text-white/45 dark:hover:text-white/70'"
        >
          {{ t.label }}
          <span v-if="tab === t.key" class="absolute inset-x-2 bottom-0 h-0.5 rounded-full bg-[#007aff]" />
        </button>
      </div>
    </div>

    <!-- 内容区 -->
    <div class="min-h-0 flex-1 overflow-y-auto px-4 py-6 md:px-8">
      <div class="mx-auto max-w-[760px]">
        <p v-if="error" class="mb-4 rounded-xl bg-red-500/10 px-3 py-2 text-[12px] text-red-500">{{ error }}</p>

        <!-- 每日一首 -->
        <div v-if="tab === 'daily'">
          <div v-if="loading && !daily" class="py-20 text-center text-[13px] text-black/40">加载中…</div>
          <article v-else-if="daily" class="rounded-2xl border border-black/5 bg-white/60 p-6 shadow-sm dark:border-white/5 dark:bg-white/[0.03] md:p-8">
            <div class="mb-4 flex items-start justify-between">
              <div>
                <span class="rounded-full bg-blue-500/10 px-2.5 py-1 text-[11px] font-medium text-[#007aff]">今日诗词</span>
                <h2 class="mt-3 text-[24px] font-semibold tracking-tight md:text-[28px]">{{ daily.title }}</h2>
                <p class="mt-1 text-[13px] text-black/45 dark:text-white/45">{{ daily.dynasty }} · {{ daily.author }}</p>
              </div>
              <button
                @click="toggleFav(daily)"
                class="flex h-9 w-9 shrink-0 items-center justify-center rounded-full transition-colors"
                :class="daily.favorited ? 'bg-amber-400/15 text-amber-500' : 'bg-black/5 text-black/35 hover:bg-black/10 dark:bg-white/10 dark:text-white/50'"
                :title="daily.favorited ? '取消收藏' : '收藏'"
              >
                <svg viewBox="0 0 24 24" class="h-5 w-5" :fill="daily.favorited ? 'currentColor' : 'none'" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2L12 17.8 6.4 20.2l1.1-6.2L3 9.6l6.2-.9L12 3Z" /></svg>
              </button>
            </div>
            <p class="whitespace-pre-line text-[17px] leading-[2] text-black/80 dark:text-white/80 md:text-[19px]">{{ daily.content }}</p>
            <div class="mt-5 flex flex-wrap gap-1.5">
              <span v-for="tag in daily.tags" :key="tag" class="rounded-full bg-black/[0.04] px-2.5 py-1 text-[11px] text-black/50 dark:bg-white/[0.06] dark:text-white/50">{{ tag }}</span>
            </div>
            <div class="mt-6 border-t border-black/5 pt-5 dark:border-white/5">
              <button @click="toggleDetail(daily.id)" class="flex w-full items-center justify-between text-[13px] font-medium text-[#007aff]">
                <span>译文与赏析</span>
                <svg viewBox="0 0 24 24" class="h-4 w-4 transition-transform" :class="expanded === daily.id ? 'rotate-180' : ''" fill="none" stroke="currentColor" stroke-width="2"><path d="m6 9 6 6 6-6" /></svg>
              </button>
              <div v-if="expanded === daily.id" class="mt-3 space-y-3 text-[13px] leading-relaxed text-black/60 dark:text-white/60">
                <p><span class="font-medium text-black/75 dark:text-white/75">译文：</span>{{ daily.translation }}</p>
                <p><span class="font-medium text-black/75 dark:text-white/75">赏析：</span>{{ daily.appreciation }}</p>
              </div>
            </div>
          </article>
          <p class="mt-4 text-center text-[11px] text-black/30 dark:text-white/30">每天自动换一首 · 库内共 {{ meta.total }} 首</p>
        </div>

        <!-- 检索 -->
        <div v-else-if="tab === 'search'">
          <div class="rounded-2xl border border-black/5 bg-white/60 p-4 dark:border-white/5 dark:bg-white/[0.03]">
            <div class="flex flex-col gap-2 sm:flex-row">
              <input v-model="q" @keyup.enter="doSearch" placeholder="关键词，如「明月」「思乡」" class="min-w-0 flex-1 rounded-xl border border-black/10 bg-white/80 px-3.5 py-2.5 text-[13px] outline-none focus:border-[#007aff] dark:border-white/10 dark:bg-white/5" />
              <select v-model="author" class="rounded-xl border border-black/10 bg-white/80 px-3 py-2.5 text-[13px] outline-none dark:border-white/10 dark:bg-white/5 dark:text-white">
                <option value="">全部作者</option>
                <option v-for="a in meta.authors" :key="a" :value="a">{{ a }}</option>
              </select>
              <select v-model="dynasty" class="rounded-xl border border-black/10 bg-white/80 px-3 py-2.5 text-[13px] outline-none dark:border-white/10 dark:bg-white/5 dark:text-white">
                <option value="">全部朝代</option>
                <option v-for="d in meta.dynasties" :key="d" :value="d">{{ d }}</option>
              </select>
              <button @click="doSearch" :disabled="loading" class="rounded-xl bg-[#007aff] px-5 py-2.5 text-[13px] font-medium text-white disabled:opacity-50">搜索</button>
            </div>
          </div>
          <div class="mt-5 space-y-3">
            <article v-for="p in results" :key="p.id" class="rounded-2xl border border-black/5 bg-white/60 p-4 dark:border-white/5 dark:bg-white/[0.03]">
              <div class="flex items-start justify-between gap-3">
                <div class="min-w-0">
                  <h3 class="text-[15px] font-semibold">{{ p.title }}</h3>
                  <p class="mt-0.5 text-[11px] text-black/40 dark:text-white/40">{{ p.dynasty }} · {{ p.author }}</p>
                </div>
                <button @click="toggleFav(p)" class="shrink-0 text-lg" :class="p.favorited ? 'text-amber-500' : 'text-black/25 dark:text-white/30'">{{ p.favorited ? '★' : '☆' }}</button>
              </div>
              <p class="mt-2 whitespace-pre-line text-[13px] leading-relaxed text-black/70 dark:text-white/70">{{ p.content }}</p>
            </article>
            <p v-if="results.length === 0 && !loading" class="py-10 text-center text-[13px] text-black/40">换个条件试试，或点搜索查看全部</p>
          </div>
        </div>

        <!-- 飞花令 -->
        <div v-else-if="tab === 'feihua'">
          <div class="rounded-2xl border border-black/5 bg-white/60 p-5 text-center dark:border-white/5 dark:bg-white/[0.03]">
            <p class="text-[13px] text-black/50 dark:text-white/50">输入一个字，找出所有含这个字的诗句</p>
            <div class="mt-3 flex justify-center gap-2">
              <input v-model="feiChar" @keyup.enter="doFeihua" maxlength="1" placeholder="如：月" class="w-20 rounded-xl border border-black/10 bg-white/80 px-3 py-2.5 text-center text-[18px] outline-none focus:border-[#007aff] dark:border-white/10 dark:bg-white/5" />
              <button @click="doFeihua" :disabled="loading" class="rounded-xl bg-[#007aff] px-5 py-2.5 text-[13px] font-medium text-white disabled:opacity-50">开局</button>
            </div>
            <p class="mt-2 text-[11px] text-black/30">试试「月」「花」「春」「山」</p>
          </div>
          <div class="mt-5 space-y-3">
            <div v-for="item in feiResults" :key="item.id" class="rounded-2xl border border-black/5 bg-white/60 p-4 dark:border-white/5 dark:bg-white/[0.03]">
              <p class="text-[11px] text-black/40 dark:text-white/40">{{ item.title }} · {{ item.author }}</p>
              <p v-for="(line, i) in item.lines" :key="i" class="mt-1.5 text-[14px] leading-relaxed text-black/75 dark:text-white/75">{{ line }}</p>
            </div>
            <p v-if="feiChar && feiResults.length === 0 && !loading" class="py-10 text-center text-[13px] text-black/40">没有找到含「{{ feiChar }}」的诗句</p>
          </div>
        </div>

        <!-- 收藏 -->
        <div v-else-if="tab === 'favs'">
          <div v-if="loading" class="py-20 text-center text-[13px] text-black/40">加载中…</div>
          <template v-else>
            <p class="mb-4 text-[12px] text-black/40 dark:text-white/40">已收藏 {{ favorites.length }} 首</p>
            <div class="space-y-3">
              <article v-for="p in favorites" :key="p.id" class="rounded-2xl border border-black/5 bg-white/60 p-4 dark:border-white/5 dark:bg-white/[0.03]">
                <div class="flex items-start justify-between gap-3">
                  <div class="min-w-0">
                    <h3 class="text-[15px] font-semibold">{{ p.title }}</h3>
                    <p class="mt-0.5 text-[11px] text-black/40 dark:text-white/40">{{ p.dynasty }} · {{ p.author }}</p>
                  </div>
                  <button @click="toggleFav(p)" class="shrink-0 text-lg text-amber-500" title="取消收藏">★</button>
                </div>
                <p class="mt-2 whitespace-pre-line text-[13px] leading-relaxed text-black/70 dark:text-white/70">{{ p.content }}</p>
              </article>
              <p v-if="favorites.length === 0" class="py-16 text-center text-[13px] text-black/40">还没有收藏，遇到喜欢的点个星标吧</p>
            </div>
          </template>
        </div>
      </div>
    </div>
  </div>
</template>
