import type { LangCode } from '../api'

/** One letter or letter pair whose sound a learner has to know: [letters, IPA, word, meaning]. */
export type Sound = [string, string, string, string]
export type Alphabet = { letters: string; sounds: Sound[] }

const LATIN = 'a b c d e f g h i j k l m n o p q r s t u v w x y z'

/** Japanese has its own track (ScriptTrack). */
export const ALPHABETS: Partial<Record<LangCode, Alphabet>> = {
  pl: {
    letters: 'a ą b c ć d e ę f g h i j k l ł m n ń o ó p r s ś t u w y z ź ż',
    sounds: [
      ['ą', 'ɔ̃', 'mąż', 'husband'], ['ę', 'ɛ̃', 'mięso', 'meat'], ['ó', 'u', 'góra', 'mountain'], ['y', 'ɨ', 'syn', 'son'],
      ['ł', 'w', 'mały', 'small'], ['w', 'v', 'woda', 'water'], ['j', 'j', 'ja', 'I'], ['c', 'ts', 'co', 'what'],
      ['ch, h', 'x', 'chleb', 'bread'], ['ć, ci', 'tɕ', 'ciasto', 'cake'], ['ś, si', 'ɕ', 'środa', 'Wednesday'], ['ź, zi', 'ʑ', 'źle', 'badly'],
      ['ń, ni', 'ɲ', 'koń', 'horse'], ['cz', 'tʂ', 'czas', 'time'], ['sz', 'ʂ', 'szkoła', 'school'], ['ż, rz', 'ʐ', 'żona', 'wife'],
      ['dz', 'dz', 'dzwon', 'bell'], ['dź, dzi', 'dʑ', 'dzień', 'day'], ['dż', 'dʐ', 'dżem', 'jam'], ['szcz', 'ʂtʂ', 'szczęście', 'happiness'],
    ],
  },
  de: {
    letters: `${LATIN} ä ö ü ß`,
    sounds: [
      ['ä', 'ɛ', 'Äpfel', 'apples'], ['ö', 'øː', 'schön', 'beautiful'], ['ü', 'yː', 'Tür', 'door'], ['ß', 's', 'Straße', 'street'],
      ['ei', 'aɪ̯', 'mein', 'my'], ['ie', 'iː', 'Liebe', 'love'], ['eu, äu', 'ɔʏ̯', 'heute', 'today'], ['-er', 'ɐ', 'Mutter', 'mother'],
      ['ch (ich)', 'ç', 'ich', 'I'], ['ch (ach)', 'x', 'Buch', 'book'], ['sch', 'ʃ', 'Schule', 'school'], ['st-, sp-', 'ʃt, ʃp', 'Stadt', 'city'],
      ['s-', 'z', 'Sonne', 'sun'], ['z', 'ts', 'Zeit', 'time'], ['v', 'f', 'Vater', 'father'], ['w', 'v', 'Wasser', 'water'],
      ['j', 'j', 'ja', 'yes'], ['r', 'ʁ', 'rot', 'red'], ['pf', 'pf', 'Pferd', 'horse'], ['qu', 'kv', 'Quelle', 'source'],
    ],
  },
  fr: {
    letters: LATIN,
    sounds: [
      ['é', 'e', 'été', 'summer'], ['è, ê', 'ɛ', 'mère', 'mother'], ['ç', 's', 'garçon', 'boy'], ['u', 'y', 'lune', 'moon'],
      ['ou', 'u', 'rouge', 'red'], ['eu', 'ø', 'deux', 'two'], ['oi', 'wa', 'moi', 'me'], ['au, eau', 'o', 'eau', 'water'],
      ['an, en', 'ɑ̃', 'enfant', 'child'], ['on', 'ɔ̃', 'bon', 'good'], ['in, ain', 'ɛ̃', 'pain', 'bread'], ['ch', 'ʃ', 'chat', 'cat'],
      ['j, ge', 'ʒ', 'jour', 'day'], ['gn', 'ɲ', 'montagne', 'mountain'], ['qu', 'k', 'quatre', 'four'], ['r', 'ʁ', 'rue', 'street'],
      ['ill', 'ij', 'fille', 'girl'], ['h', '–', 'homme', 'man'],
    ],
  },
  nl: {
    letters: LATIN,
    sounds: [
      ['g, ch', 'x', 'goed', 'good'], ['sch', 'sx', 'school', 'school'], ['ui', 'œy̯', 'huis', 'house'], ['ij, ei', 'ɛi̯', 'tijd', 'time'],
      ['eu', 'øː', 'neus', 'nose'], ['oe', 'u', 'boek', 'book'], ['ou, au', 'ʌu̯', 'oud', 'old'], ['uu', 'y', 'muur', 'wall'],
      ['u', 'ʏ', 'bus', 'bus'], ['aa', 'aː', 'maan', 'moon'], ['ee', 'eː', 'zee', 'sea'], ['oo', 'oː', 'boom', 'tree'],
      ['ie', 'i', 'fiets', 'bicycle'], ['w', 'ʋ', 'water', 'water'], ['j', 'j', 'ja', 'yes'], ['-en', 'ə(n)', 'lopen', 'to walk'],
    ],
  },
}
