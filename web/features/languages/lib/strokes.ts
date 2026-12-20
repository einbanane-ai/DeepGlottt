/**
 * Strokes of a kana or kanji (KanjiVG paths in a 109 × 109 box): turning a path into
 * points, and telling whether a stroke the learner drew is the one expected.
 */

export type Point = [number, number]

export const BOX = 109
/** Points both strokes are resampled to before comparing. */
const SAMPLES = 24
/** How far (on average, in box units) a drawn stroke may stray from the model. */
export const TOLERANCE = 17

const NUMBER = /-?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?/gi

function cubic(p0: Point, p1: Point, p2: Point, p3: Point, steps = 12): Point[] {
  const out: Point[] = []
  for (let i = 1; i <= steps; i++) {
    const t = i / steps
    const u = 1 - t
    out.push([
      u * u * u * p0[0] + 3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t * t * t * p3[0],
      u * u * u * p0[1] + 3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t * t * t * p3[1],
    ])
  }
  return out
}

/** The points along an SVG path (M, L, H, V, C, S and their relative forms; Z closes). */
export function pathPoints(d: string): Point[] {
  const tokens = d.match(/[MmLlHhVvCcSsZz]|-?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?/gi) ?? []
  const points: Point[] = []
  let current: Point = [0, 0]
  let start: Point = [0, 0]
  let lastControl: Point | null = null
  let command = ''
  let i = 0
  const num = () => parseFloat(tokens[i++])
  while (i < tokens.length) {
    if (/[a-z]/i.test(tokens[i])) command = tokens[i++]
    const relative = command === command.toLowerCase()
    const at = (x: number, y: number): Point => (relative ? [current[0] + x, current[1] + y] : [x, y])
    switch (command.toUpperCase()) {
      case 'M': {
        current = at(num(), num())
        start = current
        points.push(current)
        lastControl = null
        command = relative ? 'l' : 'L' // further pairs are lines
        break
      }
      case 'L': {
        current = at(num(), num())
        points.push(current)
        lastControl = null
        break
      }
      case 'H': {
        const x = num()
        current = [relative ? current[0] + x : x, current[1]]
        points.push(current)
        lastControl = null
        break
      }
      case 'V': {
        const y = num()
        current = [current[0], relative ? current[1] + y : y]
        points.push(current)
        lastControl = null
        break
      }
      case 'C': {
        const c1 = at(num(), num())
        const c2 = at(num(), num())
        const end = at(num(), num())
        points.push(...cubic(current, c1, c2, end))
        lastControl = c2
        current = end
        break
      }
      case 'S': {
        const c1: Point = lastControl ? [2 * current[0] - lastControl[0], 2 * current[1] - lastControl[1]] : current
        const c2 = at(num(), num())
        const end = at(num(), num())
        points.push(...cubic(current, c1, c2, end))
        lastControl = c2
        current = end
        break
      }
      case 'Z': {
        current = start
        points.push(current)
        lastControl = null
        break
      }
      default:
        i++ // unknown token: skip it rather than loop forever
    }
  }
  return points
}

/** Where a path starts (for the stroke numbers). */
export function pathStart(d: string): Point {
  const [x, y] = (d.match(NUMBER) ?? ['0', '0']).slice(0, 2).map(Number)
  return [x, y]
}

const distance = (a: Point, b: Point) => Math.hypot(a[0] - b[0], a[1] - b[1])

export function length(points: Point[]): number {
  let total = 0
  for (let i = 1; i < points.length; i++) total += distance(points[i - 1], points[i])
  return total
}

/** ``n`` points spaced evenly along the line. */
export function resample(points: Point[], n = SAMPLES): Point[] {
  if (!points.length) return []
  const total = length(points)
  if (total === 0) return Array.from({ length: n }, () => points[0])
  const step = total / (n - 1)
  const out: Point[] = [points[0]]
  let carried = 0
  for (let i = 1; i < points.length && out.length < n; i++) {
    let from = points[i - 1]
    const to = points[i]
    let segment = distance(from, to)
    while (carried + segment >= step && out.length < n) {
      const t = (step - carried) / segment
      const point: Point = [from[0] + t * (to[0] - from[0]), from[1] + t * (to[1] - from[1])]
      out.push(point)
      segment -= step - carried
      from = point
      carried = 0
    }
    carried += segment
  }
  while (out.length < n) out.push(points[points.length - 1])
  return out
}

/** Average distance between two strokes, point by point, in box units. */
export function strokeDistance(drawn: Point[], model: Point[]): number {
  const a = resample(drawn)
  const b = resample(model)
  if (!a.length || !b.length) return Infinity
  return a.reduce((sum, point, i) => sum + distance(point, b[i]), 0) / a.length
}

/** Whether a drawn stroke is the model stroke: the right place, shape and direction. */
export function strokeMatches(drawn: Point[], modelPath: string): boolean {
  const model = pathPoints(modelPath)
  if (drawn.length < 2 && length(model) > 8) return false
  const short = length(model) < 15 // dots and ticks: position matters, shape hardly
  return strokeDistance(drawn, model) <= (short ? TOLERANCE * 1.3 : TOLERANCE)
}
