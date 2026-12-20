import { describe, expect, it } from 'vitest'
import { gradeForm, normalizeForm } from '@/features/languages/components/FormsTrainer'

describe('forms trainer grading', () => {
  it('ignores spacing and capitals', () => {
    expect(normalizeForm('  Habe   GEMACHT ')).toBe('habe gemacht')
    expect(gradeForm(' HAT ', ['hat'])).toEqual({ correct: true, close: false })
  })

  it('accepts every listed form', () => {
    expect(gradeForm('Hause', ['Haus', 'Hause']).correct).toBe(true)
    expect(gradeForm('かいて', ['書いて', 'かいて']).correct).toBe(true)
  })

  it('counts missing accents as wrong but close', () => {
    expect(gradeForm('est alle', ['est allé'])).toEqual({ correct: false, close: true })
    expect(gradeForm('est venu', ['est allé'])).toEqual({ correct: false, close: false })
  })
})
