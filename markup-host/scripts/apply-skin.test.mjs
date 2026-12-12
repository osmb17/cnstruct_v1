import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { cpSync, mkdtempSync, mkdirSync, readFileSync, readdirSync, writeFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { applySkin, checkSkinCoverage, orangeVariables, uncovered } from './apply-skin.mjs'

const SKIN_DIR = join(dirname(fileURLToPath(import.meta.url)), '..', 'skin')
const skinCss = readFileSync(join(SKIN_DIR, 'cnstruct-skin.css'), 'utf8')

const BUNDLE_CSS =
  ':root,[data-theme=default]{--theme-accent:#D97706;--theme-hover:rgba(217, 119, 6, .1);--theme-bg:#1e1e1e;' +
  '--theme-a:#ea580c;--theme-b:#B45309;--theme-c:#f59e0b80;--theme-text:#36363E}' +
  '[data-theme=warm-ember]{--theme-ember:#D97706}' +
  '[data-theme=light]{--theme-light:#EA580C}'

test('orangeVariables finds hex and rgba oranges and ignores other variables and other themes', () => {
  assert.deepEqual(
    orangeVariables(BUNDLE_CSS),
    ['--theme-accent', '--theme-hover', '--theme-a', '--theme-b', '--theme-c'],
  )
})

test('orangeVariables accepts a quoted selector and tight rgba spacing', () => {
  const css = ':root,[data-theme="default"]{--theme-x:rgba(217,119,6,.5);--theme-y:#fff}'
  assert.deepEqual(orangeVariables(css), ['--theme-x'])
})

test('orangeVariables returns nothing when there is no default rule', () => {
  assert.deepEqual(orangeVariables('[data-theme=light]{--theme-a:#D97706}'), [])
})

test('uncovered lists the orange names the skin does not set', () => {
  const skin = ':root:not([data-theme]), [data-theme="default"] { --theme-accent: #6fa8dc; --theme-a: #5b98d0; }'
  assert.deepEqual(uncovered(BUNDLE_CSS, skin), ['--theme-hover', '--theme-b', '--theme-c'])
})

test('the shipped skin covers every orange variable of the pinned build', () => {
  const dir = join(dirname(fileURLToPath(import.meta.url)), '..', 'dist', 'ops')
  let built
  try {
    const v = readdirSync(dir)[0]
    const assets = join(dir, v, 'assets')
    built = readFileSync(join(assets, readdirSync(assets).find((f) => /^index-.*\.css$/.test(f))), 'utf8')
  } catch { return }  // bundle not fetched: covered by the real build step
  assert.deepEqual(uncovered(built, skinCss), [])
})

test('the skin never uses a bare :root selector', () => {
  const noComments = skinCss.replace(/\/\*[\s\S]*?\*\//g, '')
  const selectors = noComments.split('}').map((r) => r.split('{')[0]).flatMap((s) => s.split(',')).map((s) => s.trim()).filter(Boolean)
  assert.ok(selectors.length > 0)
  for (const s of selectors) assert.notEqual(s, ':root')
  assert.ok(selectors.includes(':root:not([data-theme])'))
  assert.ok(selectors.includes('[data-theme="default"]'))
})

const INDEX =
  '<html><head><link rel="icon" href="./favicon.ico">' +
  '<link rel="stylesheet" href="./a.css" integrity="sha384-AAA" crossorigin="anonymous">\n' +
  '<link rel="stylesheet" href="./assets/b.css" integrity="sha384-BBB" crossorigin="anonymous">\n' +
  '<script src="./x.js"></script></head></html>'

function makeBundle() {
  const dir = mkdtempSync(join(tmpdir(), 'skin-'))
  mkdirSync(join(dir, 'assets'))
  writeFileSync(join(dir, 'index.html'), INDEX)
  writeFileSync(join(dir, 'a.css'), 'a{}')
  writeFileSync(join(dir, 'assets', 'b.css'), 'b{}')
  return dir
}
const snapshot = (dir, skip) => Object.fromEntries(
  ['a.css', 'assets/b.css'].concat(skip ? [] : ['index.html']).map((f) => [f, readFileSync(join(dir, f), 'utf8')]))

test('applySkin inserts one link after the last stylesheet link, with the css hash', () => {
  const dir = makeBundle()
  try {
    const before = snapshot(dir, true)
    applySkin(dir, SKIN_DIR)
    const html = readFileSync(join(dir, 'index.html'), 'utf8')
    const hash = createHash('sha384').update(readFileSync(join(dir, 'cnstruct-skin.css'))).digest('base64')
    const link = `<link rel="stylesheet" href="./cnstruct-skin.css" integrity="sha384-${hash}" crossorigin="anonymous">`
    assert.equal(html.split('cnstruct-skin.css').length - 1, 1)
    assert.ok(html.includes(link))
    assert.ok(html.indexOf(link) > html.indexOf('./assets/b.css'))
    assert.ok(html.indexOf(link) < html.indexOf('<script'))
    assert.deepEqual(snapshot(dir, true), before)
    assert.equal(readFileSync(join(dir, 'cnstruct-skin.css'), 'utf8'), skinCss)
    assert.equal(readFileSync(join(dir, 'MODIFICATIONS.txt'), 'utf8'), readFileSync(join(SKIN_DIR, 'MODIFICATIONS.txt'), 'utf8'))
  } finally { rmSync(dir, { recursive: true, force: true }) }
})

test('applySkin twice leaves one link', () => {
  const dir = makeBundle()
  try {
    applySkin(dir, SKIN_DIR)
    const once = readFileSync(join(dir, 'index.html'), 'utf8')
    applySkin(dir, SKIN_DIR)
    assert.equal(readFileSync(join(dir, 'index.html'), 'utf8'), once)
  } finally { rmSync(dir, { recursive: true, force: true }) }
})

test('applySkin replaces an existing skin link so the integrity follows the css', () => {
  const dir = makeBundle()
  const skinDir = mkdtempSync(join(tmpdir(), 'skin-src-'))
  try {
    cpSync(SKIN_DIR, skinDir, { recursive: true })
    applySkin(dir, skinDir)
    writeFileSync(join(skinDir, 'cnstruct-skin.css'), skinCss + '\n/* changed */\n')
    applySkin(dir, skinDir)
    const html = readFileSync(join(dir, 'index.html'), 'utf8')
    const hash = createHash('sha384').update(readFileSync(join(dir, 'cnstruct-skin.css'))).digest('base64')
    assert.equal(html.split('cnstruct-skin.css').length - 1, 1)
    assert.ok(html.includes(`integrity="sha384-${hash}"`))
  } finally {
    rmSync(dir, { recursive: true, force: true })
    rmSync(skinDir, { recursive: true, force: true })
  }
})

test('applySkin throws when index.html has no stylesheet link', () => {
  const dir = makeBundle()
  try {
    writeFileSync(join(dir, 'index.html'), '<html><head></head></html>')
    assert.throws(() => applySkin(dir, SKIN_DIR), /stylesheet/)
  } finally { rmSync(dir, { recursive: true, force: true }) }
})

test('the skin sets the ruled accent, active and 3D colours', () => {
  const decl = (name) => new RegExp(`${name}:\\s*([^;]+);`).exec(skinCss)?.[1]
  assert.equal(decl('--theme-accent'), '#5590c8')
  assert.equal(decl('--theme-active'), '#5590c8')
  assert.equal(decl('--theme-accent-hover'), '#4a84bb')
  assert.match(skinCss, /\.threed-activate\s*\{\s*background:\s*#5590c8;\s*border-color:\s*#4a84bb;/)
})

test('uncovered ignores a variable that only appears in a comment or another rule', () => {
  const skin = '/* --theme-hover: #fff; */ [data-theme="default"]{--theme-accent:#5590c8} .x{--theme-b:#000}'
  assert.deepEqual(uncovered(BUNDLE_CSS, skin), ['--theme-hover', '--theme-a', '--theme-b', '--theme-c'])
})

test('orangeVariables unions every rule that has [data-theme=default] as a selector item', () => {
  const css = ':root,[data-theme=default]{--theme-a:#D97706}.x [data-theme=default]{--theme-no:#D97706}[data-theme=default],.y{--theme-b:#EA580C}'
  assert.deepEqual(orangeVariables(css), ['--theme-a', '--theme-b'])
})

function bundleWithCss(files) {
  const dir = mkdtempSync(join(tmpdir(), 'cov-'))
  mkdirSync(join(dir, 'assets'))
  for (const [name, text] of Object.entries(files)) writeFileSync(join(dir, 'assets', name), text)
  return dir
}

test('checkSkinCoverage fails closed when no Default rule is found', () => {
  const dir = bundleWithCss({ 'index-A.css': ':root,[data-theme=charcoal]{--theme-accent:#D97706}' })
  try { assert.throws(() => checkSkinCoverage(dir, skinCss), /no \[data-theme=default\] rule/) }
  finally { rmSync(dir, { recursive: true, force: true }) }
})

test('checkSkinCoverage fails closed when the Default rule has zero orange variables', () => {
  const dir = bundleWithCss({ 'index-A.css': ':root,[data-theme=default]{--theme-accent:#123456}' })
  try { assert.throws(() => checkSkinCoverage(dir, skinCss), /no orange variables/) }
  finally { rmSync(dir, { recursive: true, force: true }) }
})

test('checkSkinCoverage reads every stylesheet, not just the first, and names uncovered variables', () => {
  const dir = bundleWithCss({
    'index-AAAA.css': 'a{color:red}',
    'index-ZZZZ.css': ':root,[data-theme=default]{--theme-accent:#D97706;--theme-new-glow:#F59E0B40}',
  })
  try { assert.throws(() => checkSkinCoverage(dir, skinCss), /--theme-new-glow/) }
  finally { rmSync(dir, { recursive: true, force: true }) }
})

test('checkSkinCoverage passes when the skin covers everything', () => {
  const dir = bundleWithCss({ 'index-A.css': ':root,[data-theme=default]{--theme-accent:#D97706;--theme-border:rgba(217, 119, 6, .25)}' })
  try { checkSkinCoverage(dir, skinCss) } finally { rmSync(dir, { recursive: true, force: true }) }
})
