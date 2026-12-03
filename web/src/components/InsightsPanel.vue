<script setup lang="ts">
import type { MetricSummary, Recommendation } from '../types'

defineProps<{
  recommendations: Recommendation[]
  metrics: MetricSummary[]
  loading?: boolean
}>()

const toneClass: Record<string, string> = {
  blue: 'from-blue-500/15 to-blue-500/5 text-blue-600 dark:text-blue-400',
  green: 'from-green-500/15 to-green-500/5 text-green-600 dark:text-green-400',
  orange: 'from-orange-500/15 to-orange-500/5 text-orange-600 dark:text-orange-400',
  purple: 'from-purple-500/15 to-purple-500/5 text-purple-600 dark:text-purple-400',
  pink: 'from-pink-500/15 to-pink-500/5 text-pink-600 dark:text-pink-400',
}

const iconPaths: Record<string, string> = {
  moon: 'M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z',
  heart: 'M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8l1 1.1L12 21l7.8-7.5 1-1.1a5.5 5.5 0 0 0 0-7.8Z',
  sparkles: 'M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3Z',
  activity: 'M3 12h4l3 8 4-16 3 8h4',
  bolt: 'M13 2 4 14h7l-1 8 9-12h-7l1-8Z',
  leaf: 'M11 20A7 7 0 0 1 4 13c0-6 8-10 16-10 0 8-4 16-10 16Z',
}
</script>

<template>
  <section class="flex h-full flex-col">
    <header class="mb-4 flex items-center gap-2 px-1">
      <span class="flex h-7 w-7 items-center justify-center rounded-lg bg-black/5 dark:bg-white/10">
        <svg viewBox="0 0 24 24" class="h-4 w-4 text-black/60 dark:text-white/60" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M12 3v2M12 19v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M3 12h2M19 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4" />
          <circle cx="12" cy="12" r="4" />
        </svg>
      </span>
      <h2 class="text-[15px] font-semibold tracking-tight">为你推荐</h2>
    </header>

    <!-- 今日指标概览 -->
    <div v-if="metrics.length" class="mb-5 grid grid-cols-3 gap-2">
      <div
        v-for="m in metrics"
        :key="m.kind"
        class="rounded-2xl bg-white/50 p-2.5 text-center transition-transform hover:-translate-y-0.5 dark:bg-white/[0.04]"
      >
        <p class="text-[10px] text-black/40 dark:text-white/40">{{ m.label }}</p>
        <p class="mt-1 text-[15px] font-semibold tabular-nums tracking-tight">{{ m.value }}<span class="ml-0.5 text-[10px] font-normal text-black/40 dark:text-white/40">{{ m.unit }}</span></p>
        <p class="mt-0.5 text-[9px] text-black/25 dark:text-white/25">{{ m.date }}</p>
      </div>
    </div>

    <div class="min-h-0 flex-1 space-y-3 overflow-y-auto pr-1">
      <div v-if="loading" class="space-y-3">
        <div v-for="i in 3" :key="i" class="h-24 animate-pulse rounded-2xl bg-black/5 dark:bg-white/5" />
      </div>

      <article
        v-for="r in recommendations"
        :key="r.id"
        class="rounded-2xl border border-white/60 bg-white/60 p-3.5 transition-all hover:-translate-y-0.5 hover:shadow-md dark:border-white/10 dark:bg-white/[0.04]"
      >
        <div class="flex items-start gap-3">
          <span
            class="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br"
            :class="toneClass[r.tone] || toneClass.blue"
          >
            <svg viewBox="0 0 24 24" class="h-[18px] w-[18px]" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
              <path :d="iconPaths[r.icon] || iconPaths.sparkles" />
            </svg>
          </span>
          <div class="min-w-0">
            <h3 class="text-[13px] font-semibold text-black/85 dark:text-white/85">{{ r.title }}</h3>
            <p class="mt-1 text-[12px] leading-relaxed text-black/55 dark:text-white/55">{{ r.text }}</p>
            <p class="mt-2 text-[10px] text-black/30 dark:text-white/30">来自 {{ r.source }}</p>
          </div>
        </div>
      </article>

      <div v-if="!loading && recommendations.length === 0" class="px-2 py-8 text-center text-[12px] text-black/35 dark:text-white/35">
        暂无推荐
      </div>
    </div>
  </section>
</template>
