import { createCanvas } from '@napi-rs/canvas'
import { once } from 'node:events'
import { spawn } from 'node:child_process'
import { writeFileSync, mkdirSync, renameSync } from 'node:fs'
import { tall, W, H, prepare, surface } from './art.mjs'
import { draw } from './sequences.mjs'

const edition = tall ? 'vertical' : 'landscape'
const destination = 'output/t3-muse-' + edition
const directory = 'build/' + edition
mkdirSync(directory, { recursive: true })
mkdirSync('output', { recursive: true })
await prepare()
const frames = process.argv
  .slice(2)
  .filter((v) => /^\d+$/.test(v))
  .map(Number)
if (frames.length) {
  for (const f of frames) {
    draw(f)
    writeFileSync(directory + '/' + String(f).padStart(3, '0') + '.jpg', surface.toBuffer('image/jpeg', 94))
  }
} else {
  draw('cover')
  writeFileSync(destination + '.png', surface.toBuffer('image/png'))
  if (!process.argv.includes('--cover')) await render()
}

async function render() {
  const ffmpeg = spawn(
    'ffmpeg',
    [
      '-hide_banner',
      '-loglevel',
      'error',
      '-y',
      '-f',
      'rawvideo',
      '-pix_fmt',
      'rgba',
      '-video_size',
      W + 'x' + H,
      '-framerate',
      '60',
      '-i',
      'pipe:0',
      '-i',
      'build/mix.wav',
      '-vf',
      'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,noise=c0s=3:c0f=t+u',
      '-colorspace',
      'bt709',
      '-color_trc',
      'bt709',
      '-color_primaries',
      'bt709',
      '-c:v',
      'libx264',
      '-preset',
      'fast',
      '-profile:v',
      'high',
      '-level',
      '4.2',
      '-crf',
      '16',
      '-maxrate',
      '16M',
      '-bufsize',
      '26M',
      '-g',
      '120',
      '-c:a',
      'aac',
      '-b:a',
      '192k',
      '-movflags',
      '+faststart',
      directory + '/render.mp4',
    ],
    { stdio: ['pipe', 'ignore', 'inherit'] },
  )
  const finished = once(ffmpeg, 'close')
  const shutter = createCanvas(W, H),
    ctx = shutter.getContext('2d')
  // Integrate the shutter within each cut. No cross-cut frame blending.
  for (let f = 0; f < 780; f++) {
    const samples = f < 180 || (f >= 329 && f < 347) || (f >= 540 && f < 660) ? 3 : 1
    for (let j = 0; j < samples; j++) {
      draw(f + (0.58 * j) / samples)
      if (samples > 1) {
        ctx.globalAlpha = 1 / (j + 1)
        ctx.drawImage(surface, 0, 0)
      }
    }
    const pixels = (samples === 1 ? surface : shutter).data()
    if (!ffmpeg.stdin.write(pixels)) await once(ffmpeg.stdin, 'drain')
    if (f % 60 === 0) console.log(edition, f / 60, 'seconds')
  }
  ffmpeg.stdin.end()
  if ((await finished)[0]) throw new Error('FFmpeg encode failed')
  renameSync(directory + '/render.mp4', destination + '.mp4')
}
