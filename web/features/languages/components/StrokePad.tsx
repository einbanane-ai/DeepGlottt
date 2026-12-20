'use client'

import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { RotateCcw } from 'lucide-react'
import { BOX, pathStart, strokeMatches, type Point } from '../lib/strokes'
import { accentText } from '../api'

export interface Stroke {
  d: string
  type?: string
}

const SECONDS_PER_STROKE = 0.55

/** The character drawn stroke by stroke, with each stroke's number at its start. */
export function StrokeOrder({ strokes, accent, size = 180 }: { strokes: Stroke[]; accent: string; size?: number }) {
  const { t } = useTranslation()
  const [run, setRun] = useState(0)
  return (
    <div className="flex flex-col items-center gap-1.5">
      <svg key={run} viewBox={`0 0 ${BOX} ${BOX}`} width={size} height={size} role="img" aria-label={t('script.strokeOrder')} className="rounded-xl border border-[var(--border)] bg-[var(--background)]">
        <Grid />
        {strokes.map((stroke, i) => (
          <path key={`ghost-${i}`} d={stroke.d} fill="none" stroke="var(--border)" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" />
        ))}
        {strokes.map((stroke, i) => (
          <path
            key={i}
            d={stroke.d}
            pathLength={1}
            fill="none"
            stroke={accent}
            strokeWidth={3.2}
            strokeLinecap="round"
            strokeLinejoin="round"
            strokeDasharray="1"
            strokeDashoffset="1"
            style={{ animation: `dg-stroke ${SECONDS_PER_STROKE}s ease-in-out ${i * SECONDS_PER_STROKE}s forwards` }}
          />
        ))}
        {strokes.map((stroke, i) => {
          const [x, y] = pathStart(stroke.d)
          return (
            <text key={`n-${i}`} x={x - 3} y={y - 2} fontSize={6.5} fill="var(--muted-foreground)">
              {i + 1}
            </text>
          )
        })}
        <style>{'@keyframes dg-stroke { to { stroke-dashoffset: 0; } }'}</style>
      </svg>
      <button type="button" onClick={() => setRun(r => r + 1)} className="inline-flex items-center gap-1 text-[12px] text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
        <RotateCcw size={12} /> {t('script.replay')}
      </button>
    </div>
  )
}

function Grid() {
  return (
    <g stroke="var(--border)" strokeWidth={0.4} strokeDasharray="2 2">
      <line x1={BOX / 2} y1={0} x2={BOX / 2} y2={BOX} />
      <line x1={0} y1={BOX / 2} x2={BOX} y2={BOX / 2} />
    </g>
  )
}

type Feedback = 'none' | 'wrong' | 'hint'

/**
 * Writing practice: draw the strokes in order with a finger or the mouse. A stroke that
 * matches snaps to the model; a wrong one flashes and counts as a mistake, and after two
 * misses the next stroke is shown. ``trace`` shows the whole character faintly underneath.
 */
export function DrawPad({
  strokes,
  accent,
  trace,
  onDone,
}: {
  strokes: Stroke[]
  accent: string
  trace: boolean
  onDone: (mistakes: number) => void
}) {
  const { t } = useTranslation()
  const svg = useRef<SVGSVGElement>(null)
  const [done, setDone] = useState(0)
  const [line, setLine] = useState<Point[]>([])
  const [mistakes, setMistakes] = useState(0)
  const [misses, setMisses] = useState(0) // in a row, on the current stroke
  const [feedback, setFeedback] = useState<Feedback>('none')
  const drawing = useRef(false)
  const points = useRef<Point[]>([]) // the stroke being drawn (state lags a frame behind)
  const finished = done >= strokes.length

  function toBox(event: React.PointerEvent): Point {
    const rect = svg.current!.getBoundingClientRect()
    return [((event.clientX - rect.left) / rect.width) * BOX, ((event.clientY - rect.top) / rect.height) * BOX]
  }

  function end() {
    if (!drawing.current) return
    drawing.current = false
    const drawn = points.current
    points.current = []
    setLine([])
    if (finished || drawn.length === 0) return
    if (strokeMatches(drawn, strokes[done].d)) {
      const next = done + 1
      setDone(next)
      setMisses(0)
      setFeedback('none')
      if (next >= strokes.length) onDone(mistakes)
    } else {
      setMistakes(m => m + 1)
      setMisses(m => m + 1)
      setFeedback(misses + 1 >= 2 ? 'hint' : 'wrong')
    }
  }

  function reset() {
    setDone(0)
    setLine([])
    setMistakes(0)
    setMisses(0)
    setFeedback('none')
  }

  return (
    <div className="flex flex-col items-center gap-2">
      <svg
        ref={svg}
        viewBox={`0 0 ${BOX} ${BOX}`}
        className="aspect-square w-full max-w-[280px] touch-none select-none rounded-xl border border-[var(--border)] bg-[var(--background)]"
        style={{ touchAction: 'none' }}
        onPointerDown={event => {
          if (finished) return
          event.currentTarget.setPointerCapture(event.pointerId)
          drawing.current = true
          points.current = [toBox(event)]
          setLine(points.current)
        }}
        onPointerMove={event => {
          if (drawing.current) {
            points.current = [...points.current, toBox(event)]
            setLine(points.current)
          }
        }}
        onPointerUp={end}
        onPointerCancel={end}
        aria-label={t('script.write')}
        role="img"
      >
        <Grid />
        {trace &&
          strokes.map((stroke, i) => (
            <path key={`trace-${i}`} d={stroke.d} fill="none" stroke="var(--border)" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" />
          ))}
        {feedback === 'hint' && !finished && (
          <path d={strokes[done].d} fill="none" stroke={accent} strokeOpacity={0.35} strokeWidth={4} strokeLinecap="round" strokeLinejoin="round" strokeDasharray="3 3" />
        )}
        {strokes.slice(0, done).map((stroke, i) => (
          <path key={i} d={stroke.d} fill="none" stroke="var(--foreground)" strokeWidth={3.4} strokeLinecap="round" strokeLinejoin="round" />
        ))}
        {line.length > 1 && (
          <polyline
            points={line.map(p => p.join(',')).join(' ')}
            fill="none"
            stroke={accent}
            strokeWidth={3.4}
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        )}
      </svg>
      <div className="flex min-h-[20px] items-center gap-3 text-[12.5px]" role="status">
        {finished ? (
          <span className="font-medium" style={{ color: accentText(accent) }}>
            {mistakes === 0 ? t('script.clean') : t('script.doneMistakes', { count: mistakes })}
          </span>
        ) : feedback === 'hint' ? (
          <span className="text-[var(--muted-foreground)]">{t('script.hint')}</span>
        ) : feedback === 'wrong' ? (
          <span className="text-[var(--destructive)]">{t('script.wrongStroke')}</span>
        ) : (
          <span className="tabular-nums text-[var(--muted-foreground)]">{t('script.strokeOf', { n: done + 1, total: strokes.length })}</span>
        )}
        <button type="button" onClick={reset} className="inline-flex items-center gap-1 text-[var(--muted-foreground)] hover:text-[var(--foreground)]">
          <RotateCcw size={12} /> {t('script.again')}
        </button>
      </div>
    </div>
  )
}
