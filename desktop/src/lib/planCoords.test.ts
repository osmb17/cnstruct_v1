import { describe, it, expect } from 'vitest';
import type { CanvasRect, ViewTransform } from './planCoords';
import {
  IDENTITY, MAX_SCALE, MIN_SCALE,
  clampToPage, fitPage, fitWidth, formatFeetInches, isInsidePage,
  makeCalibration, measureInches, pageDistance, pageToScreen, panBy,
  parseFeetInches, screenToPage, zoomAt, zoomByAtCenter,
} from './planCoords';

// A canvas that is NOT at the viewport origin — catches conversions that
// forget the element offset.
const RECT: CanvasRect = { left: 120, top: 60, width: 900, height: 600 };
const PAGE = { w: 2400, h: 1600 };

describe('coordinate conversions', () => {
  it('screen -> page accounts for canvas offset, pan and zoom', () => {
    const tf: ViewTransform = { scale: 2, tx: 50, ty: -30 };
    // screen 120+50 = 170 is page x 0
    expect(screenToPage({ x: 170, y: 30 }, RECT, tf)).toEqual({ x: 0, y: 0 });
    expect(screenToPage({ x: 370, y: 230 }, RECT, tf)).toEqual({ x: 100, y: 100 });
  });

  it('page -> screen is the inverse', () => {
    const tf: ViewTransform = { scale: 1.75, tx: -240, ty: 88 };
    const p = { x: 613, y: 951 };
    const s = pageToScreen(p, RECT, tf);
    const back = screenToPage(s, RECT, tf);
    expect(back.x).toBeCloseTo(p.x, 9);
    expect(back.y).toBeCloseTo(p.y, 9);
  });

  it('round-trips across many transforms and points', () => {
    const transforms: ViewTransform[] = [
      IDENTITY,
      { scale: 0.13, tx: 5, ty: -400 },
      { scale: 7.5, tx: -3000, ty: 220 },
    ];
    const points = [{ x: 0, y: 0 }, { x: 2400, y: 1600 }, { x: 37.5, y: 1289.25 }];
    for (const tf of transforms) {
      for (const p of points) {
        const back = screenToPage(pageToScreen(p, RECT, tf), RECT, tf);
        expect(back.x).toBeCloseTo(p.x, 6);
        expect(back.y).toBeCloseTo(p.y, 6);
      }
    }
  });
});

describe('zoom', () => {
  it('keeps the page point under the pointer pinned (zoom around pointer)', () => {
    const tf: ViewTransform = { scale: 1, tx: 0, ty: 0 };
    const anchor = { x: 500, y: 300 };
    const before = screenToPage(anchor, RECT, tf);
    const zoomed = zoomAt(tf, anchor, 3.7, RECT);
    const after = screenToPage(anchor, RECT, zoomed);
    expect(after.x).toBeCloseTo(before.x, 9);
    expect(after.y).toBeCloseTo(before.y, 9);
    expect(zoomed.scale).toBeCloseTo(3.7, 9);
  });

  it('clamps scale to the allowed range', () => {
    const tf = { scale: 1, tx: 0, ty: 0 };
    expect(zoomAt(tf, { x: 300, y: 300 }, 1e6, RECT).scale).toBe(MAX_SCALE);
    expect(zoomAt(tf, { x: 300, y: 300 }, 1e-9, RECT).scale).toBe(MIN_SCALE);
  });

  it('zoomByAtCenter pins the viewport centre', () => {
    const tf: ViewTransform = { scale: 0.5, tx: 30, ty: 12 };
    const centre = { x: RECT.left + RECT.width / 2, y: RECT.top + RECT.height / 2 };
    const before = screenToPage(centre, RECT, tf);
    const after = screenToPage(centre, RECT, zoomByAtCenter(tf, 1.25, RECT));
    expect(after.x).toBeCloseTo(before.x, 9);
    expect(after.y).toBeCloseTo(before.y, 9);
  });
});

