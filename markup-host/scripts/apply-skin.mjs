// Apply the cnstruct colour skin to the unpacked OPS bundle: copy the skin files in and link the CSS.
// Run:  node scripts/apply-skin.mjs   (from markup-host/, after fetch-bundle.mjs)
import { createHash } from 'node:crypto'
import { copyFileSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { readPin } from './fetch-bundle.mjs'

const HERE = dirname(fileURLToPath(import.meta.url))
const PIN_PATH = join(HERE, '..', 'ops-pin.json')
const SKIN_DIR = join(HERE, '..', 'skin')
const DIST_ROOT = join(HERE, '..', 'dist', 'ops')
const SKIN_FILES = ['cnstruct-skin.css', 'MODIFICATIONS.txt']

const ORANGE = /#(?:D97706|EA580C|B45309|F59E0B)(?:[0-9a-f]{2})?(?![0-9a-f])|rgba\(\s*217\s*,\s*119\s*,\s*6\s*,/i
const SKIN_LINK = /<link\b[^>]*href="\.\/cnstruct-skin\.css"[^>]*>/i
const STYLESHEET_LINK = /<link\b(?=[^>]*\brel="stylesheet")[^>]*>/gi

// Declarations of the rule whose selector list contains [data-theme=default] (quoted or not).
function defaultRuleBody(cssText) {
  const re = /([^{}]+)\{([^{}]*)\}/g
  for (let m; (m = re.exec(cssText));) {
    if (/\[data-theme=(["']?)default\1\]/.test(m[1])) return m[2]
  }
  return null
}

export function orangeVariables(cssText) {
  const body = defaultRuleBody(cssText)
  if (body === null) return []
  const names = []
  for (const decl of body.split(';')) {
    const i = decl.indexOf(':')
    if (i < 0) continue
    const name = decl.slice(0, i).trim()
    if (name.startsWith('--theme-') && ORANGE.test(decl.slice(i + 1))) names.push(name)
  }
  return names
}

export function uncovered(bundleCss, skinCss) {
  const set = new Set([...skinCss.matchAll(/(--theme-[\w-]+)\s*:/g)].map((m) => m[1]))
  return orangeVariables(bundleCss).filter((name) => !set.has(name))
}

export function applySkin(bundleDir, skinDir) {
  const indexPath = join(bundleDir, 'index.html')
  let html = readFileSync(indexPath, 'utf8')
  const withoutSkin = html.replace(SKIN_LINK, '')
  const sheets = [...withoutSkin.matchAll(STYLESHEET_LINK)]
  if (!sheets.length) throw new Error('index.html has no stylesheet link to insert the skin after')

  for (const f of SKIN_FILES) copyFileSync(join(skinDir, f), join(bundleDir, f))
  const hash = createHash('sha384').update(readFileSync(join(bundleDir, 'cnstruct-skin.css'))).digest('base64')
  const link = `<link rel="stylesheet" href="./cnstruct-skin.css" integrity="sha384-${hash}" crossorigin="anonymous">`

  const existing = SKIN_LINK.exec(html)
  if (existing) {
    html = html.replace(SKIN_LINK, link)
  } else {
    const last = sheets[sheets.length - 1]
    const end = last.index + last[0].length
    html = html.slice(0, end) + '\n' + link + html.slice(end)
  }
  writeFileSync(indexPath, html)
}

export function main() {
  try {
    const { version } = readPin(PIN_PATH)
    const bundleDir = join(DIST_ROOT, version)
    const assets = join(bundleDir, 'assets')
    const cssFile = readdirSync(assets).find((f) => /^index-.*\.css$/.test(f))
    if (!cssFile) throw new Error('no assets/index-*.css in the bundle')
    const missing = uncovered(readFileSync(join(assets, cssFile), 'utf8'), readFileSync(join(SKIN_DIR, 'cnstruct-skin.css'), 'utf8'))
    if (missing.length) throw new Error(`the skin does not cover these orange variables: ${missing.join(', ')}`)
    applySkin(bundleDir, SKIN_DIR)
    console.log(`applied the cnstruct skin to Open PDF Studio ${version}`)
  } catch (err) {
    console.error(String(err.message || err))
    process.exitCode = 1
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) main()
