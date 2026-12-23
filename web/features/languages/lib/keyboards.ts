/** On-screen keyboards: the national layouts, kana, and the text editing behind the keys. */
import { browserStorage } from '@/shared/storage'
import type { LangCode } from '../api'

export interface Layout {
  rows: string[][]
  /** Punctuation left and right of the space bar. */
  left: string[]
  right: string[]
  /** Kana has no capitals: it switches between hiragana and katakana instead. */
  kana?: boolean
}

const keys = (row: string) => row.split(' ').map(key => (key === '_' ? '' : key))
const QWERTY = ['q w e r t y u i o p', 'a s d f g h j k l', 'z x c v b n m']
const latin = (rows: string[], right = ["'", '-', '?', '!']): Layout => ({ rows: rows.map(keys), left: [',', '.'], right })

export const KEYBOARDS: Record<LangCode, Layout> = {
  de: latin(['q w e r t z u i o p ü', 'a s d f g h j k l ö ä', 'y x c v b n m ß']),
  fr: latin(['é è à ç ù ê â î ô û', 'a z e r t y u i o p', 'q s d f g h j k l m', 'w x c v b n ë ï œ']),
  pl: latin(['ą ć ę ł ń ó ś ź ż', ...QWERTY]),
  nl: latin(['é ë è ê ï í ó ö ü á', ...QWERTY]),
  ja: {
    rows: [
      'あ か さ た な は ま や ら わ',
      'い き し ち に ひ み _ り _',
      'う く す つ ぬ ふ む ゆ る を',
      'え け せ て ね へ め _ れ _',
      'お こ そ と の ほ も よ ろ ん',
    ].map(keys),
    left: ['ー', '、'],
    right: ['。', '？'],
    kana: true,
  },
}

export const hasKeyboard = (lang: string | null | undefined): lang is LangCode => !!lang && Object.hasOwn(KEYBOARDS, lang)

const KATAKANA = 0x60
const isHiragana = (char: string) => char >= 'ぁ' && char <= 'ゖ'
const isKatakana = (char: string) => char >= 'ァ' && char <= 'ヶ'
const shiftKana = (char: string, by: number) => String.fromCharCode(char.charCodeAt(0) + by)

/** The key with shift held: a capital letter, or katakana on the kana keyboard. */
export function shifted(key: string): string {
  if (isHiragana(key)) return shiftKana(key, KATAKANA)
  return key === 'ß' ? 'ẞ' : key.toUpperCase()
}

// Each kana steps to the next in its group: か → が → か, は → ば → ぱ → は, つ → っ → づ → つ.
const CYCLES = [
  ...'かが きぎ くぐ けげ こご さざ しじ すず せぜ そぞ ただ ちぢ てで とど'.split(' '),
  ...'はばぱ ひびぴ ふぶぷ へべぺ ほぼぽ つっづ あぁ いぃ うぅゔ えぇ おぉ やゃ ゆゅ よょ'.split(' '),
]
const NEXT_KANA = new Map(CYCLES.flatMap(group => [...group].map((char, i) => [char, group[(i + 1) % group.length]] as const)))

/** Voiced marks and small kana, applied to a letter already typed (as on Japanese phones). */
export function markKana(char: string): string {
  if (isKatakana(char)) {
    const next = NEXT_KANA.get(shiftKana(char, -KATAKANA))
    return next ? shiftKana(next, KATAKANA) : char
  }
  return NEXT_KANA.get(char) ?? char
}

export interface Edit { value: string; caret: number }

/** Type `text` over the selection; unchanged when it would pass maxLength (-1: no limit). */
export function insertText(value: string, start: number, end: number, text: string, maxLength = -1): Edit {
  const next = value.slice(0, start) + text + value.slice(end)
  if (maxLength >= 0 && next.length > maxLength && next.length > value.length) return { value, caret: end }
  return { value: next, caret: start + text.length }
}

/** Delete the selection, or the whole character before the caret. */
export function deleteBack(value: string, start: number, end: number): Edit {
  if (start !== end) return insertText(value, start, end, '')
  const last = Array.from(value.slice(0, start)).pop() ?? ''
  return insertText(value, start - last.length, start, '')
}

export function markBefore(value: string, caret: number): Edit {
  if (!caret) return { value, caret }
  return insertText(value, caret - 1, caret, markKana(value[caret - 1]))
}

// ---------- which field, and is the keyboard on ----------

export type Field = HTMLInputElement | HTMLTextAreaElement

const FIELDS = 'textarea[lang], input[lang], input[data-keyboard]'

export const fieldLang = (field: Field) => field.dataset.keyboard ?? field.lang

export function asField(target: Element | null): Field | null {
  if (!target?.matches(FIELDS)) return null
  const field = target as Field
  return !field.disabled && hasKeyboard(fieldLang(field)) ? field : null
}

/** The field a keyboard button belongs to: the first usable one in the closest block around it. */
export function fieldNear(button: Element): Field | null {
  for (let block = button.parentElement; block; block = block.parentElement) {
    for (const found of block.querySelectorAll(FIELDS)) {
      const field = asField(found)
      if (field) return field
    }
  }
  return null
}

/** Change a React-controlled field the way typing does. */
export function applyEdit(field: Field, edit: Edit) {
  const proto = field instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype
  Object.getOwnPropertyDescriptor(proto, 'value')?.set?.call(field, edit.value)
  field.setSelectionRange(edit.caret, edit.caret)
  field.dispatchEvent(new Event('input', { bubbles: true }))
}

const STORAGE_KEY = 'deepglottt.keyboard'
const listeners = new Set<() => void>()
let on: boolean | null = null

export const keyboard = {
  isOn(): boolean {
    on ??= browserStorage.readRaw('local', STORAGE_KEY) === '1'
    return on
  },
  set(value: boolean) {
    on = value
    browserStorage.writeRaw('local', STORAGE_KEY, value ? '1' : '0')
    listeners.forEach(listener => listener())
  },
  subscribe(listener: () => void) {
    listeners.add(listener)
    return () => { listeners.delete(listener) }
  },
}
