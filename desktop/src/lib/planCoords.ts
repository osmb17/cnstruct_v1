// Coordinate model + scale calibration for the CNSTRUCT plan workspace.
//
// THREE SPACES — keep them straight and every later feature (annotations,
// takeoff objects, AI evidence overlays, bar-mark highlights) lands in the
// right place automatically:
//
//   PAGE SPACE   Canonical. The rendered sheet's own pixel grid, i.e. the
//                page PNG's naturalWidth x naturalHeight, origin top-left.
//                Independent of zoom, pan, viewport size and devicePixelRatio.
//                EVERY engineering object is stored in page space. Never CSS px.
//
//   VIEW SPACE   Page space after zoom + pan, relative to the canvas element's
//                top-left corner:   view = page * scale + t
//
//   SCREEN SPACE Browser pointer coordinates (clientX/clientY), i.e. view
//                space plus the canvas element's position in the viewport.
//
// All conversion lives here so React event handlers never do coordinate math.

export interface PagePoint { x: number; y: number }
export interface ScreenPoint { x: number; y: number }
export interface Size { w: number; h: number }

/** Canvas position/size in screen space (an element's getBoundingClientRect). */
export interface CanvasRect { left: number; top: number; width: number; height: number }

/** view = page * scale + (tx, ty) */
export interface ViewTransform { scale: number; tx: number; ty: number }

export const IDENTITY: ViewTransform = { scale: 1, tx: 0, ty: 0 };

export const MIN_SCALE = 0.05;
export const MAX_SCALE = 40;

export function clampScale(scale: number): number {
  return Math.min(MAX_SCALE, Math.max(MIN_SCALE, scale));
}

// ── conversions ─────────────────────────────────────────────────────────────

export function screenToPage(p: ScreenPoint, rect: CanvasRect, tf: ViewTransform): PagePoint {
  return {
    x: (p.x - rect.left - tf.tx) / tf.scale,
    y: (p.y - rect.top - tf.ty) / tf.scale,
  };
}

export function pageToScreen(p: PagePoint, rect: CanvasRect, tf: ViewTransform): ScreenPoint {
  return {
    x: p.x * tf.scale + tf.tx + rect.left,
    y: p.y * tf.scale + tf.ty + rect.top,
  };
}

/** Page point -> canvas-local view point (what CSS left/top need). */
export function pageToView(p: PagePoint, tf: ViewTransform): ScreenPoint {
  return { x: p.x * tf.scale + tf.tx, y: p.y * tf.scale + tf.ty };
}

// ── view operations ─────────────────────────────────────────────────────────

/**
 * Zoom to `nextScale` keeping the page point currently under `anchor` pinned
 * to that same screen position — the behaviour every professional viewer has
 * for wheel/trackpad zoom.
 */
export function zoomAt(
  tf: ViewTransform, anchor: ScreenPoint, nextScale: number, rect: CanvasRect,
): ViewTransform {
  const scale = clampScale(nextScale);
  const page = screenToPage(anchor, rect, tf);
  return {
    scale,
    tx: anchor.x - rect.left - page.x * scale,
    ty: anchor.y - rect.top - page.y * scale,
  };
}

/** Zoom by a multiplicative step around the viewport centre. */
export function zoomByAtCenter(tf: ViewTransform, factor: number, rect: CanvasRect): ViewTransform {
  const centre: ScreenPoint = {
    x: rect.left + rect.width / 2,
    y: rect.top + rect.height / 2,
  };
  return zoomAt(tf, centre, tf.scale * factor, rect);
}

export function panBy(tf: ViewTransform, dx: number, dy: number): ViewTransform {
  return { scale: tf.scale, tx: tf.tx + dx, ty: tf.ty + dy };
}

/** Whole sheet visible and centred. */
export function fitPage(page: Size, rect: CanvasRect, padding = 16): ViewTransform {
  const availW = Math.max(1, rect.width - padding * 2);
  const availH = Math.max(1, rect.height - padding * 2);
  const scale = clampScale(Math.min(availW / page.w, availH / page.h));
  return {
    scale,
    tx: (rect.width - page.w * scale) / 2,
    ty: (rect.height - page.h * scale) / 2,
  };
}

/** Sheet width fills the viewport; top-aligned so you read from the top down. */
export function fitWidth(page: Size, rect: CanvasRect, padding = 16): ViewTransform {
  const availW = Math.max(1, rect.width - padding * 2);
  const scale = clampScale(availW / page.w);
  return {
    scale,
    tx: (rect.width - page.w * scale) / 2,
    ty: padding,
  };
}

/** True when the point lies inside the sheet. */
export function isInsidePage(p: PagePoint, page: Size): boolean {
  return p.x >= 0 && p.y >= 0 && p.x <= page.w && p.y <= page.h;
}

