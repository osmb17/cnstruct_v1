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

// Declaration text of every rule whose selector list has [data-theme=default] (quoted or not) as an item.
// Returns null when there is no such rule.
function defaultDeclarations(cssText) {
  const css = cssText.replace(/\/\*[\s\S]*?\*\//g, '')
  const bodies = []
  const re = /([^{}]+)\{([^{}]*)\}/g
  for (let m; (m = re.exec(css));) {
    const items = m[1].split(',').map((x) => x.trim())
    if (items.some((x) => /^\[data-theme=(["']?)default\1\]$/.test(x))) bodies.push(m[2])
  }
  return bodies.length ? bodies.join(';') : null
}

function themeVariables(declarations) {
  const out = []
  for (const decl of declarations.split(';')) {
    const i = decl.indexOf(':')
    if (i < 0) continue
    const name = decl.slice(0, i).trim()
    if (name.startsWith('--theme-')) out.push({ name, value: decl.slice(i + 1) })
  }
  return out
}

export function orangeVariables(cssText) {
  const body = defaultDeclarations(cssText)
  if (body === null) return []
  return themeVariables(body).filter((v) => ORANGE.test(v.value)).map((v) => v.name)
}

// Names set inside the skin's Default block only (not in comments or other rules).
export function uncovered(bundleCss, skinCss) {
  const set = new Set(themeVariables(defaultDeclarations(skinCss) ?? '').map((v) => v.name))
  return orangeVariables(bundleCss).filter((name) => !set.has(name))
}

// Fail closed: throw unless the bundle has a Default rule with orange variables, all of which the skin sets.
export function checkSkinCoverage(bundleDir, skinCss) {
  const assets = join(bundleDir, 'assets')
  const files = readdirSync(assets).filter((f) => f.endsWith('.css'))
  const bundleCss = files.map((f) => readFileSync(join(assets, f), 'utf8')).join('\n')
  if (defaultDeclarations(bundleCss) === null) {
    throw new Error('no [data-theme=default] rule found in the bundle CSS: re-check the skin for this release')
  }
  const orange = orangeVariables(bundleCss)
  if (!orange.length) {
    throw new Error('the Default theme rule has no orange variables: re-check the skin for this release')
  }
  const missing = uncovered(bundleCss, skinCss)
  if (missing.length) throw new Error(`the skin does not cover these orange variables: ${missing.join(', ')}`)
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
    checkSkinCoverage(bundleDir, readFileSync(join(SKIN_DIR, 'cnstruct-skin.css'), 'utf8'))
    applySkin(bundleDir, SKIN_DIR)
    console.log(`applied the cnstruct skin to Open PDF Studio ${version}`)
  } catch (err) {
    console.error(String(err.message || err))
    process.exitCode = 1
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) main()
