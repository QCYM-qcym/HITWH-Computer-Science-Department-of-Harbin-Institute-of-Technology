<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ArrowUpRight, Bell, ChartColumn, Check, Circle, FileText, FlaskConical, Layers, LayoutGrid, Maximize, Menu, Minimize, Plus, Search, Sun, TriangleAlert, X } from '@lucide/vue'
import { useWorkspaceStore } from './stores/workspace'
import LazyPanel from './components/LazyPanel.vue'
import GlobeScene from './components/GlobeScene.vue'
import { demoDay, pageCounts } from './components/overview'
import { methodName, statusName, time } from './components/format'
import type { Scenario } from './api/mock'
const store = useWorkspaceStore()
type Page = 'overview' | 'data' | 'tasks' | 'analysis' | 'comparison'
const viewLoaders = { data: () => import('./views/DataView.vue'), tasks: () => import('./views/TasksView.vue'), analysis: () => import('./views/AnalysisView.vue'), comparison: () => import('./views/ComparisonView.vue') }
const loadOverviewTrend = () => import('./components/OverviewTrend.vue')
const pages = [{ id: 'overview', icon: LayoutGrid, label: '概览' }, { id: 'data', icon: ChartColumn, label: '数据查看' }, { id: 'tasks', icon: Layers, label: '检测任务' }, { id: 'analysis', icon: TriangleAlert, label: '异常分析' }, { id: 'comparison', icon: FlaskConical, label: '实验对比' }] as const
const overviewMinute = ref<string>(), overviewRun = ref<string>()
const page = ref<Page>('overview'), scenario = ref<Scenario>('default'), range = ref('24')
const navOpen = ref(false), collapsed = ref(false), expanded = ref(false)
const panel = ref<'search' | 'notifications' | 'preferences' | 'evidence' | null>(null), search = ref('')
const panelElement = ref<HTMLElement>(), searchInput = ref<HTMLInputElement>()
const sidebarElement = ref<HTMLElement>(), trendElement = ref<HTMLElement>(), contentElement = ref<HTMLElement>()
type Overlay = 'panel' | 'trend' | 'navigation'
const returnFocus: Partial<Record<Overlay, HTMLElement>> = {}
const focusVersions: Record<Overlay, number> = { panel: 0, trend: 0, navigation: 0 }
const overlay = computed<Overlay | null>(() => panel.value ? 'panel' : expanded.value ? 'trend' : navOpen.value ? 'navigation' : null)
let mounted = false, previousOverflow: string | undefined
const systemMotion = ref(false), pauseMotion = ref(false)
const reduceMotion = computed(() => systemMotion.value || pauseMotion.value)
const currentPage = computed(() => pages.find(p => p.id === page.value)!)
const isDemo = computed(() => store.mode === 'mock' && !store.runs.length && !store.activeRun && !store.acceptedRunIds.length)
const points = computed(() => isDemo.value ? demoDay.slice(-Number(range.value) * 60) : store.series?.items ?? [])
const counts = computed(() => pageCounts(isDemo.value || store.series ? points.value : null))
const hasOverviewFlow = computed(() => (isDemo.value || store.activeRun?.status === 'succeeded') && points.value.some(point => point.flow_count !== null))
const overviewEmpty = computed(() => {
  const state = (kind: string, text: string, action = '') => ({ kind, text, action })
  if (store.loading) return state('loading', '正在读取当前任务结果…')
  if (!store.activeRun) return store.acceptedRunIds.length
    ? state('pending', '任务状态尚未取得，请查看任务状态。', '查看任务状态')
    : state('unselected', '暂无分钟结果，请选择或查询任务。', '选择任务')
  if (store.activeRun.status === 'failed') return state('failed', '任务失败，暂无分钟结果。', '查看失败原因')
  if (store.activeRun.status !== 'succeeded') return state('pending', '任务尚未完成，当前没有可查看的趋势。', '查看任务状态')
  if (!store.series) return state('unloaded', '分钟结果尚未载入，请重试读取。', '重新读取')
  if (!store.series.items.length) return store.series.total > 0
    ? state('page', `当前页没有分钟记录；范围内共 ${store.series.total} 条。`, '返回第一页')
    : state('range', '当前筛选范围没有分钟记录。', '调整时间范围')
  return state('missing-flow', `当前页有 ${store.series.items.length} 条分钟记录，流量字段均未提供。`, '查看分钟明细')
})
const running = computed(() => isDemo.value ? '03' : String(store.runs.filter(r => r.status === 'running').length).padStart(2, '0'))
const stats = computed(() => [{ label: isDemo.value ? '监测分钟' : '当前页分钟', value: counts.value.minutes }, { label: isDemo.value ? '有效分钟' : '当前页有效分钟', value: counts.value.valid }, { label: isDemo.value ? '异常报警' : '当前页报警', value: counts.value.alarms, alarm: true }])
const demoTasks = [{ name: '工作日流量回放', method: '历史增强 AE', status: '运行中', at: '10:28:16' }, { name: '分钟流量分析', method: '孤立森林', status: '已完成', at: '10:16:42' }, { name: '基线对照', method: '自编码器', status: '已完成', at: '09:52:10' }]
const searchResults = computed(() => {
  const q = search.value.trim().toLowerCase()
  return [...pages.map(p => ({ key: p.id, title: p.label, detail: '工作区页面', page: p.id as Page, run: '' })), ...store.runs.map(r => ({ key: r.run_id, title: r.run_id, detail: `本会话 · ${statusName[r.status]}`, page: 'tasks' as Page, run: r.run_id })), ...store.datasets.map(d => ({ key: d.dataset_id, title: d.dataset_id, detail: '已加载的数据登记', page: 'data' as Page, run: '' }))].filter(r => !q || `${r.title} ${r.detail}`.toLowerCase().includes(q))
})
const panelTitle = computed(() => panel.value === 'search' ? '搜索工作区' : panel.value === 'notifications' ? '本会话通知' : panel.value === 'preferences' ? '偏好设置' : '展示说明')
const fmt = (v: number | null) => v === null ? '—' : v.toLocaleString('en-US')
function navigate(value: Page) {
  if (value !== 'analysis') { overviewMinute.value = undefined; overviewRun.value = undefined }
  delete returnFocus.panel; delete returnFocus.trend; delete returnFocus.navigation
  page.value = value; navOpen.value = false; expanded.value = false; panel.value = null
  void nextTick(() => { if (mounted) contentElement.value?.focus({ preventScroll: true }) })
}
function openOverviewMinute(timestamp: string, runId: string) {
  if (runId !== store.activeRun?.run_id || runId !== store.series?.run_id) return
  overviewMinute.value = timestamp; overviewRun.value = runId; navigate('analysis')
}
async function openExample() { navigate('analysis'); await store.openExample() }
function resolveOverviewEmpty() {
  if (overviewEmpty.value.kind === 'page') { store.query = { ...store.query, page: 1 }; store.alarmPage = 1; void store.loadResults() }
  else if (overviewEmpty.value.kind === 'unloaded') void store.loadResults()
  else navigate(['range', 'missing-flow'].includes(overviewEmpty.value.kind) ? 'analysis' : 'tasks')
}
function changeScenario(event: Event) { scenario.value = (event.target as HTMLSelectElement).value as Scenario; void store.changeScenario(scenario.value) }
function openPanel(value: typeof panel.value) { panel.value = panel.value === value ? null : value }
function overlayElement(kind: Overlay) { return kind === 'panel' ? panelElement.value : kind === 'trend' ? trendElement.value : sidebarElement.value }
function controlsIn(element?: HTMLElement) {
  return Array.from(element?.querySelectorAll<HTMLElement>('button,input,select,summary,[href],[tabindex]:not([tabindex="-1"])') ?? [])
    .filter(x => !x.hasAttribute('disabled') && !x.closest('[inert],[hidden]') && getComputedStyle(x).display !== 'none' && getComputedStyle(x).visibility !== 'hidden')
}
function trackFocus(kind: Overlay, open: boolean) {
  const version = ++focusVersions[kind]
  if (open && document.activeElement instanceof HTMLElement) returnFocus[kind] = document.activeElement
  const restore = returnFocus[kind]
  if (!open) delete returnFocus[kind]
  void nextTick(() => {
    if (!mounted || version !== focusVersions[kind]) return
    if (open) {
      if (overlay.value !== kind) return
      const element = overlayElement(kind)
      const target = kind === 'panel' && panel.value === 'search' ? searchInput.value : kind === 'navigation' ? element?.querySelector<HTMLElement>('[aria-current="page"]') : undefined
      const focusTarget = target ?? controlsIn(element)[0] ?? element
      focusTarget?.focus({ preventScroll: true })
    } else {
      if (restore?.isConnected && !restore.closest('[inert]')) restore.focus({ preventScroll: true })
    }
  })
}
watch(panel, (value, old) => { if (Boolean(value) !== Boolean(old)) trackFocus('panel', Boolean(value)) })
watch(expanded, value => trackFocus('trend', value))
watch(navOpen, value => trackFocus('navigation', value))
watch(overlay, value => {
  if (value) { previousOverflow ??= document.body.style.overflow; document.body.style.overflow = 'hidden' }
  else if (previousOverflow !== undefined) { document.body.style.overflow = previousOverflow; previousOverflow = undefined }
}, { flush: 'sync' })
function keydown(event: KeyboardEvent) {
  if (event.key === 'Escape' && overlay.value) {
    if (panel.value) panel.value = null
    else if (expanded.value) expanded.value = false
    else navOpen.value = false
    event.preventDefault()
  }
  if (event.key === 'Tab' && !event.ctrlKey && !event.metaKey && overlay.value) {
    const element = overlayElement(overlay.value), controls = controlsIn(element)
    const first = controls[0], last = controls.at(-1)
    if (!element?.contains(document.activeElement) || !first) { (first ?? element)?.focus(); event.preventDefault() }
    else if (event.shiftKey && document.activeElement === first) { last?.focus(); event.preventDefault() }
    else if (!event.shiftKey && document.activeElement === last) { first?.focus(); event.preventDefault() }
  }
}
let media: MediaQueryList | undefined
const motionChange = (event: MediaQueryListEvent) => { systemMotion.value = event.matches }
const resize = () => { if (window.innerWidth > 800) navOpen.value = false }
watch(page, () => { if (window.scrollY > 0) window.scrollTo(0, 0) })
onMounted(() => { mounted = true; void store.initialize(); window.addEventListener('keydown', keydown); window.addEventListener('resize', resize); media = window.matchMedia?.('(prefers-reduced-motion: reduce)'); systemMotion.value = media?.matches ?? false; media?.addEventListener('change', motionChange) })
onBeforeUnmount(() => { mounted = false; store.stopTracking(); window.removeEventListener('keydown', keydown); window.removeEventListener('resize', resize); media?.removeEventListener('change', motionChange); if (previousOverflow !== undefined) document.body.style.overflow = previousOverflow })
</script>
<template>
  <a :inert="overlay !== null || undefined" class="skip-link" href="#workspace-content">跳到主要内容</a>
  <div :class="['app-shell', { 'nav-collapsed': collapsed, 'nav-open': navOpen }]">
    <button v-if="navOpen" class="nav-scrim" tabindex="-1" :inert="panel !== null || undefined" aria-label="关闭导航" @click="navOpen = false"></button>
    <aside ref="sidebarElement" class="sidebar" :inert="panel !== null || expanded || undefined" :role="navOpen ? 'dialog' : undefined" :aria-modal="navOpen ? true : undefined" aria-label="工作区导航"><button v-if="navOpen" class="icon-button drawer-close" aria-label="关闭导航面板" @click="navOpen = false"><X :size="20"/></button><a class="brand" href="#" aria-label="流量观测台首页" @click.prevent="navigate('overview')"><svg width="35" height="31" viewBox="0 0 38 32" aria-hidden="true"><path d="M1 15C9 13 11 3 20 7c5 2 7 9 16 3-7 10-12 9-19 5C10 11 7 15 1 15Z" fill="currentColor"/><path d="M1 25c9-2 11-12 20-8 6 3 8 8 16 3-6 10-13 10-20 5C10 21 7 25 1 25Z" fill="currentColor"/></svg><span>流量观测台</span></a>
      <nav aria-label="主导航"><button v-for="p in pages" :key="p.id" :data-nav="p.id" :class="['nav-item', { active: page === p.id }]" :aria-current="page === p.id ? 'page' : undefined" :title="p.label" @click="navigate(p.id)"><component :is="p.icon" :size="21" :stroke-width="1.5"/><span>{{ p.label }}</span></button></nav>
      <button class="preferences nav-item" aria-label="偏好设置" @click="openPanel('preferences')"><Sun :size="22" :stroke-width="1.4"/><span>偏好设置</span></button>
    </aside>
    <main :inert="panel !== null || navOpen || undefined"><header class="topbar" :inert="expanded || undefined"><div class="breadcrumb"><button class="icon-button menu-desktop" aria-label="折叠或展开侧栏" :aria-expanded="!collapsed" @click="collapsed = !collapsed"><Menu :size="22"/></button><button class="icon-button menu-mobile" aria-label="打开导航" :aria-expanded="navOpen" @click="navOpen = !navOpen"><Menu :size="22"/></button><span>工作区 <span class="slash">/</span> {{ currentPage.label }}</span></div><div class="topbar-right"><button class="mode-label" aria-label="展示说明" @click="openPanel('evidence')"><Circle :size="10"/> {{ store.mode === 'mock' ? '合成演示' : 'HTTP 接口' }}</button><span class="toolbar-divider"></span><button class="icon-button" aria-label="搜索工作区" @click="openPanel('search')"><Search :size="21" :stroke-width="1.4"/></button><button class="icon-button" aria-label="本会话通知" @click="openPanel('notifications')"><Bell :size="21" :stroke-width="1.4"/><i v-if="store.error" class="notification-dot"></i></button></div></header>
      <div ref="contentElement" id="workspace-content" :class="['content', { 'overview-content': page === 'overview', 'demo-overview': page === 'overview' && isDemo, 'workbench-content': page !== 'overview' }]" tabindex="-1">
        <template v-if="page === 'overview'">
          <section class="overview-hero" :inert="expanded || undefined"><GlobeScene :reduce-motion="reduceMotion"/><div class="hero-copy"><h1>流量概览</h1><p class="hero-subtitle">时间感知网络流量异常检测</p><div class="hero-actions"><button class="primary" data-test="new-run" @click="navigate('tasks')"><Plus :size="20"/>新建检测</button><button v-if="store.mode === 'mock'" class="text-button hero-link" data-test="open-example" @click="openExample">四分钟样例<ArrowUpRight :size="18"/></button><button v-else class="text-button hero-link" @click="navigate('tasks')">查看任务<ArrowUpRight :size="18"/></button></div></div></section>
          <section class="stats" :inert="expanded || undefined" aria-label="流量概览统计"><article v-for="s in stats" :key="s.label"><span>{{ s.label }}</span><strong :class="{ amber: s.alarm }">{{ fmt(s.value) }}</strong></article><article><span>{{ isDemo ? '运行任务 · 示意' : '本会话运行任务' }}</span><strong>{{ running }}</strong></article></section>
          <section ref="trendElement" tabindex="-1" :class="['trend-section', { expanded }]" :role="expanded ? 'dialog' : undefined" :aria-modal="expanded ? true : undefined" aria-label="流量趋势"><div class="trend-heading"><h2>流量趋势</h2><div class="chart-legend"><span><i></i>流记录数</span><span><i class="alarm-key"></i>报警</span></div><div class="trend-tools"><select v-if="isDemo" v-model="range" aria-label="趋势时间范围"><option value="24">最近 24 小时</option><option value="6">最近 6 小时</option><option value="1">最近 1 小时</option></select><span v-else class="hint">当前结果页 · UTC</span><button class="icon-button" :aria-label="expanded ? '收起趋势图' : '展开趋势图'" :aria-pressed="expanded" @click="expanded = !expanded"><Minimize v-if="expanded" :size="20"/><Maximize v-else :size="20"/></button></div></div><LazyPanel v-if="hasOverviewFlow" :loader="loadOverviewTrend" label="流量趋势" kind="chart" :points="points" :demo="isDemo" :synthetic="store.activeRun?.evidence_kind === 'SYNTHETIC_ONLY'" :run-id="isDemo ? undefined : store.series?.run_id" @select="openOverviewMinute"/><div v-else class="overview-empty" role="status" :data-empty-state="overviewEmpty.kind"><p>{{ overviewEmpty.text }}</p><button v-if="overviewEmpty.action" type="button" class="secondary" @click="resolveOverviewEmpty">{{ overviewEmpty.action }}</button></div><p v-if="!isDemo" class="chart-caption">{{ isDemo ? '独立界面示意，非模型输出；不参与任务、HTTP 请求或导出。' : `当前页 ${store.series?.items.length ?? '—'} 条；筛选范围总数 ${store.series?.total ?? '—'} 条。统计仅取当前页，评价指标仍由完整任务提供。` }}<span v-if="!isDemo && !store.series">未知值显示 —。</span></p></section>
          <section class="recent" :inert="expanded || undefined"><div class="recent-heading"><h2>最近任务</h2><button class="text-button" @click="navigate('tasks')">查看全部<ArrowUpRight :size="15"/></button></div><p v-if="!isDemo" class="recent-note">仅列本会话查看过的任务</p><div class="table-scroll"><table><thead><tr><th>任务名称</th><th>检测方法</th><th>状态</th><th>开始时间 · UTC</th><th class="actions-heading"><span class="sr-only">操作</span></th></tr></thead><tbody v-if="isDemo"><tr v-for="(task, i) in demoTasks" :key="task.name"><td><FileText :size="17"/>{{ task.name }}</td><td>{{ task.method }}</td><td><span :class="['task-status', { done: i > 0 }]"><Check v-if="i > 0" :size="14"/><Circle v-else :size="17"/>{{ task.status }}</span></td><td>{{ task.at }}</td><td><button class="icon-button" :aria-label="`从${task.name}示意进入任务页`" @click="navigate('tasks')"><ArrowUpRight :size="15"/></button></td></tr></tbody><tbody v-else><tr v-for="run in store.runs.slice(0, 5)" :key="run.run_id"><td><FileText :size="17"/><span class="mono">{{ run.run_id }}</span></td><td>{{ methodName[run.config.method] }}</td><td><span class="badge" :class="run.status">{{ statusName[run.status] }}</span></td><td>{{ time(run.started_at) }}</td><td><button class="icon-button" :aria-label="`查看任务 ${run.run_id}`" @click="store.openRun(run.run_id); navigate('tasks')"><ArrowUpRight :size="15"/></button></td></tr></tbody></table></div><div v-if="!isDemo && !store.runs.length" class="empty compact">本会话暂无任务，可新建检测或按编号找回。</div></section>
        </template>
        <template v-else><div class="workspace-context">
          <div class="workspace-title-row"><h1>{{ currentPage.label }}</h1><span class="source-badge" :class="{ synthetic: store.activeRun?.evidence_kind === 'SYNTHETIC_ONLY' || store.mode === 'mock' }">{{ store.activeRun?.evidence_kind ?? (store.mode === 'mock' ? 'SYNTHETIC_ONLY' : 'HTTP 接口') }}</span><label v-if="store.mode === 'mock'" class="scenario-select">核查场景<select :value="scenario" @change="changeScenario"><option value="default">统一样例</option><option value="failed">任务失败</option><option value="empty">空查询结果</option><option value="no-labels">标签缺失</option></select></label></div>
          <p class="run-context"><template v-if="store.activeRun"><span class="context-label">当前任务</span><span class="mono">{{ store.activeRun.run_id }}</span><span class="context-status">{{ statusName[store.activeRun.status] }}</span></template><span v-else class="hint">{{ store.mode === 'mock' ? '四分钟合成样例 · 仅用于界面核查' : 'HTTP 模式 · 按登记编号查看任务' }}</span></p>
        </div><LazyPanel :key="page" :loader="viewLoaders[page]" :label="currentPage.label" v-bind="page === 'analysis' ? { focusTimestamp: overviewMinute, focusRunId: overviewRun } : {}" v-on="{ navigate }"/>
        </template>
        <div v-if="store.error" :inert="expanded || undefined" role="alert" class="global-error"><strong>操作未完成</strong><span>{{ store.error }}</span><button class="icon-button" aria-label="关闭错误提示" @click="store.error = ''"><X :size="18"/></button></div>
        <footer :inert="expanded || undefined"><span>流量观测台 <span class="footer-dot">·</span> 时间感知流量异常检测</span><span>UTC 时间基准 · 标签独立评价</span></footer>
      </div>
    </main>
    <div v-if="panel" class="modal-backdrop" @click.self="panel = null"><section ref="panelElement" class="utility-panel" role="dialog" aria-modal="true" :aria-label="panelTitle"><div class="panel-heading"><h2>{{ panelTitle }}</h2><button class="icon-button" aria-label="关闭面板" @click="panel = null"><X :size="20"/></button></div><template v-if="panel === 'search'"><label>页面、已加载数据或本会话任务<input ref="searchInput" v-model="search" placeholder="搜索名称或编号"></label><div class="search-results"><button v-for="result in searchResults" :key="result.key" @click="result.run && store.openRun(result.run); navigate(result.page)"><span>{{ result.title }}<small>{{ result.detail }}</small></span><ArrowUpRight :size="17"/></button><p v-if="!searchResults.length" class="empty compact">没有匹配的本地记录</p></div><p class="hint">搜索只使用当前已加载的信息。</p></template><template v-else-if="panel === 'notifications'"><p class="hint">仅显示本会话状态，不提供全局通知。</p><p v-if="store.error" class="failure-message">{{ store.error }}</p><p v-if="!store.runs.length && !store.error" class="empty compact">本会话暂无通知</p><button v-for="run in store.runs" class="interval-row" @click="store.openRun(run.run_id); navigate('tasks')"><span class="mono">{{ run.run_id }}<small>{{ statusName[run.status] }} · {{ time(run.finished_at ?? run.created_at) }}</small></span><ArrowUpRight :size="16"/></button></template><template v-else-if="panel === 'preferences'"><label class="preference-row"><span>暂停背景动画<small>地球自转与粒子流动</small></span><input v-model="pauseMotion" type="checkbox"></label><p class="hint">系统减弱动画：{{ systemMotion ? '已启用' : '未启用' }}。系统启用时背景保持静态。</p><p class="hint">当前为深色观测主题。偏好仅作用于此页面。</p></template><template v-else><p class="evidence-detail">{{ isDemo ? 'SYNTHETIC_ONLY · 独立 24 小时合成示意' : '本会话任务与当前结果页' }}</p><p class="hint">{{ isDemo ? '首页的 1,440 分钟、1,386 有效分钟、12 条报警和三条任务记录仅为界面示意，非模型输出。不会进入任务、HTTP 请求或导出。' : '首页统计仅使用当前结果页；筛选范围总数单独列出，未知值保留为空。评价始终读取完整任务结果。' }}</p><p class="hint">{{ store.mode === 'mock' ? '原四页继续使用统一四分钟手工样例，不代表真实实验结果。' : 'HTTP 模式仅显示服务返回的信息；无结果时为空态。' }}</p><p class="hint">地球与粒子流为装饰动画，不表示流量来源位置。真实数据、训练和研究实验未运行。</p></template></section></div>
  </div>
</template>
