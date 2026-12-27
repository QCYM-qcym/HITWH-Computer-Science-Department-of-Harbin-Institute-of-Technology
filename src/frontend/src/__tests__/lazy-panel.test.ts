import { mount, flushPromises } from '@vue/test-utils'
import { defineComponent, h, onMounted, type Component } from 'vue'
import { afterEach, describe, expect, it, vi } from 'vitest'
import LazyPanel from '../components/LazyPanel.vue'

const widget = (text: string) => ({ default: defineComponent(() => () => h('p', text)) })
function deferred() { let resolve!: (value: { default: Component }) => void; const promise = new Promise<{ default: Component }>(done => { resolve = done }); return { promise, resolve } }
afterEach(() => vi.useRealTimers())

describe('lazy panel boundaries', () => {
  it('shows a Chinese loading state and forwards props and events after loading', async () => {
    const pending = deferred(), navigate = vi.fn()
    const app = mount(LazyPanel, { props: { loader: () => pending.promise, label: '检测任务' }, attrs: { title: '会话记录', onNavigate: navigate } })
    expect(app.get('[role="status"]').text()).toContain('正在载入检测任务')
    pending.resolve({ default: defineComponent({ props: ['title'], emits: ['navigate'], setup: (props, { emit }) => () => h('button', { onClick: () => emit('navigate', 'analysis') }, props.title) }) })
    await flushPromises(); await app.get('button').trigger('click')
    expect(app.text()).toBe('会话记录'); expect(navigate).toHaveBeenCalledWith('analysis')
    app.unmount()
  })
  it('catches chunk failure without exposing URLs and retries without reloading the session', async () => {
    const loader = vi.fn().mockRejectedValueOnce(new Error('http://private/asset.js')).mockResolvedValueOnce(widget('任务页面'))
    const app = mount(LazyPanel, { props: { loader, label: '检测任务' } }); await flushPromises()
    expect(app.get('[role="alert"]').text()).toContain('检查网络后重试')
    expect(app.text()).not.toContain('private')
    await app.get('button').trigger('click'); await flushPromises()
    expect(app.text()).toBe('任务页面'); expect(loader).toHaveBeenCalledTimes(2)
    app.unmount()
  })
  it('does not mount a component whose import resolves after unmount', async () => {
    const pending = deferred(), mounted = vi.fn()
    const app = mount(LazyPanel, { props: { loader: () => pending.promise, label: '曲线' } })
    app.unmount()
    pending.resolve({ default: defineComponent({ setup() { onMounted(mounted); return () => h('p', 'late') } }) })
    await flushPromises(); expect(mounted).not.toHaveBeenCalled()
  })
  it('ignores an earlier page import that resolves after a quick switch', async () => {
    const pending = deferred()
    const app = mount(LazyPanel, { props: { loader: () => pending.promise, label: '数据' } })
    await app.setProps({ loader: () => Promise.resolve(widget('当前任务')), label: '任务' }); await flushPromises()
    pending.resolve(widget('旧数据')); await flushPromises()
    expect(app.text()).toBe('当前任务')
    app.unmount()
  })
  it('offers retry after a timeout and ignores the expired import result', async () => {
    vi.useFakeTimers()
    const pending = deferred(), loader = vi.fn().mockReturnValueOnce(pending.promise).mockResolvedValueOnce(widget('已重试'))
    const app = mount(LazyPanel, { props: { loader, label: '分析曲线', kind: 'chart' } })
    await vi.advanceTimersByTimeAsync(15000)
    expect(app.get('[role="alert"]').text()).toContain('分析曲线未能载入')
    pending.resolve(widget('过期')); await flushPromises()
    expect(app.text()).not.toContain('过期')
    await app.get('button').trigger('click'); await flushPromises()
    expect(app.text()).toBe('已重试')
    app.unmount(); expect(vi.getTimerCount()).toBe(0)
  })
})
