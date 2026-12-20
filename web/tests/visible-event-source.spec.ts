import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { visibleEventSource } from '../lib/visible-event-source'

class FakeSource {
  static made: FakeSource[] = []
  closed = false
  onmessage: ((e: MessageEvent) => void) | null = null
  onopen: (() => void) | null = null
  onerror: (() => void) | null = null
  constructor(public url: string) {
    FakeSource.made.push(this)
  }
  close() {
    this.closed = true
  }
}

let hidden = false
function setHidden(value: boolean) {
  hidden = value
  document.dispatchEvent(new Event('visibilitychange'))
}

describe('visibleEventSource', () => {
  beforeEach(() => {
    FakeSource.made = []
    hidden = false
    vi.stubGlobal('EventSource', FakeSource)
    Object.defineProperty(document, 'hidden', { configurable: true, get: () => hidden })
  })
  afterEach(() => vi.unstubAllGlobals())

  it('closes while the page is hidden and reopens, catching up, when it is back', () => {
    const resume = vi.fn()
    const message = vi.fn()
    const source = visibleEventSource('/api/x/stream', { onMessage: message, onResume: resume })
    expect(source.supported).toBe(true)
    expect(FakeSource.made).toHaveLength(1)
    FakeSource.made[0].onmessage?.(new MessageEvent('message', { data: '{}' }))
    expect(message).toHaveBeenCalledOnce()

    setHidden(true)
    expect(FakeSource.made[0].closed).toBe(true)
    setHidden(false)
    expect(FakeSource.made).toHaveLength(2)
    expect(FakeSource.made[1].closed).toBe(false)
    expect(resume).toHaveBeenCalledOnce()

    source.stop()
    expect(FakeSource.made[1].closed).toBe(true)
    setHidden(true)
    setHidden(false)
    expect(FakeSource.made).toHaveLength(2) // stopped: no more reopening
  })

  it('does not open in a tab that starts hidden', () => {
    hidden = true
    visibleEventSource('/api/x/stream', { onMessage: () => {} })
    expect(FakeSource.made).toHaveLength(0)
    setHidden(false)
    expect(FakeSource.made).toHaveLength(1)
  })
})
