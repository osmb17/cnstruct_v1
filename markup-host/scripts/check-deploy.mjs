// Check a deployed copy of the bundle host: security headers, wasm type, and file hashes, and the cnstruct skin.
// Run:  node markup-host/scripts/check-deploy.mjs https://cnstruct-markup.vercel.app/
import { createHash } from 'node:crypto'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { readPin } from './fetch-bundle.mjs'

const SANDBOX = 'sandbox allow-scripts allow-same-origin allow-downloads allow-modals'
const FRAME_ANCESTORS = [
  'https://app.cnstruct.io',
  'https://cnstruct-markup-check.vercel.app',
  'http://localhost:*',
  'http://127.0.0.1:*',
]
const SAMPLE_COUNT = 5
const PIN_PATH = join(dirname(fileURLToPath(import.meta.url)), '..', 'ops-pin.json')

// Spread the sample across the sorted manifest so it covers more than one folder.
function pickSample(entries, n) {
  if (entries.length <= n) return entries
  return Array.from({ length: n }, (_, i) => entries[Math.floor((i * entries.length) / n)])
}

export async function checkDeploy(baseUrl, fetchImpl = fetch) {
  const { version } = readPin(PIN_PATH)
  const prefix = `${baseUrl.replace(/\/*$/, '/')}ops/${version}/`
  const problems = []

  const get = async (rel) => {
    try {
      const res = await fetchImpl(prefix + rel)
      if (!res.ok) { problems.push(`${rel}: HTTP ${res.status}`); return null }
      return res
    } catch (err) {
      problems.push(`${rel}: ${err.message}`)
      return null
    }
  }

  const getOrReport = async (rel, message) => {
    try {
      const res = await fetchImpl(prefix + rel)
      if (res.ok) return res
    } catch { /* reported below */ }
    problems.push(message)
    return null
  }

  const index = await get('index.html')
  if (index) {
    const csp = index.headers.get('content-security-policy') ?? ''
    const directives = csp.split(';').map((d) => d.trim())
    if (!directives.includes(SANDBOX)) problems.push(`CSP lacks: ${SANDBOX}`)
    const fa = (directives.find((d) => d.startsWith('frame-ancestors ')) ?? '').split(/\s+/).slice(1)
    for (const origin of FRAME_ANCESTORS) {
      if (!fa.includes(origin)) problems.push(`CSP frame-ancestors lacks ${origin}`)
    }
    if (index.headers.get('x-content-type-options') !== 'nosniff') problems.push('X-Content-Type-Options is not nosniff')
    if (index.headers.get('referrer-policy') !== 'no-referrer') problems.push('Referrer-Policy is not no-referrer')
    if (index.headers.get('cross-origin-resource-policy') !== 'cross-origin') problems.push('Cross-Origin-Resource-Policy is not cross-origin')
    if (index.headers.get('cache-control') !== 'no-cache') problems.push('index.html Cache-Control is not no-cache')
  }

  // index.html is edited by apply-skin, so it is checked here instead of against the manifest.
  const linkTag = index ? /<link\b[^>]*href="\.\/cnstruct-skin\.css"[^>]*>/i.exec(await index.text()) : null
  if (index && !linkTag) problems.push('index.html does not link cnstruct-skin.css')
  const skin = await getOrReport('cnstruct-skin.css', 'cnstruct-skin.css missing')
  if (skin && linkTag) {
    const expected = /integrity="sha384-([^"]+)"/.exec(linkTag[0])?.[1]
    const actual = createHash('sha384').update(Buffer.from(await skin.arrayBuffer())).digest('base64')
    if (actual !== expected) problems.push('cnstruct-skin.css does not match its integrity hash')
  }
  await getOrReport('MODIFICATIONS.txt', 'MODIFICATIONS.txt missing')

  const wasm = await get('pdfjs/web/wasm/openjpeg.wasm')
  if (wasm) {
    const type = (wasm.headers.get('content-type') ?? '').split(';')[0].trim()
    if (type !== 'application/wasm') problems.push(`wasm served as ${type || 'no content type'}`)
  }

  const manifest = await get('MANIFEST.sha256')
  if (manifest) {
    const entries = []
    for (const line of (await manifest.text()).split('\n')) {
      const m = /^([0-9a-f]{64}) {2}(.+)$/.exec(line)
      if (m && m[2] !== 'MANIFEST.sha256' && m[2] !== 'index.html') entries.push({ hash: m[1], rel: m[2] })
    }
    if (!entries.length) problems.push('MANIFEST.sha256 lists no files')
    entries.sort((a, b) => (a.rel < b.rel ? -1 : 1))
    for (const { hash, rel } of pickSample(entries, SAMPLE_COUNT)) {
      const res = await get(rel.split('/').map(encodeURIComponent).join('/'))
      if (!res) continue
      const actual = createHash('sha256').update(Buffer.from(await res.arrayBuffer())).digest('hex')
      if (actual !== hash) problems.push(`hash mismatch: ${rel}`)
    }
  }
  return problems
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const base = process.argv[2]
  if (!base) { console.error('usage: node scripts/check-deploy.mjs <base-url>'); process.exit(2) }
  const problems = await checkDeploy(base)
  for (const p of problems) console.error(p)
  if (problems.length) process.exit(1)
  console.log('deploy OK')
}
