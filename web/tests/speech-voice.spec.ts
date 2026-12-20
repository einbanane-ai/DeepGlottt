import { describe, expect, it } from 'vitest'
import { pickVoice } from '@/features/languages/lib/speech'

const voice = (name: string, lang: string, localService = true) =>
  ({ name, lang, localService, default: false, voiceURI: name }) as SpeechSynthesisVoice

describe('pickVoice', () => {
  it('prefers an on-device voice for the exact locale', () => {
    const voices = [voice('Google Deutsch', 'de-DE', false), voice('Anna', 'de-DE'), voice('Swiss', 'de-CH'), voice('Kyoko', 'ja-JP')]
    expect(pickVoice(voices, 'de')?.name).toBe('Anna')
    expect(pickVoice(voices, 'ja')?.name).toBe('Kyoko')
  })

  it('skips the robotic character voices macOS ships for every language', () => {
    const voices = [
      voice('Eddy (German (Germany))', 'de-DE'),
      voice('Grandpa (German (Germany))', 'de-DE'),
      { ...voice('Flo', 'de-DE'), voiceURI: 'com.apple.eloquence.de-DE.Flo' } as SpeechSynthesisVoice,
      voice('Anna', 'de-DE'),
    ]
    expect(pickVoice(voices, 'de')?.name).toBe('Anna')
    // Even a robotic voice beats none.
    expect(pickVoice([voice('Shelley (French (France))', 'fr-FR')], 'fr')?.name).toBe('Shelley (French (France))')
  })

  it('prefers a downloaded premium or enhanced voice, and neural online voices over compact ones', () => {
    const voices = [voice('Anna', 'de-DE'), voice('Anna (Premium)', 'de-DE'), voice('Markus (Enhanced)', 'de-DE')]
    expect(pickVoice(voices, 'de')?.name).toBe('Anna (Premium)')
    expect(pickVoice([voice('Anna', 'de-DE'), voice('Microsoft Katja Online (Natural) - German (Germany)', 'de-DE', false)], 'de')?.name).toContain('Katja')
  })

  it('falls back to a regional voice and returns nothing for a missing language', () => {
    expect(pickVoice([voice('Amélie', 'fr_CA')], 'fr')?.name).toBe('Amélie')
    expect(pickVoice([voice('Anna', 'de-DE')], 'pl')).toBeUndefined()
  })
})
