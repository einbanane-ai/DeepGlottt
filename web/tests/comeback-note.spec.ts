import { describe, expect, it } from 'vitest'
import { showComeback } from '../features/languages/components/ComebackNote'

const base = { away_days: null, due: 0, minutes: 0, backlog_limit: 50, catching_up: false, days_to_clear: 0, keep_new_words: false, new_paused: false }

describe('comeback note', () => {
  it('shows after a break or with a pile, never with nothing due', () => {
    expect(showComeback(undefined)).toBe(false)
    expect(showComeback(base)).toBe(false)
    expect(showComeback({ ...base, due: 12 })).toBe(false) // an ordinary day
    expect(showComeback({ ...base, due: 12, away_days: 9 })).toBe(true)
    expect(showComeback({ ...base, due: 80, catching_up: true })).toBe(true)
    expect(showComeback({ ...base, away_days: 9 })).toBe(false) // back, but nothing waited
  })
})
