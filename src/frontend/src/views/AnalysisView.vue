<script setup lang="ts">
import '../workbench.css'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useWorkspaceStore } from '../stores/workspace'
import LazyPanel from '../components/LazyPanel.vue'
import { number, reasonName, time } from '../components/format'
import { exactScore } from '../components/chart-tooltip'
const props = defineProps<{ focusTimestamp?: string; focusRunId?: string }>()
const store = useWorkspaceStore()
const loadReplayChart = () => import('../components/ReplayChart.vue')
const start = ref(store.query.start ?? ''), end = ref(store.query.end ?? ''), budget = ref(300), featureFilter = ref(''), featurePage = ref(1)
const pageSize = ref(store.query.page_size ?? 100)
const missed = computed(() => store.evaluation?.intervals.filter(x => x.kind === 'missed_attack') ?? [])
const falsePositives = computed(() => store.evaluation?.intervals.filter(x => x.kind === 'false_positive') ?? [])
const features = computed(() => (store.minute?.feature_names.map((name, i) => ({ name, i })) ?? []).filter(x => x.name.includes(featureFilter.value)))
const featureRows = computed(() => features.value.slice((featurePage.value - 1) * 20, featurePage.value * 20))
const minutePanel = ref<HTMLElement>()
const selectedIndex = computed(() => store.series?.items.findIndex(x => x.timestamp === store.minute?.point.timestamp) ?? -1)
const selectedState = computed(() => {
  const point = store.minute?.point
  if (!point) return ''
  return !point.valid ? reasonName[point.invalid_reason ?? ''] ?? '不可评分' : point.alarm === null ? '未提供' : point.alarm ? '报警' : '未报警'
})
let focusVersion = 0
const focusNotice = ref('')
onBeforeUnmount(() => { focusVersion++ })
watch(() => store.loading, loading => { if (loading) focusVersion++ }, { flush: 'sync' })
async function focusMinute(timestamp: string) {
  const runId = store.activeRun?.run_id
  focusNotice.value = ''
  const version = ++focusVersion
  await store.selectMinute(timestamp); await nextTick()
  if (version !== focusVersion || store.activeRun?.run_id !== runId || store.minute?.run_id !== runId || store.minute?.point.timestamp !== timestamp) return
  minutePanel.value?.scrollIntoView?.({ block: 'start', behavior: 'auto' })
  minutePanel.value?.focus({ preventScroll: true })
}
function requestedFocus() {
  if (!props.focusTimestamp) return
  if (!props.focusRunId || props.focusRunId !== store.activeRun?.run_id) { focusNotice.value = '任务已切换，未打开此前任务的分钟。'; return }
  void focusMinute(props.focusTimestamp)
}
onMounted(requestedFocus)
watch(() => [props.focusTimestamp, props.focusRunId], requestedFocus)
watch(() => store.activeRun?.run_id, id => { focusVersion++; if (props.focusTimestamp && id !== props.focusRunId) focusNotice.value = '任务已切换，未打开此前任务的分钟。' })
function stepMinute(delta: number) {
  if (selectedIndex.value < 0) return
  const point = store.series?.items[selectedIndex.value + delta]
  if (point) void focusMinute(point.timestamp)
}
async function openExample() {
  start.value = ''; end.value = ''; pageSize.value = 100
  await store.openExample()
}
const apply = () => { store.query = { page: 1, page_size: pageSize.value, start: start.value || undefined, end: end.value || undefined }; store.alarmPage = 1; void store.loadResults() }
const firstPage = () => { store.query.page = 1; store.alarmPage = 1; void store.loadResults() }
const resetRange = () => { start.value = ''; end.value = ''; apply() }
const page = (delta: number) => { store.query.page = (store.query.page ?? 1) + delta; void store.loadResults() }
const alarmPage = (delta: number) => { store.alarmPage += delta; void store.loadResults() }
defineEmits<{ navigate: [page: 'tasks'] }>()
</script>
<template>
  <p v-if="focusNotice" class="hint" role="status">{{ focusNotice }}</p>
  <div class="section-heading analysis-shortcuts"><div class="button-row"><button class="secondary" :disabled="store.loading || !store.alarms?.items.length" @click="focusMinute(store.alarms!.items[0]!.timestamp)"><span class="dot coral"></span>报警分钟</button><button class="secondary" :disabled="store.loading || !missed.length" @click="focusMinute(missed[0]!.start)"><span class="dot gold"></span>未报警片段</button></div><button v-if="store.mode === 'mock'" class="text-button" @click="openExample">四分钟样例 ↗</button></div>
  <div v-if="!store.activeRun || store.activeRun.status !== 'succeeded'" class="panel empty"><div class="empty-symbol">⌁</div><h3>还没有可查看的结果</h3><p>{{ store.mode === 'mock' ? '请先完成检测任务，或载入合成样例。' : '请到检测任务页创建任务，或按编号查询已完成任务。' }}</p><button @click="$emit('navigate', 'tasks')">进入检测任务 →</button></div>
  <template v-else>
    <article class="panel range-panel"><form class="range-form" @submit.prevent="apply"><label>起点 UTC（包含）<input v-model="start" placeholder="2026-01-01T00:00:00Z" aria-label="起点 UTC"></label><label>终点 UTC（不包含）<input v-model="end" placeholder="2026-01-01T00:04:00Z" aria-label="终点 UTC"></label><label class="small-control">每页分钟<select v-model="pageSize"><option :value="100">100</option><option :value="500">500</option><option :value="1000">1000</option></select></label><button :disabled="store.loading">应用范围</button></form><p class="hint">范围仅影响曲线、分钟表与报警列表；评价及片段使用完整任务。</p></article>
    <div v-if="store.loading" class="loading" role="status">正在读取结果…</div>
    <article class="panel chart-panel"><div class="panel-heading"><div><h3>流量与异常分数</h3><p class="hint">{{ store.series?.total ?? '—' }} 条范围内记录 · 第 {{ store.series?.page ?? 1 }} 页 · 缺失值保留断点</p></div><label class="sample-control">图表密度<select v-model="budget"><option :value="300">标准</option><option :value="1000">详细</option></select></label></div><LazyPanel v-if="store.series?.items.length" :loader="loadReplayChart" label="分析曲线" kind="chart" :points="store.series.items" :budget="budget" :synthetic="store.activeRun.evidence_kind === 'SYNTHETIC_ONLY'" :run-id="store.activeRun.run_id" @select="focusMinute"/><div v-else class="empty chart-result-state" role="status"><strong>{{ store.loading ? '正在读取结果…' : !store.series ? '结果尚未读取' : store.series.total ? '当前页没有分钟记录' : '当前范围没有分钟记录' }}</strong><template v-if="!store.loading"><p>{{ !store.series ? '保留当前任务与范围，可重新读取。' : store.series.total ? '范围内仍有记录，可返回第一页查看。' : '调整上方 UTC 范围，或清除范围查看任务记录。' }}</p><button v-if="!store.series" class="secondary" @click="store.loadResults">重新读取</button><button v-else-if="store.series.total" class="secondary" @click="firstPage">返回第一页</button><button v-else class="secondary" @click="resetRange">清除时间范围</button></template></div><p class="hint">点按仅预览；详情使用预览按钮或分钟记录。</p>
    <div class="table-scroll" tabindex="0" role="region" aria-label="分钟记录表，可横向滚动"><table><thead><tr><th>分钟 · UTC</th><th>流记录数</th><th>异常分数</th><th>阈值</th><th>检测状态</th><th>查看</th></tr></thead><tbody><tr v-for="point in store.series?.items" :key="point.timestamp"><td class="mono">{{ time(point.timestamp) }}</td><td>{{ number(point.flow_count) }}</td><td>{{ exactScore(point.score) }}</td><td>{{ exactScore(point.threshold) }}</td><td><span class="badge" :class="!point.valid || point.alarm === null ? 'queued' : point.alarm ? 'failed' : 'succeeded'">{{ !point.valid ? reasonName[point.invalid_reason ?? ''] : point.alarm === null ? '未提供' : point.alarm ? '报警' : '未报警' }}</span></td><td><button class="text-button" @click="focusMinute(point.timestamp)">详情 ↗</button></td></tr></tbody></table></div><div class="pagination"><button class="secondary" :disabled="store.loading || (store.series?.page ?? 1) <= 1" @click="page(-1)">上一页</button><span>当前页 {{ store.series?.items.length ?? '—' }} 条 / 范围内 {{ store.series?.total ?? '—' }} 条</span><button class="secondary" :disabled="store.loading || !store.series || store.series.page * store.series.page_size >= store.series.total" @click="page(1)">下一页</button></div></article>
    <div class="analysis-grid"><article class="panel"><div class="panel-heading"><h3><span class="dot coral"></span>报警记录</h3><span class="count">{{ store.alarms?.total ?? '—' }}</span></div><div v-if="!store.alarms" class="empty compact">{{ store.loading ? '正在读取报警…' : '报警结果尚未读取' }}</div><div v-else-if="!store.alarms.items.length" class="empty compact"><template v-if="store.alarms.total"><strong>当前报警页为空</strong><p>范围内仍有 {{ store.alarms.total }} 条报警。</p><button class="secondary" :disabled="store.loading" @click="store.alarmPage = 1; store.loadResults()">返回报警第一页</button></template><template v-else>没有报警记录</template></div><button v-for="point in store.alarms?.items" class="interval-row" @click="focusMinute(point.timestamp)"><span>{{ time(point.timestamp) }}<small>分数 {{ exactScore(point.score) }} · 阈值 {{ exactScore(point.threshold) }}</small></span><span>↗</span></button><div class="pagination"><button class="text-button" :disabled="store.alarmPage <= 1 || store.loading" @click="alarmPage(-1)">上一页</button><span>第 {{ store.alarmPage }} 页</span><button class="text-button" :disabled="store.loading || !store.alarms || store.alarms.page * store.alarms.page_size >= store.alarms.total" @click="alarmPage(1)">下一页</button></div></article>
    <article class="panel missed-panel"><div class="panel-heading"><h3><span class="dot gold"></span>未报警攻击片段</h3><span class="tag">原始标签 · 事后核查</span></div><p class="hint">完全未报警的原始攻击片段 · 片段长度不等于 FN。</p><details class="boundary-details"><summary>片段口径与不可评分分钟</summary><p class="hint">根据原始攻击标签划分连续片段；整个攻击片段没有有效报警时列出，包括整段不可评分的情况。范围为 [起点，终点)。</p><p class="hint">片段可能包含历史预热等不可评分分钟。片段长度不等于漏报数（FN）或可评价攻击分钟数；部分命中不会把其余分钟改判为命中。</p></details><div v-if="!missed.length" class="empty compact"><template v-if="!store.evaluation">完整评价尚未读取</template><template v-else-if="store.evaluation.available">评价未列出此类攻击片段</template><template v-else><strong>无法核查攻击片段</strong><p>{{ store.evaluation.reason === 'No labels' ? '标签缺失 · ' : '' }}{{ store.evaluation.reason ?? '未提供不可评价原因' }}</p><p v-if="store.evaluation.background_only_minutes">仅背景标签分钟：{{ store.evaluation.background_only_minutes }}</p></template></div><button v-for="interval in missed" data-test="missed-attack" class="interval-row" @click="focusMinute(interval.start)"><span>{{ time(interval.start) }}<small>至 {{ time(interval.end) }} · {{ interval.minute_count }} 分钟</small></span><span>定位 ↗</span></button><details v-if="falsePositives.length"><summary>误报片段 · {{ falsePositives.length }}</summary><button v-for="interval in falsePositives" class="interval-row" @click="focusMinute(interval.start)"><span>{{ time(interval.start) }}<small>{{ interval.minute_count }} 分钟</small></span>↗</button></details></article></div>
    <article ref="minutePanel" class="panel minute-panel" tabindex="-1" aria-label="所选分钟详情" @keydown.left.self.prevent="stepMinute(-1)" @keydown.right.self.prevent="stepMinute(1)"><div class="panel-heading"><div><h3>分钟特征与解释通道</h3><p class="hint">{{ store.minute ? time(store.minute.point.timestamp) : '选择曲线、分钟记录或评价片段查看' }}</p></div><span v-if="store.minute?.labels" class="tag">事后标签 {{ Object.entries(store.minute.labels).filter(([, value]) => value > 0).map(([name]) => name).join(' / ') || '八标签均零 · 正常候选' }}</span></div><template v-if="store.minute"><div class="minute-nav"><span>{{ selectedIndex >= 0 ? `当前页第 ${selectedIndex + 1} / ${store.series?.items.length} 条` : '所选分钟不在当前结果页' }}</span><div class="button-row"><button class="secondary" :disabled="selectedIndex <= 0" @click="stepMinute(-1)">上一条记录</button><button class="secondary" :disabled="selectedIndex < 0 || selectedIndex >= (store.series?.items.length ?? 0) - 1" @click="stepMinute(1)">下一条记录</button></div></div><dl class="minute-summary" aria-live="polite"><div><dt>检测状态</dt><dd>{{ selectedState }}</dd></div><div><dt>异常分数</dt><dd>{{ exactScore(store.minute.point.score) }}</dd></div><div><dt>阈值</dt><dd>{{ exactScore(store.minute.point.threshold) }}</dd></div><div><dt>流记录数</dt><dd>{{ number(store.minute.point.flow_count) }}</dd></div></dl><p v-if="!store.minute.point.valid" data-test="minute-unscored" class="hint">该分钟不可评分：{{ reasonName[store.minute.point.invalid_reason ?? ''] ?? '未提供原因' }}。分数、阈值与报警均未提供，不计入可评分分钟。</p><div class="channel-legend"><span>当前特征 <small>原始计数</small></span><span>历史偏离 <small>相对历史的带符号偏离</small></span><span>重构误差 <small>当前 / 历史输入的逐字段平方误差</small></span></div><p class="hint">通道仅提供排查线索，不代表攻击归因。隔离森林不提供重构误差；缺通道显示“未提供”。</p><label class="feature-search">查找特征<input v-model="featureFilter" placeholder="输入字段名称" @input="featurePage = 1"></label><div class="table-scroll" tabindex="0" role="region" aria-label="分钟特征表，可横向滚动"><table class="feature-table"><thead><tr><th>字段</th><th>当前特征</th><th>历史偏离</th><th>重构误差 · 当前</th><th>重构误差 · 历史</th></tr></thead><tbody><tr v-for="f in featureRows" :key="f.i"><td class="feature-name">{{ f.name }}</td><td>{{ number(store.minute.current?.[f.i]) }}</td><td>{{ number(store.minute.history_residual?.[f.i]) }}</td><td>{{ number(store.minute.reconstruction_error_current?.[f.i]) }}</td><td>{{ number(store.minute.reconstruction_error_history?.[f.i]) }}</td></tr></tbody></table></div><div class="pagination"><button class="text-button" :disabled="featurePage <= 1" @click="featurePage--">上一页</button><span>{{ features.length }} 个字段 · 每页 20 个</span><button class="text-button" :disabled="featurePage * 20 >= features.length" @click="featurePage++">下一页</button></div></template><div v-else class="empty compact">尚未选择分钟</div></article>
  </template>
</template>
