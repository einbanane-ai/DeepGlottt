import { describe, expect, it } from 'vitest'
import { pathPoints, resample, strokeMatches, length, type Point } from '@/features/languages/lib/strokes'

// 日's first two strokes, from KanjiVG.
const DOWN = 'M31.5,24.5c1.12,1.12,1.74,2.75,1.74,4.75c0,1.6-0.16,38.11-0.09,53.5c0.02,3.82,0.05,6.35,0.09,6.75'
const ACROSS = 'M34.22,55.25c7.78-0.5,35.9-2.5,44.06-2.75'

describe('stroke paths', () => {
  it('follows relative curves to the right end point', () => {
    const points = pathPoints(ACROSS)
    expect(points[0]).toEqual([34.22, 55.25])
    const end = points[points.length - 1]
    expect(end[0]).toBeCloseTo(78.28, 2)
    expect(end[1]).toBeCloseTo(52.5, 2)
  })

  it('handles smooth curves and absolute lines', () => {
    const points = pathPoints('M10,10 L20,10 S30,20 40,10 H50 V20')
    expect(points[points.length - 1]).toEqual([50, 20])
  })

  it('resamples to evenly spaced points', () => {
    const points = resample([[0, 0], [100, 0]], 5)
    expect(points.map(p => p[0])).toEqual([0, 25, 50, 75, 100])
  })
})

describe('stroke matching', () => {
  const line = (from: Point, to: Point, n = 10): Point[] =>
    Array.from({ length: n + 1 }, (_, i) => [from[0] + ((to[0] - from[0]) * i) / n, from[1] + ((to[1] - from[1]) * i) / n])

  it('accepts a wobbly stroke in the right place and direction', () => {
    const drawn = line([33, 26], [34, 88]).map(([x, y], i): Point => [x + (i % 2 ? 2 : -2), y])
    expect(strokeMatches(drawn, DOWN)).toBe(true)
  })

  it('rejects the stroke drawn backwards', () => {
    expect(strokeMatches(line([34, 88], [33, 26]), DOWN)).toBe(false)
  })

  it('rejects a different stroke', () => {
    expect(strokeMatches(line([34, 55], [78, 53]), DOWN)).toBe(false)
    expect(strokeMatches(line([34, 55], [78, 53]), ACROSS)).toBe(true)
    expect(length(pathPoints(ACROSS))).toBeGreaterThan(40)
  })
})
