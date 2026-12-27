import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { createMockApi, type Scenario } from '../api/mock'
import { createHttpApi } from '../api/http'
import { followRun } from '../api/polling'
import { decode, publicError, verifyRunIdentity } from '../api/contract'
import { RejectedSubmissionError, UnknownSubmissionError } from '../api/submission'
import type { DatasetList, Evaluation, MinuteDetail, Query, RunRequest, RunStatus, SeriesPage, TrafficApi, ExportKind } from '../types'

type SubmissionAttempt = {
  id: number; source: number; state: 'sending' | 'accepted' | 'rejected' | 'unknown' | 'not_sent'
  runId?: string; message?: string; httpStatus?: number; phase?: 'response' | 'body' | 'contract'
}

export const useWorkspaceStore = defineStore('workspace', () => {
  const mode = import.meta.env.VITE_API_MODE === 'http' ? 'http' : 'mock'
  let api: TrafficApi = mode === 'http' ? createHttpApi() : createMockApi()
  const datasets = ref<DatasetList['items']>([])
  const selectedDatasetId = ref('')
  const acceptedRunIds = ref<string[]>([])
  const submissionAttempts = ref<SubmissionAttempt[]>([])
  const submissionSource = ref(0)
  const currentSubmissionId = ref<number | null>(null)
  const selectedRunId = ref<string | null>(null)
  const currentSubmission = computed(() => submissionAttempts.value.find(attempt => attempt.id === currentSubmissionId.value))
  const unknownSubmissions = computed(() => submissionAttempts.value.filter(attempt => attempt.source === submissionSource.value && attempt.state === 'unknown'))
  const previousSourceSubmissions = computed(() => submissionAttempts.value.filter(attempt => attempt.source !== submissionSource.value))
  const selectedAcceptedId = computed(() => selectedRunId.value && acceptedRunIds.value.includes(selectedRunId.value) ? selectedRunId.value : null)
  const activeRun = ref<RunStatus | null>(null)
  const runs = ref<RunStatus[]>([])
  const series = ref<SeriesPage | null>(null)
  const alarms = ref<SeriesPage | null>(null)
  const evaluation = ref<Evaluation | null>(null)
  const minute = ref<MinuteDetail | null>(null)
  const comparisons = ref<{ run: RunStatus; evaluation: Evaluation }[]>([])
  const error = ref(''), tracking = ref(false), loading = ref(false), submitting = ref(false)
  const query = ref<Query>({ page: 1, page_size: 100 })
  const alarmPage = ref(1)
  const busy = computed(() => submitting.value || activeRun.value?.status === 'queued' || activeRun.value?.status === 'running')
  let stop: (() => void) | undefined
  let generation = 0, resultGeneration = 0, minuteGeneration = 0
  let adapterGeneration = 0, submissionSequence = 0
  let resultRead: AbortController | undefined
  function cancelResultRead() {
    resultGeneration++
    const previous = resultRead; resultRead = undefined
    previous?.abort(); loading.value = false
  }
  const clearResults = () => { cancelResultRead(); series.value = null; alarms.value = null; evaluation.value = null; minute.value = null; minuteGeneration++ }
  function stopTracking() { stop?.(); stop = undefined; tracking.value = false; generation++; cancelResultRead() }
  function resetPagesFor(id: string) { if (activeRun.value?.run_id !== id) { query.value = { ...query.value, page: 1 }; alarmPage.value = 1 } }
  function setApi(value: TrafficApi) { adapterGeneration++; submissionSource.value = adapterGeneration; stopTracking(); clearResults(); api = value; currentSubmissionId.value = null; selectedRunId.value = null; submitting.value = false; acceptedRunIds.value = [] }
  async function initialize() {
    error.value = ''
    try { datasets.value = (await api.datasets()).items } catch (e) { error.value = publicError(e) }
  }
  async function loadResults() {
    const id = activeRun.value?.run_id
    if (!id || activeRun.value?.status !== 'succeeded') return
    const version = ++resultGeneration
    const previous = resultRead
    const controller = new AbortController()
    resultRead = controller
    previous?.abort()
    loading.value = true; error.value = ''
    try {
      const [s, a, e] = await Promise.all([
        api.series(id, query.value, controller.signal).then(value => verifyRunIdentity(id, value)),
        api.alarms(id, { ...query.value, page: alarmPage.value }, controller.signal).then(value => verifyRunIdentity(id, value)),
        api.evaluation(id, controller.signal).then(value => verifyRunIdentity(id, value)),
      ])
      if (version !== resultGeneration || activeRun.value?.run_id !== id) return
      series.value = s; alarms.value = a; evaluation.value = e
    } catch (e) {
      controller.abort()
      if (version === resultGeneration) { series.value = null; alarms.value = null; evaluation.value = null; error.value = publicError(e) }
    } finally {
      if (resultRead === controller) resultRead = undefined
      if (version === resultGeneration) loading.value = false
    }
  }
  function follow(id: string) {
    selectedRunId.value = id
    resetPagesFor(id)
    stopTracking(); clearResults(); error.value = ''; activeRun.value = null; tracking.value = true
    const version = generation
    stop = followRun(api, id, {
      onStatus: status => {
        if (version !== generation) return
        verifyRunIdentity(id, status)
        activeRun.value = status
        runs.value = [status, ...runs.value.filter(x => x.run_id !== status.run_id)]
        if (status.status === 'succeeded' || status.status === 'failed') {
          tracking.value = false
          if (status.status === 'succeeded') void loadResults()
        }
      },
      onError: e => { if (version === generation) { tracking.value = false; error.value = publicError(e) } },
    })
  }
  async function submit(request: RunRequest, acknowledgeDuplicateRisk = false) {
    if (submitting.value || (unknownSubmissions.value.length && !acknowledgeDuplicateRisk)) return
    const adapter = api, source = adapterGeneration, viewVersion = generation
    const id = ++submissionSequence
    submissionAttempts.value.push({ id, source, state: 'sending' })
    const attempt = submissionAttempts.value.at(-1)!
    currentSubmissionId.value = id; error.value = ''
    let checked: RunRequest
    try { checked = decode('RunRequest', request) }
    catch { attempt.state = 'not_sent'; attempt.message = '尚未发送，请检查已登记的数据、划分与配置。'; return }
    selectedRunId.value = null
    submitting.value = true
    const current = () => adapter === api && source === adapterGeneration && currentSubmissionId.value === id
    try {
      const accepted = decode('RunAccepted', await adapter.submit(checked))
      attempt.state = 'accepted'; attempt.runId = accepted.run_id
      if (!current()) return
      if (!acceptedRunIds.value.includes(accepted.run_id)) acceptedRunIds.value.push(accepted.run_id)
      if (generation === viewVersion) follow(accepted.run_id)
    } catch (error) {
      if (error instanceof RejectedSubmissionError) {
        attempt.state = 'rejected'; attempt.message = `本次提交被拒绝：${error.message}`; attempt.httpStatus = error.httpStatus
      } else {
        attempt.state = 'unknown'
        if (error instanceof UnknownSubmissionError) { attempt.httpStatus = error.httpStatus; attempt.phase = error.phase }
      }
    } finally { if (current()) submitting.value = false }
  }
  async function openRun(id: string) {
    selectedRunId.value = id
    resetPagesFor(id)
    stopTracking(); clearResults(); error.value = ''; activeRun.value = null
    const version = generation
    try {
      const status = await api.status(id)
      if (version !== generation) return
      verifyRunIdentity(id, status)
      activeRun.value = status
      runs.value = [status, ...runs.value.filter(x => x.run_id !== id)]
      if (status.status === 'queued' || status.status === 'running') follow(id)
      else if (status.status === 'succeeded') await loadResults()
    } catch (e) { if (version === generation) error.value = publicError(e) }
  }
  async function selectMinute(timestamp: string) {
    const id = activeRun.value?.run_id
    if (!id) return
    const version = ++minuteGeneration; minute.value = null; error.value = ''
    try { const value = await api.minute(id, timestamp); if (version === minuteGeneration && activeRun.value?.run_id === id) minute.value = verifyRunIdentity(id, value) }
    catch (e) { if (version === minuteGeneration) error.value = publicError(e) }
  }
  async function openExample() {
    if (mode !== 'mock') return
    query.value = { page: 1, page_size: 100 }; alarmPage.value = 1
    await openRun('synthetic-succeeded')
  }
  async function compare(id: string) {
    const adapter = api, version = adapterGeneration
    const current = () => version === adapterGeneration && adapter === api
    error.value = ''
    try {
      const run = await adapter.status(id)
      if (!current()) return
      verifyRunIdentity(id, run)
      if (run.status !== 'succeeded') { error.value = '只可添加已完成的任务。'; return }
      const e = await adapter.evaluation(id)
      if (!current()) return
      verifyRunIdentity(id, e)
      comparisons.value = [...comparisons.value.filter(x => x.run.run_id !== id), { run, evaluation: e }]
    } catch (e) { if (current()) error.value = publicError(e) }
  }
  async function download(kind: ExportKind) {
    if (!activeRun.value || activeRun.value.status !== 'succeeded') return
    const id = activeRun.value.run_id
    try {
      const blob = await api.download(id, kind)
      const url = URL.createObjectURL(blob), link = document.createElement('a')
      link.href = url; link.download = `${id}-${kind}.${kind === 'scores' ? 'parquet' : 'json'}`; link.click()
      setTimeout(() => URL.revokeObjectURL(url), 1000)
    } catch (e) { error.value = publicError(e) }
  }
  async function changeScenario(scenario: Scenario) {
    setApi(createMockApi(scenario)); activeRun.value = null; runs.value = []; acceptedRunIds.value = []; comparisons.value = []; query.value = { page: 1, page_size: 100 }; alarmPage.value = 1
    await initialize()
  }
  return { mode, datasets, selectedDatasetId, acceptedRunIds, submissionAttempts, previousSourceSubmissions, currentSubmission, unknownSubmissions, selectedAcceptedId, activeRun, runs, series, alarms, evaluation, minute, comparisons, error, tracking, loading, submitting, query, alarmPage, busy, setApi, initialize, submit, openRun, openExample, stopTracking, loadResults, selectMinute, compare, download, changeScenario }
})
