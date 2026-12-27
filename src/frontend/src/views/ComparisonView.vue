<script setup lang="ts">
import '../workbench.css'
import { computed, ref } from 'vue'
import { useWorkspaceStore } from '../stores/workspace'
import { methodName, percent } from '../components/format'
const store = useWorkspaceStore(), runId = ref(''), selectedId = ref('')
const rows = computed(() => {
  const rows = [...store.comparisons]
  if (store.activeRun?.status === 'succeeded' && store.evaluation) {
    const current = { run: store.activeRun, evaluation: store.evaluation }
    const index = rows.findIndex(x => x.run.run_id === current.run.run_id)
    if (index < 0) rows.unshift(current)
    else rows[index] = current
  }
  else if (store.activeRun) return rows.filter(x => x.run.run_id !== store.activeRun?.run_id)
  return rows
})
const selected = computed(() => rows.value.find(x => x.run.run_id === selectedId.value) ?? rows.value.find(x => x.run.run_id === store.activeRun?.run_id) ?? rows.value[0])
const evaluationId = computed({ get: () => selected.value?.run.run_id ?? '', set: value => { selectedId.value = value } })
const metrics = computed(() => selected.value?.evaluation.metrics)
const cards = [{ key: 'precision', label: '精确率' }, { key: 'recall', label: '攻击召回率' }, { key: 'f1', label: 'F1' }, { key: 'fpr', label: '正常误报率' }] as const
defineEmits<{ navigate: [page: 'tasks'] }>()
</script>
<template>
  <section class="comparison-view">
    <div class="evaluation-heading">
      <div><h2>完整任务评价</h2><p v-if="selected" aria-label="所示评价任务"><span class="subject-method">{{ methodName[selected.run.config.method] }}</span><span class="mono">{{ selected.run.run_id }}</span><span v-if="selected.run.run_id !== store.activeRun?.run_id" class="source-badge" :class="{ synthetic: selected.evaluation.evidence_kind === 'SYNTHETIC_ONLY' }">{{ selected.evaluation.evidence_kind }}</span></p><p v-else class="hint">选择已完成任务，查看原始逐分钟评价。</p></div>
      <label v-if="rows.length > 1" class="evaluation-picker">评价任务<select v-model="evaluationId" aria-label="评价任务"><option v-for="row in rows" :key="row.run.run_id" :value="row.run.run_id">{{ row.run.run_id }}</option></select></label>
      <span v-else-if="selected" class="scope-label">完整任务 · 服务原值</span>
    </div>
    <template v-if="selected">
      <div v-if="selected.evaluation.available && metrics" class="metric-strip" aria-label="所选任务评价指标">
        <article v-for="card in cards" :key="card.key"><small>{{ card.label }}</small><strong :class="{ 'coral-text': card.key === 'fpr' }">{{ percent(metrics[card.key]) }}</strong><span v-if="metrics.undefined_reasons.includes(card.key)">无分母 · 不可评价</span></article>
      </div>
      <div v-else class="panel evaluation-unavailable" role="status"><strong>所选任务不可评价</strong><p>{{ selected.evaluation.reason }}</p></div>
      <div class="evaluation-overview">
        <article class="panel confusion-panel"><div class="panel-heading"><h3>逐分钟混淆计数</h3><span class="hint">服务原值 · 分钟</span></div>
          <div v-if="metrics" class="confusion-grid" role="group" aria-label="逐分钟混淆计数，服务原值"><div class="hit"><span>命中 TP</span><strong>{{ metrics.tp }}</strong></div><div class="miss"><span>漏报 FN</span><strong>{{ metrics.fn }}</strong></div><div class="false-alarm"><span>误报 FP</span><strong>{{ metrics.fp }}</strong></div><div><span>正常 TN</span><strong>{{ metrics.tn }}</strong></div></div>
          <p v-else class="empty compact">未提供可评价的混淆计数</p>
          <p v-if="metrics?.undefined_reasons.length" class="hint undefined-reason">无分母指标：{{ metrics.undefined_reasons.join('、') }}，显示不可评价。</p>
        </article>
        <article class="panel coverage-panel"><div class="panel-heading"><h3>覆盖与排除</h3><span class="hint">可用 / 全部 · 分钟</span></div><dl class="coverage-facts"><div><dt>正常分钟</dt><dd>{{ selected.evaluation.normal_coverage.eligible }} <span>/ {{ selected.evaluation.normal_coverage.total }}</span></dd></div><div><dt>攻击分钟</dt><dd>{{ selected.evaluation.attack_coverage.eligible }} <span>/ {{ selected.evaluation.attack_coverage.total }}</span></dd></div><div class="excluded"><dt>被排除攻击分钟</dt><dd>{{ selected.evaluation.excluded_attack_minutes }}</dd></div><div><dt>仅背景标签分钟</dt><dd>{{ selected.evaluation.background_only_minutes }}</dd></div></dl></article>
      </div>
    </template>
    <article class="panel comparison-table-panel">
      <div class="comparison-tools"><h3>任务评价对照</h3><form class="inline-form" @submit.prevent="store.compare(runId)"><label class="grow">加入已完成任务<input v-model="runId" required aria-label="加入评价的任务编号" placeholder="输入 run_id" pattern="[a-zA-Z0-9][a-zA-Z0-9_\-]{0,95}"></label><button class="secondary">添加任务</button></form></div>
      <div v-if="!rows.length" class="empty comparison-empty"><strong>{{ store.activeRun?.status === 'succeeded' ? '当前任务评价尚未读取' : '尚无可比较任务' }}</strong><p>{{ store.activeRun?.status === 'succeeded' ? '保留任务编号，可重新读取完整评价。' : '输入已完成任务编号，或先到检测任务页打开结果。' }}</p><button v-if="store.activeRun?.status === 'succeeded'" class="secondary" :disabled="store.loading" @click="store.loadResults">重新读取评价</button><button v-else class="secondary" @click="$emit('navigate', 'tasks')">选择检测任务 →</button></div>
      <div v-else class="table-scroll" tabindex="0" role="region" aria-label="任务评价对照表，可横向滚动"><table><thead><tr><th>任务 / 方法</th><th>数据 / 划分 / 窗口</th><th>精确率</th><th>召回率</th><th>F1</th><th>误报率</th><th>TP / FP / TN / FN</th><th>身份</th></tr></thead><tbody><tr v-for="row in rows" :key="row.run.run_id" :class="{ 'selected-evaluation': row.run.run_id === evaluationId }"><td><strong>{{ methodName[row.run.config.method] }}</strong><small class="mono">{{ row.run.run_id }}</small></td><td>{{ row.run.config.dataset_id }}<small>{{ row.run.config.split_id }} · H={{ row.run.config.window_minutes }} 分钟</small></td><td>{{ percent(row.evaluation.metrics?.precision) }}</td><td>{{ percent(row.evaluation.metrics?.recall) }}</td><td>{{ percent(row.evaluation.metrics?.f1) }}</td><td>{{ percent(row.evaluation.metrics?.fpr) }}</td><td>{{ row.evaluation.metrics ? `${row.evaluation.metrics.tp} / ${row.evaluation.metrics.fp} / ${row.evaluation.metrics.tn} / ${row.evaluation.metrics.fn}` : '不可评价' }}</td><td>{{ row.evaluation.evidence_kind }}</td></tr></tbody></table></div>
      <details class="boundary-details comparability-note"><summary>比较口径 · 共同有效分钟、数据版本与配置尚未核对</summary><p>仅并列展示服务提供的完整评价，不自动认定同条件或排名。共同有效分钟、数据版本、时间划分、窗口和配置一致后才可比较；当前未提供自动核对结果。</p><p>筛选、分页和绘图抽样不改变完整任务分母。<span v-if="rows.some(row => row.evaluation.evidence_kind === 'SYNTHETIC_ONLY')">合成数值仅用于界面核查，不用于研究结论。</span></p></details>
    </article>
    <article v-if="selected" class="panel high-load-panel"><details><summary><span>高负载分组</span><span class="hint">{{ selected.evaluation.high_load_metrics ? '查看服务评价' : '暂不可评价' }}</span></summary><template v-if="selected.evaluation.high_load_metrics"><dl class="facts"><div><dt>误报率</dt><dd>{{ percent(selected.evaluation.high_load_metrics.fpr) }}</dd></div><div><dt>攻击召回率</dt><dd>{{ percent(selected.evaluation.high_load_metrics.recall) }}</dd></div></dl></template><div v-else class="empty compact"><strong>暂不可评价</strong><p>{{ selected.evaluation.high_load_unavailable_reason }}</p></div><p class="hint">计数口径未核实前不展示高负载结论。</p></details></article>
    <article class="panel export-panel" v-if="store.activeRun?.status === 'succeeded'"><div><h3>导出当前任务记录</h3><p class="hint mono">{{ store.activeRun.run_id }}</p><p class="hint">完整结果，不受筛选或绘图抽样影响。</p></div><div class="button-row"><button class="secondary" @click="store.download('metrics')">评价 JSON ↓</button><button class="secondary" @click="store.download('config')">配置 JSON ↓</button><button class="secondary" @click="store.download('scores')">完整分数 Parquet ↓</button></div><p v-if="store.mode === 'mock'" class="hint export-note">合成模式仅提供评价与配置 JSON；未提供 Parquet 文件。</p></article>
  </section>
</template>
