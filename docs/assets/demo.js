// The website demo: a short review session with real DeepGlottt cards.
// Same steps as the app's scheduler (FSRS) for a new card: Again 1m, Hard 6m, Good 10m, Easy 8d;
// a card seen once already: Again 1m, Hard 10m, Good 2d, Easy 4d. Under a day = back this session.

const LANGS = {
  de: { color: '#d4a72c', hello: 'Hallo!', bcp: 'de-DE' },
  fr: { color: '#4f7fd6', hello: 'Bonjour !', bcp: 'fr-FR' },
  pl: { color: '#d9534f', hello: 'Cześć!', bcp: 'pl-PL' },
  ja: { color: '#c2477a', hello: 'こんにちは！', bcp: 'ja-JP' },
  nl: { color: '#e8772e', hello: 'Hallo!', bcp: 'nl-NL' },
}
const NAMES = { en: 'English', de: 'German', fr: 'French', pl: 'Polish', ja: 'Japanese', nl: 'Dutch', la: 'Latin' }
const STEPS = {
  new: [['Again', '1m', true], ['Hard', '6m', true], ['Good', '10m', true], ['Easy', '8d', false]],
  learning: [['Again', '1m', true], ['Hard', '10m', true], ['Good', '2d', false], ['Easy', '4d', false]],
}
const BODY = ['#d4a72c', '#4f7fd6', '#d9534f', '#c2477a']

// ── Glotti ─────────────────────────────────────────────────────────────
function petSvg(mood) {
  const eyes =
    mood === 'happy'
      ? '<g stroke="#1b1b1f" stroke-width="3.5" stroke-linecap="round" fill="none"><path d="M43 64 q7 -9 14 0"/><path d="M71 64 q7 -9 14 0"/></g>'
      : mood === 'sad'
        ? '<g fill="#1b1b1f"><ellipse cx="50" cy="63" rx="5" ry="6"/><ellipse cx="78" cy="63" rx="5" ry="6"/><path d="M42 54 l14 4 M86 54 l-14 4" stroke="#1b1b1f" stroke-width="3" stroke-linecap="round"/></g>'
        : '<g class="blink" fill="#1b1b1f"><ellipse cx="50" cy="62" rx="5.5" ry="6.5"/><ellipse cx="78" cy="62" rx="5.5" ry="6.5"/><circle cx="52" cy="59" r="1.8" fill="#fff"/><circle cx="80" cy="59" r="1.8" fill="#fff"/></g>'
  const mouth =
    mood === 'sad'
      ? '<path d="M54 84 q10 -8 20 0" stroke="#1b1b1f" stroke-width="3" fill="none" stroke-linecap="round"/>'
      : `<path d="M52 78 q12 12 24 0" stroke="#1b1b1f" stroke-width="3.5" fill="${mood === 'happy' ? '#e35d6a' : 'none'}" stroke-linecap="round"/>`
  return `<g class="body">
    <ellipse cx="64" cy="118" rx="34" ry="5" fill="#000" opacity="0.22"/>
    <g opacity="${mood === 'sad' ? 0.78 : 0.95}">
      <circle cx="64" cy="50" r="34" fill="${BODY[0]}"/><circle cx="84" cy="70" r="34" fill="${BODY[1]}" opacity="0.85"/>
      <circle cx="64" cy="86" r="30" fill="${BODY[2]}" opacity="0.85"/><circle cx="44" cy="70" r="34" fill="${BODY[3]}" opacity="0.85"/>
    </g>
    <ellipse cx="64" cy="72" rx="34" ry="30" fill="#fff" opacity="0.2"/>
    <circle cx="38" cy="76" r="6" fill="#ff8a9a" opacity="${mood === 'sad' ? 0.2 : 0.55}"/><circle cx="90" cy="76" r="6" fill="#ff8a9a" opacity="${mood === 'sad' ? 0.2 : 0.55}"/>
    ${eyes}${mouth}
    ${mood === 'sad' ? '<path d="M84 70 q3 6 0 10 q-3 -4 0 -10" fill="#7cc4ff"/>' : ''}
  </g>`
}
function setPet(el, mood, motion) {
  el.innerHTML = petSvg(mood)
  el.classList.remove('hop', 'sad')
  if (motion) {
    void el.getBoundingClientRect()
    el.classList.add(motion)
  }
}
document.querySelectorAll('[data-pet]').forEach(el => setPet(el, 'content'))
const heroPet = document.querySelector('.hero-pet [data-pet]')
heroPet?.addEventListener('click', () => setPet(heroPet, 'happy', 'hop'))