describe('pan', () => {
  it('translates without changing scale', () => {
    const tf: ViewTransform = { scale: 2.25, tx: 10, ty: 10 };
    const panned = panBy(tf, -80, 45);
    expect(panned.scale).toBe(tf.scale);
    expect(panned.tx).toBe(-70);
    expect(panned.ty).toBe(55);
  });

  it('moves the sheet by exactly the drag delta in screen space', () => {
    const tf: ViewTransform = { scale: 1.5, tx: 0, ty: 0 };
    const p = { x: 400, y: 400 };
    const before = pageToScreen(p, RECT, tf);
    const after = pageToScreen(p, RECT, panBy(tf, 33, -17));
    expect(after.x - before.x).toBeCloseTo(33, 9);
    expect(after.y - before.y).toBeCloseTo(-17, 9);
  });
});

describe('fit', () => {
  it('fit page shows the whole sheet, centred', () => {
    const tf = fitPage(PAGE, RECT);
    expect(PAGE.w * tf.scale).toBeLessThanOrEqual(RECT.width);
    expect(PAGE.h * tf.scale).toBeLessThanOrEqual(RECT.height);
    const left = tf.tx;
    const right = RECT.width - (PAGE.w * tf.scale + tf.tx);
    expect(left).toBeCloseTo(right, 6);
  });

  it('fit width fills the viewport width', () => {
    const tf = fitWidth(PAGE, RECT, 16);
    expect(PAGE.w * tf.scale).toBeCloseTo(RECT.width - 32, 6);
  });

  it('viewport resize refits without touching page coordinates', () => {
    const small = fitPage(PAGE, RECT);
    const large = fitPage(PAGE, { ...RECT, width: 1800, height: 1200 });
    expect(large.scale).toBeGreaterThan(small.scale);
    // The page point at the sheet centre is still the sheet centre.
    const centre = { x: PAGE.w / 2, y: PAGE.h / 2 };
    for (const [tf, r] of [[small, RECT], [large, { ...RECT, width: 1800, height: 1200 }]] as const) {
      const s = pageToScreen(centre, r, tf);
      expect(screenToPage(s, r, tf).x).toBeCloseTo(centre.x, 6);
    }
  });
});

describe('page bounds', () => {
  it('detects inside/outside', () => {
    expect(isInsidePage({ x: 10, y: 10 }, PAGE)).toBe(true);
    expect(isInsidePage({ x: -1, y: 10 }, PAGE)).toBe(false);
    expect(isInsidePage({ x: 10, y: 1601 }, PAGE)).toBe(false);
  });

  it('clamps to the sheet', () => {
    expect(clampToPage({ x: -50, y: 5000 }, PAGE)).toEqual({ x: 0, y: 1600 });
    expect(clampToPage({ x: 123, y: 456 }, PAGE)).toEqual({ x: 123, y: 456 });
  });
});

describe('feet-inches parsing', () => {
  it.each([
    ["5'-2\"", 62],
    ["5' 2\"", 62],
    ["5'2", 62],
    ['5-2', 62],
    ['62"', 62],
    ['62', 62],
    ["5'", 60],
    ["5'-11 3/8\"", 71.375],
    ['11 3/8"', 11.375],
    ['4.5', 4.5],
    ["5’-2”", 62],          // unicode primes
  ])('parses %s -> %s in', (input, expected) => {
    expect(parseFeetInches(input as string)).toBeCloseTo(expected as number, 6);
  });

  it('returns null rather than guessing', () => {
    for (const bad of ['', '   ', 'about five feet', 'abc', null, undefined]) {
      expect(parseFeetInches(bad as string)).toBeNull();
    }
  });
});

