import { describe, expect, it } from 'vitest'
import { splitParagraph } from '@/features/languages/components/GradedReading'
import type { GlossaryEntry } from '@/features/languages/api'

const entry = (form: string): GlossaryEntry => ({ form, lemma: form, meaning: form, lexeme_id: null, status: null })

describe('graded reading word splitting', () => {
  it('matches whole words only in spaced languages', () => {
    const pieces = splitParagraph('Das Haus und das Haustier.', [entry('Haus')], 'de')
    expect(pieces.filter(p => p.entry).map(p => p.text)).toEqual(['Haus'])
    expect(pieces.map(p => p.text).join('')).toBe('Das Haus und das Haustier.')
  })

  it('prefers the longest form and never overlaps', () => {
    const pieces = splitParagraph('Ich gehe nach Hause.', [entry('nach'), entry('nach Hause')], 'de')
    expect(pieces.filter(p => p.entry).map(p => p.text)).toEqual(['nach Hause'])
  })

  it('handles accents next to word boundaries', () => {
    const pieces = splitParagraph('Je vais à l’école.', [entry('école'), entry('à')], 'fr')
    expect(pieces.filter(p => p.entry).map(p => p.text)).toEqual(['à', 'école'])
  })

  it('matches inside Japanese text but skips lone kana particles', () => {
    const pieces = splitParagraph('毎日うちで料理します。', [entry('料理'), entry('で'), entry('毎日')], 'ja')
    expect(pieces.filter(p => p.entry).map(p => p.text)).toEqual(['毎日', '料理'])
  })
})
