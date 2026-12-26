// Layout in full-resolution pixels. Everything uses the same 60 Hz clock.
import { createCanvas, GlobalFonts, loadImage, Path2D } from '@napi-rs/canvas'
import { readFileSync, existsSync } from 'node:fs'

export const pi = Math.PI,
  tau = pi * 2,
  { sin, cos, abs, round } = Math
export const clamp = (t) => Math.max(0, Math.min(1, t))
export const out = (t) => 1 - (1 - clamp(t)) ** 4
export const smooth = (t) => clamp(t) ** 2 * (3 - 2 * clamp(t))
export const pop = (t) => 1 - 2 ** (-8 * clamp(t)) * cos(10 * clamp(t))
export const lerp = (a, b, k) => a + (b - a) * k
export const ink = '#23005b',
  violet = '#6c45c1',
  cream = '#fff8f6',
  peach = '#ffb782',
  lilac = '#e9ddff'
export function rng(seed) {
  return () => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296
}
for (const w of [450, 620, 750, 900]) GlobalFonts.registerFromPath('build/dm' + w + '.ttf', 'DM' + w)
export const avatar = await loadImage('assets/lou-avatar.webp')
export const icon = await loadImage('assets/lou.png')
export const tall = process.argv.includes('--tall')
export const W = tall ? 1080 : 1920,
  H = tall ? 1920 : 1080,
  X = W / 2,
  Y = H / 2
export const surface = createCanvas(W, H),
  c = surface.getContext('2d')
export function group(x, y, a, s, fn) {
  c.save()
  c.translate(x, y)
  c.rotate(a)
  c.scale(s, s)
  fn()
  c.restore()
}
export function opacity(v, fn) {
  c.save()
  c.globalAlpha *= clamp(v)
  fn()
  c.restore()
}
export function shadow(color, blur, y, fn, x = 0) {
  c.save()
  c.shadowColor = color
  c.shadowBlur = blur
  c.shadowOffsetY = y
  c.shadowOffsetX = x
  fn()
  c.restore()
}
export function grad(x, y, u, v, ...colors) {
  const g = c.createLinearGradient(x, y, u, v)
  colors.forEach((col, i) => g.addColorStop(i / (colors.length - 1), col))
  return g
}
export function glow(x, y, r, col, end) {
  let g = c.createRadialGradient(x, y, 0, x, y, r)
  g.addColorStop(0, col)
  g.addColorStop(1, end)
  rect(x - r, y - r, 2 * r, 2 * r, 0, g)
}
export function rect(x, y, w, h, r, col) {
  c.beginPath()
  c.roundRect(x, y, w, h, r)
  if (col) {
    c.fillStyle = col
    c.fill()
  }
}
export function dot(x, y, r, col) {
  c.beginPath()
  c.arc(x, y, r, 0, tau)
  if (col) {
    c.fillStyle = col
    c.fill()
  }
}
export function stroke(col, width, dash = [], offset = 0) {
  c.lineWidth = width
  c.lineCap = 'round'
  c.lineJoin = 'round'
  c.strokeStyle = col
  c.setLineDash(dash)
  c.lineDashOffset = offset
  c.stroke()
  c.setLineDash([])
}
export function path(d, col, width) {
  const p = new Path2D(d)
  if (width) {
    c.lineWidth = width
    c.lineCap = 'round'
    c.lineJoin = 'round'
    c.strokeStyle = col
    c.stroke(p)
  } else {
    c.fillStyle = col
    c.fill(p)
  }
}
export function star(x, y, r, col, a = 0) {
  group(x, y, a, r, () => {
    path(
      'M0 -1 C.12 -.24 .24 -.12 1 0 C.24 .12 .12 .24 0 1 C-.12 .24 -.24 .12 -1 0 C-.24 -.12 -.12 -.24 0 -1Z',
      col,
    )
  })
}
export function text(str, x, y, size, weight, col, align = 'left', tracking = -0.045) {
  c.font = size + 'px DM' + weight
  c.letterSpacing = tracking * size + 'px'
  c.textAlign = align
  c.textBaseline = 'alphabetic'
  c.fillStyle = col
  c.fillText(str, x, y)
  return c.measureText(str).width
}
export function image(img, x, y, d, a = 0) {
  group(x, y, a, 1, () => c.drawImage(img, -d / 2, -d / 2, d, d))
}
const cache = new Map()
export async function prepare() {
  // Decode once per process. Proof mode uses the nearest available study.
  for (const [name, count] of Object.entries({
    lou: 81,
    key: 31,
    check: 27,
    decision: 39,
    bell: 25,
    cloud: 3,
  })) {
    const frames = []
    const file = (i) => 'build/plates/' + name + String(i).padStart(3, '0') + '.png'
    for (let i = 0; i < count; i++) {
      const f = file(i)
      if (process.argv.includes('--proof') && !existsSync(f)) {
        const n = (round((i / (count - 1)) * 2) * (count - 1)) / 2
        frames.push(await loadImage(file(n).replace('/plates/', '/plates/p')))
      } else frames.push(await loadImage(readFileSync(f)))
    }
    cache.set(name, frames)
  }
}
export function plate(name, k, x, y, d, a = 0) {
  const f = cache.get(name),
    p = clamp(k) * (f.length - 1)
  image(f[round(p)], x, y, d, a)
}

