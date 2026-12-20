import { describe, expect, it } from 'vitest'
import { stripNotes } from '../features/languages/components/LanguagePage'

describe('word list meanings', () => {
  it('drops bracketed notes, nested ones too', () => {
    expect(stripNotes('I (first-person (subject) pronoun)')).toBe('I')
    expect(stripNotes('(with a predicate adjective) to be')).toBe('to be')
    expect(stripNotes('[with dative] in, inside')).toBe('in, inside')
    expect(stripNotes('house')).toBe('house')
  })
})