const greetings = ['Hallo! Bonjour! Cześć! こんにちは!', 'Every word you know helps with the next one.', 'Five minutes a day. I keep count.', 'Hoi! Psst: Dutch “mond” means mouth.']
const bubble = document.getElementById('hero-bubble')
let greet = 0
setInterval(() => {
  if (!bubble || document.hidden) return
  greet = (greet + 1) % greetings.length
  bubble.textContent = greetings[greet]
}, 5000)

// ── Helpers ─────────────────────────────────────────────────────────────
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c])

function rubyHtml(text, ruby) {
  if (!ruby?.length) return esc(text)
  let rest = text
  let out = ''
  for (const [base, reading] of ruby) {
    const at = rest.indexOf(base)
    if (at < 0) continue
    out += esc(rest.slice(0, at)) + `<ruby>${esc(base)}<rt>${esc(reading)}</rt></ruby>`
    rest = rest.slice(at + base.length)
  }
  return out + esc(rest)
}

function linkHtml(link) {
  const lang = NAMES[link.lang] || link.lang
  const term = `<b lang="${esc(link.lang)}">${esc(link.term)}</b>`
  const gloss = link.gloss ? ` (“${esc(link.gloss)}”)` : ''
  switch (link.kind) {
    case 'false_friend':
      return ['False friend', `Not ${lang} ${term}: that one means “${esc(link.gloss || '…')}”.`]
    case 'cognate':
      return link.lang === 'en' ? ['Looks like', `English ${term}${link.same ? ', same meaning' : ''}.`] : ['Cousin', `${lang} ${term}${gloss}.`]
    case 'shared':
      return ['Shared', `Also in ${lang}: ${term}${gloss}.`]
    case 'borrowed':
      return ['Borrowed', `From ${lang} ${term}${gloss}.`]
    case 'look_alike':
      return ['Look-alike', `${lang} ${term}${gloss} only looks the same.`]
    default:
      return ['Link', `${lang} ${term}`]
  }
}

// ── The session ───────────────────────────────────────────────────────
const cardEl = document.getElementById('card')
const controls = document.getElementById('controls')
const picker = document.getElementById('picker')
const demoPet = document.getElementById('demo-pet')
const says = document.getElementById('pet-says')
let deck = null
let state = null

function say(text, mood = 'content', motion) {
  says.textContent = text
  setPet(demoPet, mood, motion)
}

function start(code) {
  const lang = deck[code]
  state = { code, queue: lang.cards.map(c => ({ ...c, step: 'new' })), revealed: false, reviewed: 0, again: 0, learned: 0 }
  for (const b of picker.querySelectorAll('button')) b.setAttribute('aria-checked', String(b.dataset.code === code))
  cardEl.style.setProperty('--accent', LANGS[code].color)
  say(`${LANGS[code].hello} ${lang.cards.length} new ${lang.name} words. Say the meaning, then flip.`, 'content', 'hop')
  render()
}

function stats() {
  document.getElementById('st-reviewed').textContent = state.reviewed
  document.getElementById('st-acc').textContent = state.reviewed ? `${Math.round(((state.reviewed - state.again) / state.reviewed) * 100)}%` : '–'
  document.getElementById('st-left').textContent = state.queue.length
}

function render() {
  stats()
  const card = state.queue[0]
  cardEl.classList.remove('enter')
  void cardEl.offsetWidth
  cardEl.classList.add('enter')
  if (!card) {
    const acc = state.reviewed ? Math.round(((state.reviewed - state.again) / state.reviewed) * 100) : 0
    cardEl.innerHTML = `<div class="done"><svg class="pet" viewBox="0 0 128 128" style="width:110px" aria-hidden="true">${petSvg('happy')}</svg>
      <h3>All caught up</h3><p>${state.learned} new words learned, ${acc}% remembered. In the app they'd be back in 2 to 8 days, just before you'd forget.</p></div>`
    controls.innerHTML = `<button class="btn primary" id="again-btn">Practise again</button><a class="btn" href="#get">Get DeepGlottt</a>`
    document.getElementById('again-btn').onclick = () => start(state.code)
    say('Well done! That was a real session. I\'m full now.', 'happy', 'hop')
    return
  }
  const lang = deck[state.code]
  const art = card.article ? `<span class="art">${esc(card.article)}</span>` : ''
  const word = card.lang === 'ja' ? rubyHtml(card.word, card.ruby) : esc(card.word)
  const front = `
    <span class="tagline">${card.step === 'new' ? 'New' : 'Again'}</span>
    <span class="rank">#${card.rank}</span>
    <div class="word" lang="${card.lang}">${art}${word}</div>
    <div class="chips">${card.pos ? `<span class="chip">${esc(card.pos)}</span>` : ''}${card.romanization && card.lang === 'ja' ? `<span class="chip">${esc(card.romanization)}</span>` : ''}</div>`
  if (!state.revealed) {
    cardEl.innerHTML = front
    cardEl.setAttribute('aria-label', `${lang.name} word: ${card.article ? card.article + ' ' : ''}${card.word}`)
    controls.innerHTML = `<button class="btn primary show" id="show">Show answer <kbd>Space</kbd></button>`
    document.getElementById('show').onclick = reveal
    return
  }
  const links = card.links.map(link => {
    const [label, text] = linkHtml(link)
    return `<div class="link ${esc(link.kind)}"><span class="k">${label}</span><span>${text}</span></div>`
  }).join('')
  const example = card.example
    ? `<div class="example" lang="${card.lang}">${card.lang === 'ja' ? rubyHtml(card.example, card.example_ruby) : esc(card.example)}<span class="tr" lang="en">${esc(card.translation)}</span></div>`
    : ''
  cardEl.innerHTML = `${front}
    <div class="back">
      <div class="meaning">${esc(card.meaning)}</div>
      <div class="ipa">${card.ipa ? `<span>${esc(card.ipa)}</span>` : ''}<button class="play" type="button" id="play">▶ Listen</button></div>
      ${example}
      ${links ? `<div class="links">${links}</div>` : ''}
    </div>`
  document.getElementById('play').onclick = () => listen(card)
  const steps = STEPS[card.step]
  controls.innerHTML = `<div class="rate">${steps.map(([label, when], i) => `<button class="r${i + 1}" data-r="${i + 1}"><span>${label} <kbd>${i + 1}</kbd></span><small>${when}</small></button>`).join('')}</div>`
  controls.querySelectorAll('[data-r]').forEach(b => (b.onclick = () => rate(Number(b.dataset.r))))
}