// A banked, folded sheet. Each facet shares the same camera projection.
export function plane(x, y, scale, roll, pitch = 0.22, bank = 0, theme = 0) {
  const { sin: S, cos: C } = Math
  group(x, y, roll, scale, () => {
    const vertices = [
      [1.16, 0, 0],
      [-0.86, -0.77, 0],
      [-0.45, -0.09, 0.06],
      [-0.79, 0, 0.47],
      [-0.45, 0.09, 0.06],
      [-0.86, 0.77, 0],
    ]
    const pts = vertices.map(([u, v, w]) => {
      let t = v * C(bank) - w * S(bank),
        h = w * C(bank) + v * S(bank)
      let z = h * C(pitch) + u * S(pitch),
        q = 4 / (4 - z)
      return [(u * C(pitch) - h * S(pitch)) * q, t * q]
    })
    let colors = theme
      ? ['#c7aeff', '#5725b1', '#8347da', '#f9f5ff']
      : ['#fffefe', '#7243c2', '#b08afe', '#eadfff']
    for (const i of [2, 3, 4, 1]) {
      c.beginPath()
      c.moveTo(...pts[0])
      c.lineTo(...pts[i])
      c.lineTo(...pts[i + 1])
      c.closePath()
      c.fillStyle = grad(
        ...pts[i],
        ...pts[0],
        colors[i - 1],
        ['#fff8f6', '#9253d6', '#debaff', '#fff'][i - 1],
      )
      c.fill()
      stroke(colors[i - 1], 0.009)
    }
  })
}
export function trail(points, col, width, offset, dash = [13, 15]) {
  c.beginPath()
  c.moveTo(...points[0])
  for (const p of points.slice(1)) c.bezierCurveTo(...p)
  stroke(col, width, dash, offset)
}

export function sky(f, dark = false) {
  rect(
    0,
    0,
    W,
    H,
    0,
    dark
      ? grad(0, 0, W, H, '#10052f', '#361273', '#5727b8')
      : grad(0, 0, 0, H, '#a98cfb', '#ded1ff', '#fff0dd'),
  )
  glow(0.58 * W, 0.6 * H, 1020, dark ? '#965eff88' : '#fffaf3d9', '#fff8f600')
  let rand = rng(411)
  for (let i = 0; i < 54; i++) {
    const x = rand() * W,
      y = rand() * H,
      r = rand() * 4
    opacity(0.56 + 0.42 * cos(i + f * 0.063), () =>
      dot(x + 10 * sin(i + f * 0.027), y + 15 * cos(i + f * 0.019), r, '#fff'),
    )
  }
}
export function sparkles(x, y, r, f, col = '#fff') {
  for (let i = 0; i < 8; i++) {
    let a = (i * pi) / 4 + 0.23 + 0.045 * sin(f * 0.027),
      u = (0.96 + 0.11 * sin(i * 17 + f * 0.033)) * r
    const s = (i % 3 === 0 ? 46 : 24) * (0.75 + 0.22 * cos(i * 5 + f * 0.071))
    star(x + u * cos(a), y + u * sin(a), s, i % 3 === 0 ? peach : col, 0.12 * sin(f * 0.1 + i))
  }
}
