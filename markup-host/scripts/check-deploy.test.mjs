import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { checkDeploy } from './check-deploy.mjs'

const VERSION = '2026.48.2'
const BASE = 'https://h.example/'
const PREFIX = `${BASE}ops/${VERSION}/`
const sha = (s) => createHash('sha256').update(s).digest('hex')

const GOOD_CSP =
  "sandbox allow-scripts allow-same-origin allow-downloads allow-modals; default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; " +
  "worker-src 'self' blob:; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; media-src 'self' data: blob:; " +
  "connect-src 'self'; frame-ancestors https://app.cnstruct.io https://cnstruct-markup-check.vercel.app http://localhost:* http://127.0.0.1:*; " +
  "form-action 'none'; base-uri 'none'; object-src 'none'"

const FILES = {}
for (let i = 0; i < 8; i++) FILES[`assets/f${i}.js`] = `file ${i}`
const SKIN_CSS = 'skin{}'
const skinHash = (css) => createHash('sha384').update(css).digest('base64')
const indexWith = (hash) =>
  `<html><link rel="stylesheet" href="./cnstruct-skin.css" integrity="sha384-${hash}" crossorigin="anonymous"></html>`
// index.html and the skin files are served on their own (index.html is edited after the manifest was made).
const EXTRA = { 'index.html': indexWith(skinHash(SKIN_CSS)), 'cnstruct-skin.css': SKIN_CSS, 'MODIFICATIONS.txt': 'mods' }
FILES['THIRD-PARTY-NOTICES.txt'] = 'notices'
const MANIFEST = Object.entries(FILES).map(([p, b]) => `${sha(b)}  ${p}`).join('\n') + '\n'

function goodHeaders() {
  return {
    'content-security-policy': GOOD_CSP,
    'x-content-type-options': 'nosniff',
    'referrer-policy': 'no-referrer',
    'cross-origin-resource-policy': 'cross-origin',
    'cache-control': 'no-cache',
  }
}
function badHeaders() {
  return { 'content-security-policy': "default-src 'none'; frame-ancestors https://evil.example", 'x-content-type-options': 'sniff' }
}

// Fake fetch: index.html gets `indexHeaders`; the wasm gets `wasmType`; other files are plain.
function fakeFetch(indexHeaders, { wasmType = 'application/wasm', tamper = {}, extra = {}, manifest = MANIFEST } = {}) {
  const served = { ...EXTRA, ...extra }
  return async (url) => {
    const u = String(url)
    const reply = (body, headers = {}, status = 200) => ({
      ok: status === 200, status,
      headers: { get: (k) => headers[k.toLowerCase()] ?? null },
      arrayBuffer: async () => Buffer.from(body),
      text: async () => String(body),
    })
    if (u === PREFIX + 'index.html') return reply(served['index.html'], indexHeaders)
    for (const rel of ['cnstruct-skin.css', 'MODIFICATIONS.txt']) {
      if (u === PREFIX + rel) return rel in served && served[rel] !== null ? reply(served[rel]) : reply('', {}, 404)
    }
    if (u === PREFIX + 'pdfjs/web/wasm/openjpeg.wasm') return reply('wasm', { 'content-type': wasmType })
    if (u === PREFIX + 'MANIFEST.sha256') return reply(manifest)
    const rel = u.startsWith(PREFIX) ? u.slice(PREFIX.length) : null
    if (rel && rel in FILES) return reply(tamper[rel] ?? FILES[rel])
    return reply('', {}, 404)
  }
}

test('a correct deploy passes', async () => {
  assert.deepEqual(await checkDeploy(BASE, fakeFetch(goodHeaders())), [])
})

test('missing sandbox, wrong frame-ancestors, sniffing and wasm type are each reported', async () => {
  const problems = await checkDeploy(BASE, fakeFetch(badHeaders(), { wasmType: 'text/plain' }))
  assert.ok(problems.includes('CSP lacks: sandbox allow-scripts allow-same-origin allow-downloads allow-modals'))
  assert.ok(problems.includes('CSP frame-ancestors lacks https://app.cnstruct.io'))
  assert.ok(problems.includes('X-Content-Type-Options is not nosniff'))
  assert.ok(problems.includes('wasm served as text/plain'))
})

test('a sampled file whose bytes differ from the manifest is reported', async () => {
  // Every file except index.html (served separately) comes back with different bytes.
  const tamper = Object.fromEntries(Object.keys(FILES).map((p) => [p, 'changed']))
  const problems = await checkDeploy(BASE, fakeFetch(goodHeaders(), { tamper }))
  assert.ok(problems.some((p) => p.startsWith('hash mismatch: ')))
})

test('a missing deploy reports the failing URL status', async () => {
  const none = async () => ({ ok: false, status: 404, headers: { get: () => null }, arrayBuffer: async () => Buffer.alloc(0), text: async () => '' })
  const problems = await checkDeploy(BASE, none)
  assert.ok(problems.some((p) => p.includes('404')))
})

test('an index.html that does not link the skin is reported', async () => {
  const extra = { 'index.html': '<html></html>' }
  const problems = await checkDeploy(BASE, fakeFetch(goodHeaders(), { extra }))
  assert.ok(problems.includes('index.html does not link cnstruct-skin.css'))
})

test('a missing skin css or MODIFICATIONS.txt is reported', async () => {
  const extra = { 'cnstruct-skin.css': null, 'MODIFICATIONS.txt': null }
  const problems = await checkDeploy(BASE, fakeFetch(goodHeaders(), { extra }))
  assert.ok(problems.includes('cnstruct-skin.css missing'))
  assert.ok(problems.includes('MODIFICATIONS.txt missing'))
})

test('a skin css that does not match the integrity in index.html is reported', async () => {
  const extra = { 'cnstruct-skin.css': 'other{}' }
  const problems = await checkDeploy(BASE, fakeFetch(goodHeaders(), { extra }))
  assert.ok(problems.includes('cnstruct-skin.css does not match its integrity hash'))
})

test('index.html is not hashed against the manifest, even when the manifest lists the original', async () => {
  // Few entries, so the sample covers every one of them, index.html included.
  const original = '<html>original, before the skin link</html>'
  const manifest = [`${sha(original)}  index.html`, `${sha(FILES['assets/f0.js'])}  assets/f0.js`].join('\n') + '\n'
  assert.deepEqual(await checkDeploy(BASE, fakeFetch(goodHeaders(), { manifest })), [])
})