function reveal() {
  if (!state?.queue[0] || state.revealed) return
  state.revealed = true
  render()
  controls.querySelector('[data-r="3"]')?.focus({ preventScroll: true })
}

function rate(r) {
  if (!state?.revealed) return
  const card = state.queue.shift()
  const [, , again] = STEPS[card.step][r - 1]
  state.reviewed += 1
  if (r === 1) state.again += 1
  if (again) {
    // Back later in this session (like the app's learning steps).
    const next = { ...card, step: 'learning' }
    state.queue.splice(Math.min(state.queue.length, r === 1 ? 2 : 4), 0, next)
  } else {
    state.learned += 1
  }
  const false_friend = card.links.some(l => l.kind === 'false_friend')
  if (r === 1) say(`No worries: “${card.word}” comes back in a minute.`, 'sad', 'sad')
  else if (r === 4) say('Easy! See you in 8 days, then.', 'happy', 'hop')
  else if (false_friend) say('Careful with that one: it has a false friend.', 'content')
  else if (card.links.length) say('See? You knew more of it than you thought.', 'happy', 'hop')
  else say(['Nice.', 'Keep going!', 'Got it.', 'Mm-hm, that one sticks.'][state.reviewed % 4], 'content')
  state.revealed = false
  render()
  controls.querySelector('#show')?.focus({ preventScroll: true })
}

function listen(card) {
  if (card.audio) {
    const audio = new Audio(card.audio)
    audio.play().catch(() => speak(card))
  } else speak(card)
}
function speak(card) {
  if (!('speechSynthesis' in window)) return
  const u = new SpeechSynthesisUtterance(card.reading || card.word)
  u.lang = LANGS[card.lang].bcp
  speechSynthesis.speak(u)
}

// Keys only while the demo is on screen, so Space still scrolls the rest of the page.
let demoVisible = false
new IntersectionObserver(entries => (demoVisible = entries[0].isIntersecting), { threshold: 0.35 }).observe(document.getElementById('demo'))
document.addEventListener('keydown', e => {
  if (!demoVisible || !state || e.metaKey || e.ctrlKey || e.altKey) return
  if (e.target instanceof HTMLElement && e.target.closest('input, textarea, select')) return
  if (e.key === ' ' && !state.revealed) {
    e.preventDefault()
    reveal()
  } else if (state.revealed && ['1', '2', '3', '4'].includes(e.key)) {
    e.preventDefault()
    rate(Number(e.key))
  }
})

fetch('demo/words.json')
  .then(r => r.json())
  .then(data => {
    deck = data
    picker.innerHTML = Object.entries(deck)
      .map(([code, lang]) => `<button type="button" role="radio" aria-checked="false" data-code="${code}" style="--c:${LANGS[code].color}" lang="${code}">${esc(lang.native_name)}</button>`)
      .join('')
    picker.querySelectorAll('button').forEach(b => (b.onclick = () => start(b.dataset.code)))
    start('de')
  })
  .catch(() => {
    cardEl.innerHTML = '<p class="card-loading">The demo cards could not be loaded.</p>'
  })
