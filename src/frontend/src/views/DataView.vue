<script setup lang="ts">
import '../workbench.css'
import { useWorkspaceStore } from '../stores/workspace'
import { time } from '../components/format'
import { Database } from '@lucide/vue'
const store = useWorkspaceStore()
defineEmits<{ navigate: [page: 'tasks'] }>()
</script>
<template>
  <div class="workspace-toolbar"><span class="hint">已登记数据 · {{ store.datasets.length }} 个版本</span><button class="secondary" @click="store.initialize">刷新登记表 ↻</button></div>
  <div v-if="!store.datasets.length" class="empty panel">暂无已登记数据，请检查服务连接或刷新登记表。</div>
  <article v-for="dataset in store.datasets" :key="dataset.dataset_id" class="panel dataset-card">
    <div class="dataset-top"><div class="dataset-icon"><Database :size="23" :stroke-width="1.4"/></div><div><h3>{{ dataset.dataset_id }}</h3><p class="mono">{{ dataset.version }}</p></div><span class="badge" :class="dataset.available ? 'succeeded' : 'failed'">{{ dataset.available ? '可用' : '不可用' }}</span></div>
    <div class="dataset-facts"><div><small>特征维度</small><strong>{{ dataset.feature_count }} <span>维 / 分钟</span></strong></div><div><small>数据身份</small><strong class="small-value">{{ dataset.evidence_kind }}</strong></div><div><small>时间范围 · [起点，终点)</small><strong class="small-value">{{ time(dataset.time_range?.start) }}<br>至 {{ time(dataset.time_range?.end) }}</strong></div></div>
    <div class="dataset-footer"><div><span class="tag">划分 {{ dataset.split_ids.join(' / ') }}</span><span class="tag">配置 {{ dataset.config_ids.join(' / ') }}</span></div><button :disabled="!dataset.available" @click="store.selectedDatasetId = dataset.dataset_id; $emit('navigate', 'tasks')">创建检测任务 <span>↗</span></button></div>
    <p v-if="!dataset.available" class="error-text">{{ dataset.unavailable_reason }}</p>
  </article>
  <details class="boundary-details"><summary>时间与评价边界</summary><p>UTC 整分钟，[起点，终点)。缺测与预热保留在时间轴上。标签仅用于事后评价，页面不计算分数或研究指标。配置与结果可通过任务编号追查。</p></details>
</template>
