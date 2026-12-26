// Recreate the LP's Muse conversation at native 393-point width. The crop
// follows the active messages. Chrome and content move together.
import {
  c,
  avatar,
  grad,
  glow,
  dot,
  rect,
  text,
  path,
  stroke,
  image,
  group,
  opacity,
  shadow,
  tall,
  W,
  H,
  X,
  smooth,
  out,
  pop,
  ink,
  cream,
  violet,
  peach,
  pi,
  sin,
  cos,
  star,
  trail,
  plate,
  plane,
} from './art.mjs'

const black = '#171619'
function glass(x, y, w, h) {
  shadow('#1918281b', 9, 4, () =>
    rect(x, y, w, h, h / 2, grad(x, y, x + 4, y + h, 'white', '#f8f8f9', 'white')),
  )
  stroke('#11132024', 0.6)
}
function header() {
  text('9:41', 37, 35, 17, 750, black, 'left', -0.015)
  rect(133, 11, 127, 36, 20, 'black')
  dot(240, 29, 7, '#0a0c12')
  dot(240, 29, 3, '#161927')
  for (let i = 0; i < 4; i++) rect(294 + 4.7 * i, 35 - i * 2.4, 3.2, 4 + i * 2.4, 2, black)
  path('M317 30q7-6 14 0M320 33q4-3.5 8 0M323 36l1 1 1-1', black, 2.6)
  rect(337, 26, 24, 12, 4, '#b7b7b9')
  rect(338.4, 27.4, 18, 9.2, 2.7, black)
  rect(362, 30, 1.7, 4, 1, '#aeb0b3')
  glass(16, 59, 45, 45)
  path('M28 78h21 M28 85h21', black, 2.1)
  glass(276, 59, 101, 45)
  path(
    'M295 71 q2 -1 3 1 l2.3 5 q.5 1 -2 3 q1 4 6 6 q2 -3 4 -2 l4 2 q2 1 0 4 q-2 3 -7 1 q-11 -4 -13 -16 q0 -3 3 -4Z',
    black,
    1.85,
  )
  path(
    'M340 77h20v5h-20z M342 82v10h16V82 M350 77v15 M350 77 C335 77 345 63 350 77 C365 77 355 63 350 77',
    black,
    1.8,
  )
  glass(173, 118, 47, 34)
  text('Lou', 196.5, 141, 12.5, 750, black, 'center', -0.01)
  shadow('#100e231d', 8, 3, () => dot(196.5, 93, 34, 'white'))
  c.save()
  dot(196.5, 93, 34)
  c.clip()
  image(avatar, 196.5, 93, 68)
  c.restore()
}
function phoneShell(f) {
  // Multiple machined edges and travelling glints on the bezel.
  const m = 38 * sin(f * 0.017)
  const rim = grad(
    -20,
    -4,
    412,
    470 + m,
    '#32313c',
    '#ede8ff',
    '#817b82',
    '#fff',
    '#3c3943',
    '#a9a6b4',
    '#292734',
    '#fff',
  )
  shadow('#16063036', 65, 29, () => rect(-15, -15, 423, 882, 71, '#25232a'), -9)
  for (const [x, y, h] of [
    [-18, 143, 34],
    [-18, 209, 62],
    [-18, 291, 62],
    [403, 240, 104],
  ]) {
    rect(
      x,
      y,
      8,
      h,
      3,
      grad(x, y, x, y + h, '#262334', '#e0dee6', '#686771', '#333039', '#d9d7e3', '#22212b'),
    )
  }
  rect(-15, -15, 423, 882, 71, rim)
  rect(-11.8, -11.8, 416.6, 875.6, 68, grad(-2, 0, 398, 280, '#eceaf2', '#27242c', '#87848c', '#fff'))
  rect(-10.7, -10.7, 414.4, 873.4, 67, '#0e0e11')
  rect(-8, -8, 409, 868, 65, grad(-1, 123, 295, 162, '#141318', '#050506', '#111114'))
  rect(0, 0, 393, 852, 56, '#fcfcfc')
}
function bubble(lines, right, y, age) {
  if (age < 0) return
  const t = out(age / 13)
  const h = 26 + lines.length * 23.6
  c.font = '17.6px DM450'
  c.letterSpacing = '-.25px'
  const w = Math.ceil(Math.max(...lines.map((line) => c.measureText(line).width))) + 34
  const x = right ? 377 : 16
  opacity(t, () =>
    group(x, y + h + 22 * (1 - t), 0, 0.82 + 0.18 * pop(age / 18), () => {
      const dx = right ? -w : 0
      rect(dx, -h, w, h, 23, right ? '#f7efdc' : '#e9eaec')
      lines.forEach((line, i) => text(line, dx + 16, -h + 31 + i * 23.6, 17.6, 450, black, 'left', -0.014))
    }),
  )
}
const chat = [
  [['Add a dark mode toggle.'], true],
  [['I sent the brief to a new', 'T3 Code thread.'], false],
  [['T3 Code needs permission', 'to run the tests. Allow it?'], false],
  [['Yes, run them.'], true],
  [['[t3-muse] "Add dark mode"', 'completed.'], true],
  [['The PR is ready.', 'All checks passed.'], false],
]
function phone(i, t) {
  const arrival = 1 - out(t / 23),
    leave = smooth((t - 109) / 16)
  const sign = i === 1 ? -1 : 1
  const x = tall ? X : X + sign * (460 + arrival * 88 + leave * 110)
  const y = tall ? 848 + arrival * 55 : 126 + arrival * 89
  const d = tall ? 2.23 : 2.035
  const move = out(t / 50)
  const zoom = i === 1 ? (tall ? 0.055 : 0.127) : 0
  const scale = d * (0.955 + (0.052 * t) / 120 + (0.041 + zoom) * move)
  const angle = sign * (0.076 - (0.059 * t) / 120 + arrival * 0.074 + leave * 0.052)
  const scroll = out((t - 26) / 24)
  group(
    x,
    y - 15 * scroll - ((tall ? 38 : 59) * t) / 120 - (tall ? 20 : 125 * Number(i === 1)) * move,
    angle,
    scale,
    () => {
      c.translate(-196.5, 0)
      phoneShell(t + i * 120)
      c.save()
      rect(0, 0, 393, 852, 56)
      c.clip()
      header()
      c.save()
      rect(0, 158, 393, 690, 0)
      c.clip()
      const current = i * 2
      const offset = i === 0 ? 228 - 14 * scroll : 302 - 36 * scroll
      for (let j = current - 1; j <= current + 1; j++) {
        if (j < 0) continue
        const [lines, right] = chat[j]
        const top = offset + [i === 1 ? -85 : -61, 0, i === 0 ? 61 : 85][j - current + 1]
        bubble(lines, right, top, j === current + 1 ? t - 29 : j === current ? t + 3 : t + 20)
      }
      rect(0, 157, 393, 15, 0, grad(0, 157, 0, 172, '#fcfcfc', '#fcfcfc00'))
      c.restore()
      if (i === 1 && t >= 29 && t < 56) {
        const k = out((t - 29) / 27)
        opacity(1 - k, () => {
          dot(338, offset + 110, 8 + 74 * k)
          stroke('#c67e24', 2.7)
        })
      }
      rect(0, 0, 393, 852, 0, grad(-190 + t * 5, 0, 80 + t * 5, 80, '#ffffff00', '#ffffff29', '#ffffff00'))
      c.restore()
    },
  )
}
const titles = [
  ['Muse sends', 'the brief.'],
  ['Approve', 'in chat.'],
  ['Gadget', 'wakes Muse.'],
]
export function product(i, t) {
  const night = i === 2
  const fill = [
    ['#e7dbff', '#b698ff'],
    ['#fff0dc', '#ffbc87'],
    ['#180836', '#5521aa'],
  ][i]
  rect(0, 0, W, H, 0, grad(0, 0, 0.38 * W, H, ...fill))
  const anchor = tall ? X : i === 1 ? 1430 : 476
  const accent = [violet, '#9b3b09', '#d4b7ff'][i]
  const fg = night ? cream : ink
  const v = tall ? 0.83 : 1
  glow(anchor, tall ? 370 : 610, 900, night ? '#8c54ff80' : '#fff8f6ba', '#fff8f600')
  // Linework carries the path of the brief through all three scenes.
  group(anchor, tall ? 236 : 332, 0, v, () => {
    const f = t / 120
    if (i === 0) {
      trail(
        [
          [-920, 210],
          [-600, 270, -188, 166, -227, 29],
          [-250, -62, -382, 24, -254, 84],
          [-185, 116, -50, 38, 19, -15],
        ],
        '#7340c4',
        4,
        -t * 2.2,
      )
      const k = out(t / 30)
      plane(
        9 - 395 * (1 - k) + f * 95,
        16 + 58 * (1 - k) - f * 91,
        159,
        -0.54 - 0.4 * (1 - k),
        0.15,
        -0.64 + 0.24 * sin(t * 0.04),
        1,
      )
    } else if (i === 1) {
      const hit = pop((t - 36) / 24)
      for (let j = 0; j < 3; j++) {
        const r = (t / 66 + j / 3) % 1
        opacity((1 - r) * 0.8, () => {
          dot(0, -18, 140 + r * 190)
          stroke('#ffffff', 5 - 3 * r)
        })
      }
      plate(
        'decision',
        0.12 * out(t / 24) + 0.88 * smooth((t - 29) / 18),
        0,
        -18 + 8 * sin(t * 0.05),
        339 + 47 * hit + 27 * sin(pi * smooth((t - 29) / 18)),
        -0.22 + 0.12 * hit,
      )
    } else {
      const a = sin(t * 0.274) * Math.exp(-t / 55)
      for (let j = 0; j < 3; j++) {
        const r = (t / 48 + j / 3) % 1
        for (const s of [0, pi]) {
          c.beginPath()
          c.arc(0, -17, 152 + 128 * r, s - 0.42, s + 0.42)
          opacity((1 - r) * 0.8, () => stroke('#d9bfff', 7 - 4 * r))
        }
      }
      plate('bell', 0.5 + 0.49 * a, 0, -23 + 11 * cos(t * 0.05), 430, -0.16)
    }
    star(-198, -93, 26 + 11 * sin(t * 0.087), night ? peach : '#fff', 0.14)
    star(221, 63, 38 + 9 * cos(t * 0.116), night ? cream : accent, -0.18)
  })
  const size = tall ? 115 : 132
  titles[i].forEach((line, j) => {
    const enter = out((t + 3 - 5 * j) / 18)
    const exit = smooth((t - 108 - j * 3) / 15)
    const baseline = (tall ? 468 : 657) + size * 0.944 * j
    group(anchor, baseline + (1 - enter) * 61 - 53 * exit, 0, 1, () => {
      opacity((0.22 + 0.78 * enter) * (1 - 0.86 * exit), () =>
        text(line, 0, 0, size, 750, j ? accent : fg, 'center', -0.021),
      )
    })
  })
  phone(i, t)
}
