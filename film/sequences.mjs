// Flight plan. Cut numbers are counted in eighth notes (15 frames).
import { createCanvas } from '@napi-rs/canvas'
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
  round,
  abs,
  ink,
  violet,
  cream,
} from './art.mjs'
import { product } from './phone.mjs'

function louMedallion(x, y, size, angle, k, material) {
  group(x, y, angle, size / 800, () => {
    shadow('#44126430', 45, 25, () => dot(0, 0, 398, 'white'))
    dot(0, 0, 377, material)
    c.save()
    // The bob breaks the top edge while the jersey tucks into the rim.
    c.beginPath()
    c.arc(0, 0, 377, 0, pi)
    c.lineTo(-540, -534)
    c.lineTo(540, -534)
    c.lineTo(540, 0)
    c.clip()
    plate('lou', k, 0, -66, 935)
    c.restore()
  })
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
function field(f) {
  rect(0, 0, W, H, 0, grad(0, 0, W, H, '#5120b7', '#ad82ff', '#6034b9'))
  group(X, Y, 0.13, 1, () => {
    const d = 860 - 63 * out(f / 14),
      s = d * 0.816
    for (let row = -2; row <= 2; row++)
      for (let col = -2; col <= 2; col++) {
        if (!(row || col)) continue
        const x = col * s,
          y = row * s
        if (abs(x) > X + 500 || abs(y) > Y + 500) continue
        group(x, y, 0, 1, () => {
          shadow('#2c085c9c', 38, 30, () =>
            rect(
              -0.38 * d,
              -0.38 * d,
              0.76 * d,
              0.76 * d,
              132,
              grad(0, -310, 0, 290, '#f2deff', '#8c5ee7', '#7856ba'),
            ),
          )
          rect(-0.353 * d, -0.36 * d, 0.706 * d, 0.69 * d, 120, grad(0, -277, 65, 300, '#eadaff', '#ceb3ff'))
          star(0, 0, 145, '#986ddf', 0.07)
        })
      }
    shadow('#1d034f99', 56, 55, () =>
      plate('key', 0.15 + 0.45 * out(f / 22), 0, -36 + 35 * smooth(f / 14), d * 1.06),
    )
  })
}
// A screen-printed match frame. Dot size and ink come from the turntable.
const prints = new Map()
function print(k, x, y, d, angle, mode) {
  const idx = round(k * 80),
    key = mode + '-' + idx
  if (!prints.has(key)) {
    c.save()
    c.resetTransform()
    c.clearRect(0, 0, 700, 700)
    plate('lou', k, 350, 350, 700)
    c.restore()
    const pixels = c.getImageData(0, 0, 700, 700).data
    const canvas = createCanvas(1080, 1080),
      ctx = canvas.getContext('2d')
    for (let j = 0; j < 700; j += 5) {
      for (let i = (j % 2) * 2; i < 700; i += 5) {
        const n = (j * 700 + i) * 4
        if (pixels[n + 3] < 100) continue
        const l = (pixels[n] * 0.28 + pixels[n + 1] * 0.56 + pixels[n + 2] * 0.16) / 255
        ctx.fillStyle = mode ? (l > 0.55 ? '#ffd5a4' : '#e0a6ff') : l > 0.62 ? '#fff3c6' : '#b69cff'
        ctx.beginPath()
        ctx.arc(i * 1.54, j * 1.54, 0.24 + 5.35 * l, 0, tau)
        ctx.fill()
      }
    }
    prints.set(key, canvas)
  }
  rect(0, 0, W, H, 0, mode ? '#46129e' : '#170335')
  rays(X, Y, 2110, 21, mode ? '#6022bd' : '#271152', angle)
  image(prints.get(key), x, y, d, angle)
  sparkles(X, Y, 498, idx, '#fff')
}
function opening(f) {
  const cut = Math.floor(f / 15),
    t = f % 15,
    k = t / 15
  if (cut === 0) {
    sky(f)
    plate('cloud', 0, X - 535, Y - 234, 637, -0.16)
    plate('cloud', 1, X + 564, Y + 135, 885, 0.13)
    const zoom = 1 - out(t / 22)
    const size = tall ? 1260 : 1240
    if (tall) louMedallion(X, Y + 51, 1080 + 400 * zoom, -0.1 * k, 0.26 + 0.33 * k, violet)
    else plate('lou', 0.26 + 0.33 * k, X, Y + 59 - 81 * zoom, size + 552 * zoom, -0.1 * k)
    sparkles(X, Y + 60, 554, t, 'white')
    star(X + 258 - 173 * zoom, Y + 142, 66 * sin(k * pi), 'white', 0.31)
  } else if (cut === 1) field(t)
  else if (cut === 2)
    print(0.6 - 0.24 * k, X, Y + (tall ? 301 : 75), tall ? 1540 : 1280, 0.095 - 0.28 * k, false)
  else {
    rect(0, 0, W, H, 0, grad(0, 0, W, H, '#ffad75', '#ffdeca'))
    rays(X, Y, 2140, 16, '#fff8ef44', 0.2 + k * 0.08)
    const d = 810 - 127 * out(t / 16) - 109 * smooth((t - 9) / 6)
    louMedallion(X, Y + 28, d, -0.12 + 0.23 * k, 0.32 + 0.24 * k, '#ae8af7')
    sparkles(X, Y, 475, f, ink)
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
  } else if (cut === 2) field(14 - t)
  else if (cut === 3) print(0.29 + 0.43 * u, X, Y + 70, tall ? 1990 : 1400, 0.13 - 0.18 * u, true)
  else {
    sky(f)
    rays(X, Y, 2100, 19, '#fff9ee49', f * 0.003)
    const v = (f - 60) / 30
    const d = 1710 - 968 * out(v * 1.14) - 75 * v
    louMedallion(X, Y + 35, d, 0.08 - 0.2 * sin(v * pi), 0.98 - 0.64 * out(v), violet)
    sparkles(X, Y, 490, f)
  }
}
function resolve(f, cover = false) {
  const t = cover ? 77 : f
  const slide = out(t / 32),
    enter = out((t + 1) / 25),
    breath = sin(t * 0.04)
  const px = tall ? X : 1434,
    py = tall ? 648 : 552
  const x = lerp(X, px, slide),
    y = lerp(Y + 35, py, slide)
  const d = (tall ? 683 : 666) + breath * 6
  rect(0, 0, W, H, 0, grad(0, 0, W, H, '#fff9f5', '#fbf1ff', '#e6daff'))
  glow(px, py, 761, '#d8c3ff', '#e9ddff00')
  group(x, y, 0, 1, () => {
    trail(
      [
        [-401, 65],
        [-267, -194, 491, -342, 450, -48],
        [427, 145, -124, 317, -373, 236],
        [-469, 201, -467, 119, -401, 65],
      ],
      '#af88ee',
      3.5,
      -t * 1.5,
      [11, 15],
    )
    const k = 0.34 + 0.22 * out(t / 38) - 0.035 * smooth((t - 27) / 19)
    louMedallion(
      0,
      0,
      d,
      -0.07 + 0.09 * enter + 0.033 * breath,
      k,
      grad(0, -211, 0, 380, '#9b72fd', '#5825bd'),
    )
    star(-357, -249 + 11 * breath, 53, violet, -0.21)
    star(317, -307 - 7 * breath, 65, '#ff9957', 0.1)
    star(382, -212 + 9 * breath, 26, violet, 0.2)
    star(295, 229 - 10 * breath, 36, 'white', 0.13)
    const a = -0.42 - 0.041 * breath
    plane(-358 + 18 * breath, 235 - 16 * breath, 101, a, 0.18, -0.57, 1)
  })
  const tx = tall ? X : 546,
    ty = tall ? 1263 : 553
  const show = out((t - 11) / 17)
  opacity(show, () =>
    group(tx, ty + 53 * (1 - show), 0, 0.953 + 0.047 * show, () => {
      text('t3-muse', 0, 0, tall ? 213 : 227, 750, ink, 'center', -0.022)
    }),
  )
  const line = out((t - 16) / 20)
  opacity(line, () =>
    text('Muse plans. T3 Code builds.', tx, ty + 108 + 36 * (1 - line), 60, 620, violet, 'center', -0.022),
  )
  const link = out((t - 22) / 22)
  opacity(link, () =>
    text(
      'github.com/mzkmnk-labs/t3-muse',
      tx,
      ty + (tall ? 246 : 225) + 18 * (1 - link),
      tall ? 39 : 36,
      450,
      '#58446f',
      'center',
      -0.018,
    ),
  )
}
export function draw(f) {
  if (f === 'cover') return resolve(77, true)
  if (f < 60) opening(f)
  else if (f < 120) type(f - 60)
  else if (f < 180) flight(f - 120)
  else if (f < 540) product(Math.floor((f - 180) / 120), (f - 180) % 120)
  else if (f < 630) rush(f - 540)
  else resolve(f - 630)
}
