import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import RunStages from '../components/RunStages.vue'

describe('task stage evidence', () => {
  it('does not present an accepted ID as confirmed queued or running', () => {
    const app = mount(RunStages, { props: { status: 'accepted' } })
    expect(app.get('[aria-current="step"]').text()).toBe('已受理')
    expect(app.findAll('.done')).toHaveLength(0)
    app.unmount()
  })
  it('does not infer a completed execution history from a failed terminal status', () => {
    const app = mount(RunStages, { props: { status: 'failed' } })
    expect(app.get('[aria-current="step"]').text()).toBe('失败')
    expect(app.findAll('.done').map(x => x.text())).toEqual(['已提交'])
    expect(app.text()).not.toContain('完成')
    app.unmount()
  })
})