/** Clamp a page point to the sheet's bounds. */
export function clampToPage(p: PagePoint, page: Size): PagePoint {
  return {
    x: Math.min(page.w, Math.max(0, p.x)),
    y: Math.min(page.h, Math.max(0, p.y)),
  };
}

export function pageDistance(a: PagePoint, b: PagePoint): number {
  return Math.hypot(b.x - a.x, b.y - a.y);
}

// ── feet-inches ─────────────────────────────────────────────────────────────

const FRACTION = '(?:\\s+(\\d+)\\/(\\d+))?';

/**
 * Parse a construction dimension to INCHES. Returns null when unparseable —
 * never guesses, so a bad calibration entry is rejected rather than silently
 * scaling the whole sheet wrong.
 *
 * Accepts:  5'-2"   5' 2"   5'2   5-2   62"   62   5'   5'-11 3/8"   4.5
 */
export function parseFeetInches(raw: string | number | null | undefined): number | null {
  if (raw == null) return null;
  if (typeof raw === 'number') return Number.isFinite(raw) ? raw : null;

  // Normalise unicode primes/quotes, collapse whitespace.
  const s = String(raw)
    .replace(/[′’ʹ]/g, "'")
    .replace(/[″”ʺ]/g, '"')
    .trim()
    .replace(/\s+/g, ' ');
  if (!s) return null;

  // feet + inches:  5'-2"  |  5' 2"  |  5'2  |  5'-11 3/8"
  let m = s.match(new RegExp(`^(\\d+(?:\\.\\d+)?)\\s*'\\s*-?\\s*(\\d+(?:\\.\\d+)?)?${FRACTION}\\s*"?$`));
  if (m) {
    const ft = parseFloat(m[1]);
    const inch = m[2] ? parseFloat(m[2]) : 0;
    const frac = m[3] && m[4] ? Number(m[3]) / Number(m[4]) : 0;
    return ft * 12 + inch + frac;
  }

  // feet only:  5'
  m = s.match(/^(\d+(?:\.\d+)?)\s*'$/);
  if (m) return parseFloat(m[1]) * 12;

  // bare dash form: 5-2  (feet-inches, matching the engine's convention)
  m = s.match(new RegExp(`^(\\d+)\\s*-\\s*(\\d+(?:\\.\\d+)?)${FRACTION}$`));
  if (m) {
    const frac = m[3] && m[4] ? Number(m[3]) / Number(m[4]) : 0;
    return parseFloat(m[1]) * 12 + parseFloat(m[2]) + frac;
  }

  // inches:  62"  |  62  |  4.5  |  11 3/8"
  m = s.match(new RegExp(`^(\\d+(?:\\.\\d+)?)${FRACTION}\\s*"?$`));
  if (m) {
    const frac = m[2] && m[3] ? Number(m[2]) / Number(m[3]) : 0;
    return parseFloat(m[1]) + frac;
  }

  return null;
}

/** Inches -> construction format, e.g. 62 -> `5'-2"`. Rounds to 1/16". */
export function formatFeetInches(inches: number): string {
  if (!Number.isFinite(inches)) return '—';
  const neg = inches < 0;
  const total = Math.abs(inches);

  const sixteenths = Math.round(total * 16);
  let ft = Math.floor(sixteenths / (12 * 16));
  const rem = sixteenths - ft * 12 * 16;
  let inch = Math.floor(rem / 16);
  const frac = rem - inch * 16;

  // Carry when rounding pushes inches to 12.
  if (inch === 12) { ft += 1; inch = 0; }

  let fracStr = '';
  if (frac > 0) {
    let num = frac, den = 16;
    while (num % 2 === 0 && den > 1) { num /= 2; den /= 2; }
    fracStr = ` ${num}/${den}`;
  }
  return `${neg ? '-' : ''}${ft}'-${inch}${fracStr}"`;
}

// ── calibration ─────────────────────────────────────────────────────────────

/**
 * Page scale for ONE sheet. Stored against canonical page-space distance, so
 * zoom, pan, viewport resize and devicePixelRatio cannot affect it.
 */
export interface Calibration {
  /** real-world inches per unit of page-space distance */
  inchesPerPagePx: number;
  /** the calibration segment, kept for display / recalibration context */
  refPagePx: number;
  refInches: number;
}

export function makeCalibration(refPagePx: number, refInches: number): Calibration | null {
  if (!(refPagePx > 0) || !(refInches > 0)) return null;
  return { inchesPerPagePx: refInches / refPagePx, refPagePx, refInches };
}

/** Real-world inches between two page points, or null when uncalibrated. */
export function measureInches(
  a: PagePoint, b: PagePoint, cal: Calibration | null | undefined,
): number | null {
  if (!cal) return null;
  return pageDistance(a, b) * cal.inchesPerPagePx;
}
