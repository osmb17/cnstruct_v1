import { test } from 'node:test'
import assert from 'node:assert/strict'
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { tmpdir } from 'node:os'
import { join, dirname } from 'node:path'
import { readdirSync } from 'node:fs'
import { readPin, verifyManifest, checkSource, fetchBundle } from './fetch-bundle.mjs'

const sha = (s) => createHash('sha256').update(s).digest('hex')

function makeBundle(files, bron) {
  const dir = mkdtempSync(join(tmpdir(), 'bundle-'))
  const lines = []
  for (const [path, body] of Object.entries(files).sort()) {
    mkdirSync(dirname(join(dir, path)), { recursive: true })
    writeFileSync(join(dir, path), body)
    lines.push(`${sha(body)}  ${path}`)
  }
  writeFileSync(join(dir, 'MANIFEST.sha256'), lines.join('\n') + '\n')
  if (bron) writeFileSync(join(dir, 'bron.json'), JSON.stringify(bron))
  return dir
}

const PIN = {
  version: '2026.48.2', tag: 'v2026.48.2', asset: 'a.tar.gz', url: 'https://example.invalid/a.tar.gz',
  sha256: 'a'.repeat(64), commit: 'e'.repeat(40),
}
const pin = (over = {}) => ({ ...PIN, ...over })
function writePin(over = {}) {
  const dir = mkdtempSync(join(tmpdir(), 'pin-'))
  const p = join(dir, 'ops-pin.json')
  writeFileSync(p, JSON.stringify(pin(over)))
  return p
}

test('verifyManifest passes an intact bundle', async () => {
  const dir = makeBundle({ 'index.html': 'a', 'assets/x.js': 'b' })
  assert.deepEqual(await verifyManifest(dir), [])
})
test('verifyManifest names a changed and a missing file', async () => {
  const dir = makeBundle({ 'index.html': 'a', 'assets/x.js': 'b' })
  writeFileSync(join(dir, 'assets/x.js'), 'tampered'); rmSync(join(dir, 'index.html'))
  assert.deepEqual((await verifyManifest(dir)).sort(), ['hash mismatch: assets/x.js', 'missing: index.html'])
})
test('verifyManifest reports a missing manifest', async () => {
  const dir = mkdtempSync(join(tmpdir(), 'bundle-'))
  assert.deepEqual(await verifyManifest(dir), ['missing: MANIFEST.sha256'])
})
test('checkSource requires bron.json to match the pin', () => {
  const dir = makeBundle({}, { versie: '2026.48.2', tag: 'v2026.48.2', commit: 'f'.repeat(40) })
  assert.deepEqual(checkSource(dir, pin()), ['bron.json commit does not match the pin'])
})
test('checkSource passes a matching bron.json', () => {
  const dir = makeBundle({}, { versie: '2026.48.2', tag: 'v2026.48.2', commit: 'e'.repeat(40) })
  assert.deepEqual(checkSource(dir, pin()), [])
})
test('readPin accepts a valid pin', () => { assert.equal(readPin(writePin()).version, '2026.48.2') })
test('readPin refuses a short checksum', () => { assert.throws(() => readPin(writePin({ sha256: 'abc' }))) })
test('readPin refuses a short commit', () => { assert.throws(() => readPin(writePin({ commit: 'abc' }))) })

test('fetchBundle removes the temporary download when the checksum does not match', async () => {
  const tmpRoot = mkdtempSync(join(tmpdir(), 'tmproot-'))
  const distRoot = mkdtempSync(join(tmpdir(), 'distroot-'))
  const fetchFn = async () => ({ ok: true, arrayBuffer: async () => new TextEncoder().encode('not the real archive').buffer })
  await assert.rejects(fetchBundle(pin(), { fetchFn, tmpRoot, distRoot }), /does not match the pin/)
  assert.deepEqual(readdirSync(tmpRoot), [])
  assert.deepEqual(readdirSync(distRoot), [])
})
test('fetchBundle removes the temporary download when the download fails', async () => {
  const tmpRoot = mkdtempSync(join(tmpdir(), 'tmproot-'))
  const fetchFn = async () => ({ ok: false, status: 404 })
  await assert.rejects(fetchBundle(pin(), { fetchFn, tmpRoot, distRoot: tmpRoot }), /HTTP 404/)
  assert.deepEqual(readdirSync(tmpRoot), [])
})
