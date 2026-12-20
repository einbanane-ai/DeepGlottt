import { describe, expect, it } from 'vitest'
import en from '../locales/en/app.json'
import { answerSpeech, commandWords, frontSpeech } from '../features/languages/components/HandsFree'

describe('hands-free review', () => {
  it('reads Japanese from the kana reading and other languages from the word', () => {
    expect(frontSpeech({ lang: 'ja', word: '様', reading: 'よう' })).toBe('よう')
    expect(frontSpeech({ lang: 'de', word: 'Haus', reading: undefined })).toBe('Haus')
  })

  it('says the first meaning without notes', () => {
    expect(answerSpeech({ glosses: [{ text: 'drawer (sliding box); compartment', tags: [], pos: 'noun' }] })).toBe('drawer')
    expect(answerSpeech({ glosses: [] })).toBe('')
  })

  it('turns the localised command words into lists', () => {
    const words = commandWords(key => (en as Record<string, string>)[key] ?? key)
    expect(words.good).toEqual(['good', 'yes', 'okay'])
    expect(words.again[0]).toBe('again')
    expect(Object.keys(words)).toEqual(['again', 'hard', 'good', 'easy', 'repeat', 'stop'])
  })
})
