import { describe, expect, it } from 'vitest'
import { applyEdit, asField, deleteBack, fieldNear, insertText, KEYBOARDS, markBefore, markKana, shifted } from '@/features/languages/lib/keyboards'

describe('layouts', () => {
  const has = (lang: keyof typeof KEYBOARDS, letters: string) => {
    const all = KEYBOARDS[lang].rows.flat()
    return [...letters].filter(letter => !all.includes(letter))
  }
  it('has every letter each language needs', () => {
    const abc = 'abcdefghijklmnopqrstuvwxyz'
    expect(has('de', abc + 'äöüß')).toEqual([])
    expect(has('fr', abc + 'éèêëàâçîïôùûœ')).toEqual([])
    expect(has('pl', abc + 'ąćęłńóśźż')).toEqual([])
    expect(has('nl', abc + 'éëïóöü')).toEqual([])
    expect(KEYBOARDS.ja.rows.flat().filter(Boolean)).toHaveLength(46)
  })
  it('shows no key twice', () => {
    for (const { rows, left, right } of Object.values(KEYBOARDS)) {
      const all = [...rows.flat(), ...left, ...right].filter(Boolean)
      expect(new Set(all).size).toBe(all.length)
    }
  })
  it('shifts to capitals, the capital ß and katakana', () => {
    expect(['ä', 'ł', 'ß', 'あ', 'ー'].map(shifted)).toEqual(['Ä', 'Ł', 'ẞ', 'ア', 'ー'])
  })
})

describe('editing', () => {
  it('types over the selection and respects the length limit', () => {
    expect(insertText('schon', 2, 5, 'ö')).toEqual({ value: 'scö', caret: 3 })
    expect(insertText('abc', 3, 3, 'd', 3)).toEqual({ value: 'abc', caret: 3 })
    expect(insertText('abc', 0, 3, 'd', 3)).toEqual({ value: 'd', caret: 1 })
  })
  it('deletes a selection or one whole character', () => {
    expect(deleteBack('größe', 0, 2)).toEqual({ value: 'öße', caret: 0 })
    expect(deleteBack('a😀b', 3, 3)).toEqual({ value: 'ab', caret: 1 })
    expect(deleteBack('a', 0, 0)).toEqual({ value: 'a', caret: 0 })
  })
  it('steps kana through marks and small forms', () => {
    expect(['は', 'ば', 'ぱ', 'つ', 'や', 'カ', 'ウ', 'ん'].map(markKana)).toEqual(['ば', 'ぱ', 'は', 'っ', 'ゃ', 'ガ', 'ゥ', 'ん'])
    expect(markBefore('がつこう', 2)).toEqual({ value: 'がっこう', caret: 2 })
  })
})

describe('fields', () => {
  it('serves fields in a language with a keyboard, near its button', () => {
    document.body.innerHTML = '<form><input id="off" lang="de" disabled><input id="de" lang="de"><p><button></button></p></form><input id="en" lang="en"><input id="search" data-keyboard="pl">'
    const get = (id: string) => document.getElementById(id)
    expect(asField(get('de'))).toBe(get('de'))
    expect(asField(get('off'))).toBeNull()
    expect(asField(get('en'))).toBeNull()
    expect(asField(get('search'))).toBe(get('search'))
    expect(fieldNear(document.querySelector('button')!)).toBe(get('de'))
  })
  it('announces the change as typing does', () => {
    const field = document.createElement('input')
    let heard = ''
    field.addEventListener('input', () => { heard = field.value })
    applyEdit(field, { value: 'für', caret: 2 })
    expect(heard).toBe('für')
    expect(field.selectionStart).toBe(2)
  })
})
