'use client'

import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useRouter } from 'next/navigation'
import { FeaturePage, PageHeader } from '@/components/layout/FeaturePage'
import {
  getSetup,
  languageName,
  saveSetup,
  SKILLS,
  type SkillRating,
  type SkillRatings,
  type LangCode,
  type PlacementResult,
  type SetupState,
} from '../api'
import MultiSelect from './MultiSelect'
import PlacementTest from './PlacementTest'
import { startTour, tourSeen } from '../tour'

type Step = 'intro' | 'fluent' | 'started' | 'skills' | 'want' | 'test' | 'done'

/** First-run setup: what you speak, what you've started, what you'd like to learn. */
export default function Welcome() {
  const { t, i18n } = useTranslation()
  const router = useRouter()
  const [state, setState] = useState<SetupState | null>(null)
  const [step, setStep] = useState<Step>('intro')
  const [petName, setPetName] = useState('Glotti')
  const [desktopPet, setDesktopPet] = useState<boolean | null>(null)
  const [fluent, setFluent] = useState<string[]>(['en'])
  const [started, setStarted] = useState<LangCode[]>([])
  const [want, setWant] = useState<LangCode[]>([])
  const [testing, setTesting] = useState(0)
  const [results, setResults] = useState<Partial<Record<LangCode, PlacementResult>>>({})
  const [saving, setSaving] = useState(false)
  const [skills, setSkills] = useState<SkillRatings>({})
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    getSetup()
      .then(setup => {
        setState(setup)
        setPetName(setup.pet_name || 'Glotti')
        // DeepGlottt for Mac has no desktop pet: nothing to ask, so the answer is no.
        setDesktopPet(setup.desktop_pet_offered === false ? false : (setup.desktop_pet ?? null))
        setFluent(setup.fluent?.length ? setup.fluent : ['en'])
        if (setup.onboarded) {
          setStarted((setup.started ?? []) as LangCode[])
          setWant((setup.want ?? []) as LangCode[])
          setSkills(setup.skills ?? {})
        }
      })
      .catch(err => setError(err instanceof Error ? err.message : String(err)))
  }, [])

  const name = (code: string) => languageName(code, i18n.language)
  const fluentOptions = useMemo(
    () =>
      Object.keys(state?.fluent_choices ?? {})
        .map(code => ({ value: code, label: name(code) }))
        .sort((a, b) => a.label.localeCompare(b.label)),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [state, i18n.language],
  )
  const deckCodes = Object.keys(state?.deck_languages ?? {}) as LangCode[]
  const startedOptions = deckCodes.filter(c => !fluent.includes(c)).map(c => ({ value: c, label: name(c) }))
  const wantOptions = deckCodes.filter(c => !fluent.includes(c) && !started.includes(c)).map(c => ({ value: c, label: name(c) }))

  /** Into the app: a first-time learner gets the tour, which opens the dashboard itself. */
  function finish() {
    if (tourSeen()) router.push('/languages')
    else void startTour()
  }

  async function save() {
    setSaving(true)
    setError(null)
    try {
      const cleanStarted = started.filter(c => !fluent.includes(c))
      await saveSetup({ fluent, started: cleanStarted, want: want.filter(c => !fluent.includes(c) && !cleanStarted.includes(c)), pet_name: petName, skills, desktop_pet: desktopPet ?? false })
      setStep(cleanStarted.length ? 'test' : 'done')
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err))
    } finally {
      setSaving(false)
    }
  }

  const steps: Step[] = started.length ? ['intro', 'fluent', 'started', 'skills', 'want'] : ['intro', 'fluent', 'started', 'want']
  const field = 'w-full rounded-xl border border-[var(--border)] bg-[var(--background)] px-3 py-2.5 text-[14px] outline-none focus:border-[var(--primary)]'
  const primary = 'rounded-lg bg-[var(--primary)] px-5 py-2 text-[13.5px] font-medium text-[var(--primary-foreground)] hover:opacity-90 disabled:opacity-50'
  const secondary = 'rounded-lg px-4 py-2 text-[13.5px] text-[var(--muted-foreground)] hover:bg-[var(--muted)]'

  return (
    <FeaturePage>
      <PageHeader title={t('welcome.title')} description={t('welcome.intro')} />
      <div className="mx-auto w-full max-w-[620px]">
        {steps.includes(step) && (
          <div className="mb-5 flex gap-1.5" aria-hidden>
            {steps.map(s => (
              <span key={s} className={`h-1 flex-1 rounded-full ${steps.indexOf(s) <= steps.indexOf(step) ? 'bg-[var(--primary)]' : 'bg-[var(--muted)]'}`} />
            ))}
          </div>
        )}

        {error && <p role="alert" className="mb-4 text-[13px] text-[var(--destructive)]">{error}</p>}
        {step === 'intro' && (
          <section className="flex flex-col gap-4">
            <h2 className="text-[17px] font-semibold">{t('welcome.petQuestion')}</h2>
            <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('welcome.petExplain')}</p>
            <input value={petName} maxLength={24} onChange={e => setPetName(e.target.value)} className={field} aria-label={t('welcome.petQuestion')} />
            {state?.desktop_pet_offered !== false && (
              <>
              <h2 className="mt-2 text-[17px] font-semibold">{t('welcome.desktopPetQuestion', { name: petName.trim() || 'Glotti' })}</h2>
              <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('welcome.desktopPetExplain', { name: petName.trim() || 'Glotti' })}</p>
              <div className="flex flex-wrap gap-2" role="radiogroup" aria-label={t('welcome.desktopPetQuestion', { name: petName.trim() || 'Glotti' })}>
                {[
                  { value: true, label: t('welcome.desktopPetYes') },
                  { value: false, label: t('welcome.desktopPetNo') },
                ].map(option => (
                  <button
                    key={String(option.value)}
                    type="button"
                    role="radio"
                    aria-checked={desktopPet === option.value}
                    onClick={() => setDesktopPet(option.value)}
                    className={`rounded-lg px-4 py-2 text-[13.5px] ${desktopPet === option.value ? 'bg-[var(--primary)] text-[var(--primary-foreground)]' : 'border border-[var(--border)] hover:bg-[var(--muted)]'}`}
                  >
                    {option.label}
                  </button>
                ))}
              </div>
              </>
            )}
            <div className="flex justify-end">
              <button type="button" className={primary} onClick={() => setStep('fluent')} disabled={!state || desktopPet === null}>{t('Next')}</button>
            </div>
          </section>
        )}

        {step === 'fluent' && (
          <section className="flex flex-col gap-4">
            <h2 className="text-[17px] font-semibold">{t('welcome.fluentQuestion')}</h2>
            <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('welcome.fluentExplain')}</p>
            <MultiSelect label={t('welcome.fluentQuestion')} options={fluentOptions} value={fluent} onChange={setFluent} placeholder={t('welcome.choose')} />
            <div className="flex justify-between">
              <button type="button" className={secondary} onClick={() => setStep('intro')}>{t('Back')}</button>
              <button type="button" className={primary} disabled={fluent.length === 0} onClick={() => setStep('started')}>{t('Next')}</button>
            </div>
          </section>
        )}

        {step === 'started' && (
          <section className="flex flex-col gap-4">
            <h2 className="text-[17px] font-semibold">{t('welcome.startedQuestion')}</h2>
            <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('welcome.startedExplain')}</p>
            <MultiSelect label={t('welcome.startedQuestion')} options={startedOptions} value={started} onChange={v => setStarted(v as LangCode[])} placeholder={t('welcome.none')} />
            <div className="flex justify-between">
              <button type="button" className={secondary} onClick={() => setStep('fluent')}>{t('Back')}</button>
              <button type="button" className={primary} onClick={() => setStep(started.length ? 'skills' : 'want')}>{t('Next')}</button>
            </div>
          </section>
        )}

        {step === 'skills' && (
          <section className="flex flex-col gap-4">
            <h2 className="text-[17px] font-semibold">{t('welcome.skillsQuestion')}</h2>
            <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('welcome.skillsExplain')}</p>
            {started.map(code => (
              <div key={code} className="rounded-xl border border-[var(--border)] p-3">
                <p className="mb-2 text-[13.5px] font-medium">{name(code)}</p>
                <div className="flex flex-col gap-1.5">
                  {SKILLS.map(skill => (
                    <div key={skill} className="flex items-center justify-between gap-3">
                      <span className="text-[13px] text-[var(--muted-foreground)]">{t(`skill.${skill}`)}</span>
                      <div className="flex gap-1" role="radiogroup" aria-label={`${name(code)} ${t(`skill.${skill}`)}`}>
                        {(['weak', 'okay', 'strong'] as SkillRating[]).map(rating => {
                          const on = skills[code]?.[skill] === rating
                          return (
                            <button
                              key={rating}
                              type="button"
                              role="radio"
                              aria-checked={on}
                              onClick={() => setSkills(all => ({ ...all, [code]: { ...all[code], [skill]: rating } }))}
                              className={`rounded-md px-2.5 py-1 text-[12px] ${on ? 'bg-[var(--primary)] text-[var(--primary-foreground)]' : 'border border-[var(--border)] hover:bg-[var(--muted)]'}`}
                            >
                              {t(`skill.${rating}`)}
                            </button>
                          )
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
            <div className="flex justify-between">
              <button type="button" className={secondary} onClick={() => setStep('started')}>{t('Back')}</button>
              <button type="button" className={primary} onClick={() => setStep('want')}>{t('Next')}</button>
            </div>
          </section>
        )}

        {step === 'want' && (
          <section className="flex flex-col gap-4">
            <h2 className="text-[17px] font-semibold">{t('welcome.wantQuestion')}</h2>
            <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('welcome.wantExplain')}</p>
            <MultiSelect label={t('welcome.wantQuestion')} options={wantOptions} value={want} onChange={v => setWant(v as LangCode[])} placeholder={t('welcome.none')} />
            <div className="flex justify-between">
              <button type="button" className={secondary} onClick={() => setStep(started.length ? 'skills' : 'started')}>{t('Back')}</button>
              <button type="button" className={primary} disabled={saving || started.length + want.length === 0} onClick={() => void save()}>
                {started.length ? t('welcome.toTests') : t('Finish')}
              </button>
            </div>
          </section>
        )}

        {step === 'test' && started[testing] && (
          <section className="flex flex-col gap-3">
            <h2 className="text-[17px] font-semibold">{t('welcome.testTitle', { name: name(started[testing]) })}</h2>
            <p className="text-[13.5px] text-[var(--muted-foreground)]">{t('welcome.testExplain')}</p>
            <PlacementTest
              key={started[testing]}
              lang={started[testing]}
              name={name(started[testing])}
              onDone={result => {
                if (result) setResults(r => ({ ...r, [result.lang]: result }))
                if (testing + 1 < started.length) setTesting(testing + 1)
                else setStep('done')
              }}
            />
          </section>
        )}

        {step === 'done' && (
          <section className="flex flex-col items-center gap-4 py-6 text-center">
            <h2 className="text-[20px] font-semibold">{t('welcome.doneTitle', { name: petName || 'Glotti' })}</h2>
            <ul className="space-y-1 text-[14px]">
              {[...started, ...want.filter(c => !started.includes(c))].map(code => (
                <li key={code}>
                  <span className="font-medium">{name(code)}</span>{' '}
                  <span className="text-[var(--muted-foreground)]">
                    {results[code] ? `${results[code]!.level} · ${t('welcome.knownCount', { known: results[code]!.marked_known })}` : started.includes(code) ? t('welcome.untested') : t('Beginner')}
                  </span>
                </li>
              ))}
            </ul>
            <button type="button" className={primary} onClick={finish}>{t('welcome.start')}</button>
          </section>
        )}
      </div>
    </FeaturePage>
  )
}
