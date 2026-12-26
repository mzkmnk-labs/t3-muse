// Flight plan. Cut numbers are counted in eighth notes (15 frames).
import {
  W,
  H,
  X,
  Y,
  tall,
  c,
  icon,
  plate,
  group,
  opacity,
  image,
  grad,
  glow,
  rect,
  dot,
  stroke,
  shadow,
  text,
  star,
  plane,
  trail,
  sky,
  sparkles,
  clamp,
  smooth,
  lerp,
  out,
  rng,
  pi,
  tau,
  sin,
  cos,
  abs,
  ink,
  violet,
  cream,
} from './art.mjs'
import { product } from './phone.mjs'

// Hold the wordmark on one optical axis across the opening match cuts.
// Only the portfolio PNG appears with it, never a rendered portrait.
function mark(x, y, d) {
  shadow('#29104424', 18, 9, () => image(icon, x, y, Math.min(d, icon.width)))
}
function title(str, x, y, size, color, weight = 750) {
  text(str, x, y + size * 0.346, size, weight, color, 'center', -0.022)
}
function rays(x, y, r, n, col, a) {
  group(x, y, a, 1, () => {
    c.beginPath()
    for (let i = 0; i < n; i++) {
      const t = (i * tau) / n
      c.moveTo(0, 0)
      c.lineTo(r * cos(t), r * sin(t))
      c.lineTo(r * cos(t + pi / n), r * sin(t + pi / n))
    }
    c.fillStyle = col
    c.fill()
  })
}
function threads(t) {
  rect(0, 0, W, H, 0, grad(0, 0, W, H, '#12002e', '#381071', '#180533'))
  glow(X, Y, 845, '#7132d4aa', '#6426c700')
  group(X, Y, -0.18 + t * 0.09, tall ? 0.8 : 1, () => {
    const strokeColor = grad(-1030, 0, 1030, 0, '#7543ea', '#efc1ff', '#9977fc', '#ef9968', '#b685ff')
    for (let i = 0; i < 37; i++) {
      const q = i / 36
      c.beginPath()
      c.ellipse(0, 0, 845 + 100 * q, 217 + 344 * q, 0.67 * sin(t + q * 1.1) - 0.49, 0, tau)
      stroke(strokeColor, i % 9 === 0 ? 3.5 : 1.15)
    }
  })
}
function opening(f) {
  const cut = Math.floor(f / 15),
    t = f % 15,
    k = t / 15
  const size = tall ? 225 : 326
  const zoom = 1 - out(t / 14)
  if (cut === 0) {
    sky(f)
    for (const sign of [-1, 1]) {
      plate(
        'cloud',
        sign > 0 ? 1 : 0,
        X + sign * (X * 0.7 + 96 * k),
        Y + sign * Y * 0.7,
        962 - 242 * k,
        -0.12,
      )
    }
    star(X - size * 1.85, Y - 183, 51 + k * 26, '#fff', k * 0.2)
    star(X + size * 1.82, Y + 263, 71 - k * 24, violet, -0.15)
    mark(X, Y - 230 - 24 * zoom, 175)
    title('t3-muse', X, Y + 39, size * (1 + 0.105 * zoom), ink)
  } else if (cut === 1) {
    rect(0, 0, W, H, 0, '#ffccb0')
    const pitch = size * 0.85
    for (let i = -6; i <= 6; i++) {
      if (Math.abs(i * pitch) > Y + pitch) continue
      const shift = (i % 2 ? 1 : -1) * (k - 0.5) * size
      if (i) title('t3-muse', X + shift, Y + 39 + i * pitch, size, '#f99865')
    }
    title('t3-muse', X, Y + 39, size, ink)
  } else if (cut === 2) {
    threads(k)
    title('t3-muse', X, Y + 39, size * (0.98 + k * 0.05), cream)
    star(X + size * 1.68, Y - 142, 50 + k * 24, '#ffd6af', -0.15)
  } else {
    rect(0, 0, W, H, 0, violet)
    rays(X, Y, 2130, 21, '#8058d2', -0.08 + k * 0.13)
    const release = smooth((t - 9) / 6)
    group(X, Y + 39, 0, 1 - release * 0.12, () => {
      for (let j = 6; j > 0; j--) {
        const delta = j * (3 + 7 * zoom)
        title('t3-muse', -delta, delta, size, j > 3 ? ink : '#ffae75')
      }
      title('t3-muse', 0, 0, size, cream)
    })
    mark(X, Y - lerp(230, tall ? 226 : 301, release), 172 - 13 * release)
  }
}
const words = [
  ['Plan.', ink, '#e9ddff', '#cfb6ff'],
  ['Send.', cream, '#6837c5', '#7e50d8'],
  ['Build.', ink, '#ffcfac', '#ffb379'],
  ['Ship.', cream, '#371181', '#5125a5'],
]
function type(f) {
  let i = Math.floor(f / 15),
    t = f % 15
  let [word, fg, bg, mid] = words[i]
  rect(0, 0, W, H, 0, bg)
  const factor = tall ? 0.75 : 1
  group(X, Y, 0, factor, () => {
    if (i === 0) {
      for (let j = -7; j <= 7; j++) {
        c.beginPath()
        c.moveTo(-1600, j * 155 + t * 2)
        c.lineTo(1600, j * 155 + t * 2)
        stroke(mid, 2)
        c.beginPath()
        c.moveTo(j * 155 - t * 2, -1600)
        c.lineTo(j * 155 - t * 2, 1600)
        stroke(mid, 2)
      }
    } else if (i === 1) {
      for (let j = 0; j < 7; j++) star((j - 3) * 512 + 12 * t, 310 * sin(j * 7), 460, mid, -0.2)
    } else if (i === 2) {
      for (let j = -6; j < 7; j++) rect(-1600, j * 250 - t * 7, 3200, 100, 0, mid)
    } else rays(0, 0, 2200, 18, mid, t / 154)
    image(icon, 0, -301, 142 + 17 * (1 - out(t / 8)), 0.09 * sin(f * 0.4))
    const jump = 1 - out(t / 7),
      punch = smooth((t - 10) / 6)
    group(0, 108 + jump * 67 - 13 * punch, 0, 1 - 0.095 * jump + 0.041 * punch, () => {
      text(word, 0, 39, 433, 900, fg, 'center', -0.017)
    })
    star(-587, 235, 59 + 20 * cos(t / 5), fg, 0.1 + t / 33)
    star(571, -168, 43 + 19 * sin(t / 5), fg, -0.14 - t / 22)
  })
}
// A real perspective divide on each cloud bank and each dust streak.
function flight(f) {
  const t = f / 60,
    push = t * t,
    rand = rng(918),
    ox = X + 115 * sin(t * tau),
    oy = Y - 106 * sin(t * pi)
  sky(f)
  glow(ox, oy, 662, '#fff6e4', '#fff7f000')
  group(ox, oy, 0.31 * cos(t * pi), 1, () => {
    for (let i = 0; i < 8; i++) {
      const z = 1.98 - 0.21 * i - t * 1.46
      if (z <= 0.11) continue
      const r = 325 / z
      if (r > 1250) continue
      opacity(0.49 * clamp(2 - z), () => {
        c.beginPath()
        c.arc(0, 0, r, 0, tau)
        stroke('#fff', 6 / z)
        c.beginPath()
        c.arc(0, 0, r + 19 / z, 0, tau)
        stroke('#fff', 1.7 / z, [7 / z, 12 / z], f)
      })
    }
    for (let j = 0; j < 33; j++) {
      const a = j * 2.399 + rand() * 0.36
      const z = 2.02 - j * 0.049 - t * 1.49
      const r = (437 + rand() * 271) / z,
        sz = (490 + rand() * 438) / z
      if (z < 0.15 || r > 1900) continue
      opacity(clamp((2 - z) * 1.52), () =>
        plate('cloud', (j % 3) / 2, r * cos(a), r * sin(a), sz, a + pi / 2),
      )
    }
    for (let j = 0; j < 155; j++) {
      const a = rand() * tau,
        r = (100 + rand() * 910) / (0.24 + ((rand() + 2 - push * 1.41) % 1))
      const right = r + (4 + rand() * 70) * (0.28 + push)
      c.beginPath()
      c.moveTo(r * cos(a), r * sin(a))
      c.lineTo(right * cos(a), right * sin(a))
      stroke('#ffffffaf', rand() * 4 + 1)
    }
  })
  const x = X - 205 + 309 * out(t * 0.9) + smooth((f - 36) / 24) * (tall ? 228 : 490)
  const y = Y + 161 * cos(t * pi) - 249 * smooth((f - 37) / 23)
  const d = 324 - 125 * out(f / 20) + 114 * push
  const theta = -0.21 - 1.1 * sin(pi * t) + 0.31 * sin(t * tau + 0.4)
  const end = [x - d * 0.54 * cos(theta), y - d * 0.54 * sin(theta)]
  trail(
    [
      [-400, H],
      [X - 69, H - 5, end[0] - 295 * cos(theta), end[1] - 295 * sin(theta), ...end],
    ],
    '#8752ccaa',
    6,
    -f * 8,
    [17, 19],
  )
  shadow('#4c219940', 26, 35, () =>
    plane(x, y, d, theta, 0.14 + 0.41 * sin(t * 4), -0.69 + 0.47 * sin(t * 6.1), 1),
  )
  const wipe = smooth((f - 48) / 12)
  if (wipe > 0) {
    plate('cloud', 0.5, X - 1510 + 1110 * wipe, Y + 821 - 675 * wipe, 2360 * wipe, 0.16)
    plate('cloud', 0.5, X + 1430 - 1090 * wipe, Y - 831 + 644 * wipe, 2470 * wipe, -0.16)
  }
}
// The last plane shot and end card share a position and scale at frame 630.
const landingX = X + (tall ? 242 : 568)
const landingY = Y - (tall ? 541 : 295)
const landingScale = tall ? 0.94 : 1
const landingSize = 254

