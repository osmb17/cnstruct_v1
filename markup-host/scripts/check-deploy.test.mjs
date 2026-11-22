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
FILES['index.html'] = '<html></html>'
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
function fakeFetch(indexHeaders, { wasmType = 'application/wasm', tamper = {} } = {}) {
  return async (url) => {
    const u = String(url)
    const reply = (body, headers = {}, status = 200) => ({
      ok: status === 200, status,
      headers: { get: (k) => headers[k.toLowerCase()] ?? null },
      arrayBuffer: async () => Buffer.from(body),
      text: async () => String(body),
    })
    if (u === PREFIX + 'index.html') return reply(FILES['index.html'], indexHeaders)
    if (u === PREFIX + 'pdfjs/web/wasm/openjpeg.wasm') return reply('wasm', { 'content-type': wasmType })
    if (u === PREFIX + 'MANIFEST.sha256') return reply(MANIFEST)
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
  const tamper = Object.fromEntries(Object.keys(FILES).filter((p) => p !== 'index.html').map((p) => [p, 'changed']))
  const problems = await checkDeploy(BASE, fakeFetch(goodHeaders(), { tamper }))
  assert.ok(problems.some((p) => p.startsWith('hash mismatch: ')))
})

test('a missing deploy reports the failing URL status', async () => {
  const none = async () => ({ ok: false, status: 404, headers: { get: () => null }, arrayBuffer: async () => Buffer.alloc(0), text: async () => '' })
  const problems = await checkDeploy(BASE, none)
  assert.ok(problems.some((p) => p.includes('404')))
})
