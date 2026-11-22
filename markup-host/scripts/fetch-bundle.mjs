// Download the pinned official Open PDF Studio web bundle, check it, unpack it unmodified.
// Run from markup-host/:  node scripts/fetch-bundle.mjs
import { createHash } from 'node:crypto'
import { createReadStream, existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { execFileSync } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const PIN_PATH = 'ops-pin.json'

export function readPin(path) {
  const pin = JSON.parse(readFileSync(path, 'utf8'))
  for (const key of ['version', 'tag', 'asset', 'url', 'sha256', 'commit']) {
    if (typeof pin[key] !== 'string' || !pin[key]) throw new Error(`pin: ${key} is missing`)
  }
  if (!/^[0-9a-f]{64}$/.test(pin.sha256)) throw new Error('pin: sha256 must be 64 hex characters')
  if (!/^[0-9a-f]{40}$/.test(pin.commit)) throw new Error('pin: commit must be 40 hex characters')
  return pin
}

export function sha256File(path) {
  return new Promise((resolve, reject) => {
    const hash = createHash('sha256')
    createReadStream(path).on('data', (c) => hash.update(c)).on('error', reject).on('end', () => resolve(hash.digest('hex')))
  })
}

export async function verifyManifest(dir) {
  const manifest = join(dir, 'MANIFEST.sha256')
  if (!existsSync(manifest)) return ['missing: MANIFEST.sha256']
  const problems = []
  for (const line of readFileSync(manifest, 'utf8').split('\n')) {
    if (!line.trim()) continue
    const m = /^([0-9a-f]{64}) {2}(.+)$/.exec(line)
    if (!m) { problems.push(`bad manifest line: ${line}`); continue }
    const [, expected, rel] = m
    if (rel.split('/').includes('..') || rel.startsWith('/')) { problems.push(`unsafe path: ${rel}`); continue }
    const file = join(dir, rel)
    if (!existsSync(file)) problems.push(`missing: ${rel}`)
    else if ((await sha256File(file)) !== expected) problems.push(`hash mismatch: ${rel}`)
  }
  return problems
}

export function checkSource(dir, pin) {
  const file = join(dir, 'bron.json')
  if (!existsSync(file)) return ['missing: bron.json']
  let bron
  try { bron = JSON.parse(readFileSync(file, 'utf8')) } catch { return ['bron.json is not valid JSON'] }
  const problems = []
  if (bron.versie !== pin.version) problems.push('bron.json versie does not match the pin')
  if (bron.tag !== pin.tag) problems.push('bron.json tag does not match the pin')
  if (bron.commit !== pin.commit) problems.push('bron.json commit does not match the pin')
  return problems
}

// Fetch, check and unpack. Throws on any problem. The temporary download is removed on every path.
export async function fetchBundle(pin, { fetchFn = fetch, tmpRoot = tmpdir(), distRoot = 'dist' } = {}) {
  const work = mkdtempSync(join(tmpRoot, 'ops-bundle-'))
  const target = join(distRoot, 'ops', pin.version)
  try {
    const res = await fetchFn(pin.url, { redirect: 'follow' })
    if (!res.ok) throw new Error(`download failed: HTTP ${res.status}`)
    const archive = join(work, pin.asset)
    writeFileSync(archive, Buffer.from(await res.arrayBuffer()))
    const actual = await sha256File(archive)
    if (actual !== pin.sha256) throw new Error(`archive checksum ${actual} does not match the pin`)
    rmSync(target, { recursive: true, force: true })
    mkdirSync(target, { recursive: true })
    try {
      execFileSync('tar', ['-xzf', archive, '-C', target], { stdio: 'inherit' })
      const problems = [...(await verifyManifest(target)), ...checkSource(target, pin)]
      if (!existsSync(join(target, 'index.html'))) problems.push('missing: index.html')
      if (problems.length) throw new Error(problems.join('\n'))
    } catch (err) {
      rmSync(target, { recursive: true, force: true })
      throw err
    }
    const count = readFileSync(join(target, 'MANIFEST.sha256'), 'utf8').split('\n').filter((l) => l.trim()).length
    return `verified ${count} files for Open PDF Studio ${pin.version}`
  } finally {
    rmSync(work, { recursive: true, force: true })
  }
}

export async function main() {
  try {
    console.log(await fetchBundle(readPin(PIN_PATH)))
  } catch (err) {
    console.error(String(err.message || err))
    process.exitCode = 1
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) await main()