function rush(f) {
  const cut = Math.floor(f / 15),
    t = f % 15,
    u = t / 15
  if (cut < 2) {
    sky(f, true)
    const isBell = cut === 0
    if (!isBell) rect(0, 0, W, H, 0, grad(0, H, W, 0, '#9befc6', '#e9ffe8'))
    for (let j = 0; j < 8; j++) {
      const r = (j + u) * 127
      dot(X, Y, r)
      stroke(isBell ? '#d8ccff77' : '#ffffffab', 4 + 8 * abs(cos(j * 0.7)))
    }
    const d = (isBell ? 1215 : 935) + 239 * (1 - out(t / 10)) + 117 * u
    plate(
      isBell ? 'bell' : 'check',
      isBell ? 0.5 - 0.47 * cos(u * 5) : 0.01 + 0.78 * out(u * 0.62),
      X,
      Y,
      d,
      -0.19 + 0.25 * u,
    )
    sparkles(X, Y, 479, t, 'white')
  } else if (cut < 4) {
    // Expand the two halves of the name on successive eighth notes.
    const first = cut === 2
    if (first) {
      rect(0, 0, W, H, 0, '#ffcaab')
      rays(X, Y, 2100, 18, '#ffb481', 0.16 - u * 0.08)
    } else threads(1 + u)
    const size = (first ? 726 : tall ? 340 : 518) * (0.9 + 0.1 * out(t / 8) + 0.045 * u)
    group(X, Y, (first ? -1 : 1) * 0.075 * (1 - u), 1, () => {
      title(first ? 't3' : 'muse', 0, 0, size, first ? ink : cream, 900)
    })
    if (first) sparkles(X, Y, 480, t)
  } else {
    const v = (f - 60) / 30
    sky(f)
    // Bank through a close pass, then pull back as the plane lands.
    for (let j = 0; j < 11; j++) {
      const r = 1360 * (1 - ((v + j / 11) % 1))
      dot(X, Y, r)
      stroke('#ffffff72', 1 + r / 123)
    }
    const x = lerp(X - 217, landingX, smooth(v))
    const y = lerp(Y + 172, landingY + 55, smooth(v))
    const scale = lerp(319, landingSize * landingScale, v) + 654 * sin(pi * v) ** 4
    trail(
      [
        [-280, H],
        [X - 222, H, X - 384, Y + 162, x, y],
      ],
      violet,
      5,
      -f * 5,
      [17, 20],
    )
    shadow('#37046733', 43, 46, () =>
      plane(x, y, scale, -0.59 + 0.32 * sin(v * tau), 0.17, -0.65 + 0.28 * sin(v * tau), 1),
    )
  }
}