describe('feet-inches formatting', () => {
  it.each([
    [62, `5'-2"`],
    [60, `0'-0"`.replace('0\'-0"', `5'-0"`)],
    [0, `0'-0"`],
    [71.375, `5'-11 3/8"`],
    [11.5, `0'-11 1/2"`],
    [143.99, `12'-0"`],     // rounds up and carries into feet
  ])('formats %s in -> %s', (inches, expected) => {
    expect(formatFeetInches(inches as number)).toBe(expected);
  });

  it('round-trips 5\'-2"', () => {
    expect(formatFeetInches(parseFeetInches("5'-2\"")!)).toBe(`5'-2"`);
  });
});

describe('calibration + measurement', () => {
  const A = { x: 100, y: 100 };
  const B = { x: 400, y: 100 };   // 300 page px

  it('rejects degenerate calibration', () => {
    expect(makeCalibration(0, 62)).toBeNull();
    expect(makeCalibration(300, 0)).toBeNull();
  });

  it('measures a calibrated distance', () => {
    const cal = makeCalibration(pageDistance(A, B), parseFeetInches("5'-2\"")!)!;
    expect(measureInches(A, B, cal)).toBeCloseTo(62, 9);
    // Half the page distance is half the real distance.
    expect(measureInches(A, { x: 250, y: 100 }, cal)).toBeCloseTo(31, 9);
  });

  it('returns null when the page is uncalibrated', () => {
    expect(measureInches(A, B, null)).toBeNull();
  });

  it('is unaffected by zoom', () => {
    const cal = makeCalibration(300, 62)!;
    const truth = measureInches(A, B, cal)!;
    for (const scale of [0.1, 1, 3, 17.5]) {
      const tf: ViewTransform = { scale, tx: 0, ty: 0 };
      // Round-trip both endpoints through screen space at this zoom.
      const a2 = screenToPage(pageToScreen(A, RECT, tf), RECT, tf);
      const b2 = screenToPage(pageToScreen(B, RECT, tf), RECT, tf);
      expect(measureInches(a2, b2, cal)!).toBeCloseTo(truth, 6);
    }
  });

  it('is unaffected by pan', () => {
    const cal = makeCalibration(300, 62)!;
    const truth = measureInches(A, B, cal)!;
    for (const [dx, dy] of [[0, 0], [-500, 300], [1200, -75]]) {
      const tf = panBy({ scale: 2, tx: 0, ty: 0 }, dx, dy);
      const a2 = screenToPage(pageToScreen(A, RECT, tf), RECT, tf);
      const b2 = screenToPage(pageToScreen(B, RECT, tf), RECT, tf);
      expect(measureInches(a2, b2, cal)!).toBeCloseTo(truth, 6);
    }
  });

  it('is unaffected by devicePixelRatio / viewport resize', () => {
    const cal = makeCalibration(300, 62)!;
    const truth = measureInches(A, B, cal)!;
    const wide: CanvasRect = { left: 0, top: 0, width: 3000, height: 2000 };
    const tf = fitPage(PAGE, wide);
    const a2 = screenToPage(pageToScreen(A, wide, tf), wide, tf);
    const b2 = screenToPage(pageToScreen(B, wide, tf), wide, tf);
    expect(measureInches(a2, b2, cal)!).toBeCloseTo(truth, 6);
  });
});

describe('page-specific calibration', () => {
  it('each page keeps its own scale; switching pages loads that page', () => {
    const byPage = new Map<number, ReturnType<typeof makeCalibration>>();
    byPage.set(1, makeCalibration(300, 62));        // 1/4" scale-ish sheet
    byPage.set(3, makeCalibration(150, 62));        // detail sheet, 2x
    const A = { x: 0, y: 0 }, B = { x: 300, y: 0 };

    expect(measureInches(A, B, byPage.get(1)!)).toBeCloseTo(62, 6);
    expect(measureInches(A, B, byPage.get(3)!)).toBeCloseTo(124, 6);
    // page 2 was never calibrated
    expect(byPage.get(2) ?? null).toBeNull();
    expect(measureInches(A, B, byPage.get(2) ?? null)).toBeNull();
  });
});
