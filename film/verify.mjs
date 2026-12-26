// Inspect the actual deliverables independently of the render process.
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readFileSync } from 'node:fs'

function streams(file) {
  return JSON.parse(
    execFileSync('ffprobe', ['-v', 'error', '-show_streams', '-count_frames', '-of', 'json', file], {
      encoding: 'utf8',
    }),
  ).streams
}
for (const [name, width, height] of [
  ['landscape', 1920, 1080],
  ['vertical', 1080, 1920],
]) {
  const file = 'output/t3-muse-' + name
  const [video, audio] = streams(file + '.mp4')
  const [cover] = streams(file + '.png')
  assert.deepEqual([cover.width, cover.height, cover.codec_name], [width, height, 'png'])
  assert.deepEqual(
    [video.width, video.height, video.pix_fmt, video.codec_name],
    [width, height, 'yuv420p', 'h264'],
  )
  assert.equal(video.avg_frame_rate, '60/1')
  assert.equal(video.r_frame_rate, '60/1')
  assert.equal(+video.nb_read_frames, 780)
  assert.equal(+video.duration, 13)
  assert.deepEqual([audio.codec_name, audio.channels, +audio.sample_rate], ['aac', 2, 48000])
  assert(Math.abs(+audio.duration - 13) < 0.024)
  const movie = readFileSync(file + '.mp4')
  assert(movie.indexOf('moov') > 0 && movie.indexOf('moov') < movie.indexOf('mdat'), 'fast start')
  execFileSync('ffmpeg', ['-v', 'error', '-xerror', '-i', file + '.mp4', '-f', 'null', '-'])
  console.log(name, width + 'x' + height, video.nb_read_frames + ' frames', movie.length + ' bytes')
}