// Nest the lavender and apricot waves around the title's clear space.
function waves(t) {
  rect(0, 0, W, H, 0, grad(0, 0, W, H, '#fff9ef', '#fff8f6', '#f4edff'))
  const drift = 24 * sin(t * 0.023)
  for (const upper of [true, false]) {
    group(upper ? 0 : W, upper ? 0 : H, upper ? 0 : pi, 1, () => {
      for (let i = 0; i < 4; i++) {
        const h = H * (tall ? 0.253 : 0.307) - (tall ? 92 : 70) * i
        c.beginPath()
        c.moveTo(-1, -1)
        c.lineTo(-1, h)
        c.bezierCurveTo(W * 0.17, h + 48 + drift, W * 0.196, h * 0.1 - i * 66, W * 0.415, h * 0.328 - i * 57)
        c.bezierCurveTo(W * 0.66, h * 0.68 - i * 40 - drift, W * 0.77, -32 - i * 106, W + 1, -36 - i * 40)
        c.closePath()
        const tones = upper
          ? ['#ece1ff', '#d7c1ff', '#bb99ff', '#a67bf3']
          : ['#ffeadb', '#ffd2b2', '#ffb57f', '#ff9d66']
        c.fillStyle = tones[i]
        c.fill()
      }
    })
  }
}
function resolve(t) {
  waves(t)
  const lift = out(t / 31)
  const orbit = sin(t * 0.042)
  group(landingX + 18 * orbit, landingY + 55 * (1 - lift) - 12 * orbit, 0, landingScale, () => {
    trail(
      [
        [-696, -491],
        [-765, -187, -499, 53, -324, -30],
        [-168, -104, -360, -164, -364, -49],
        [-369, 61, -212, 101, -39, 18],
      ],
      '#8058ce',
      4,
      -t * 1.5,
      [12, 16],
    )
    shadow('#30106820', 23, 22, () =>
      plane(0, 0, lerp(landingSize, 129, lift), -0.59 + 0.032 * orbit, 0.17, -0.65, 1),
    )
  })
  const titleY = Y - (tall ? 6 : 43)
  const entrance = out((t + 1) / 19)
  const size = tall ? 225 : 281
  const iconX = tall ? X : X - 567
  const iconY = tall ? titleY - 265 : titleY
  opacity(entrance, () => mark(iconX, iconY + 63 * (1 - entrance), 150 + 26 * entrance))
  opacity(entrance, () => title('t3-muse', tall ? X : X + 110, titleY + 74 * (1 - entrance), size, ink))
  const line = out((t - 8) / 23)
  opacity(line, () =>
    text(
      'Muse plans. T3 Code builds.',
      X,
      titleY + (tall ? 218 : 220) + 47 * (1 - line),
      tall ? 60 : 72,
      620,
      violet,
      'center',
      -0.022,
    ),
  )
  const link = out((t - 17) / 23)
  opacity(link, () =>
    text(
      'github.com/mzkmnk-labs/t3-muse',
      X,
      titleY + (tall ? 352 : 342) + 29 * (1 - link),
      tall ? 39 : 36,
      450,
      '#58446f',
      'center',
      -0.018,
    ),
  )
  star(X - (tall ? 355 : 776), titleY - (tall ? 264 : 159), 44 + 4 * orbit, '#ff9960', 0.16)
  star(X + (tall ? 415 : 738), titleY + (tall ? 404 : 127), 41 - 6 * orbit, '#9165df', -0.21)
}
export function draw(f) {
  if (f === 'cover') return resolve(77)
  if (f < 60) opening(f)
  else if (f < 120) type(f - 60)
  else if (f < 180) flight(f - 120)
  else if (f < 540) product(Math.floor((f - 180) / 120), (f - 180) % 120)
  else if (f < 630) rush(f - 540)
  else resolve(f - 630)
}
