import { describe, it, expect } from 'vitest';
import type { Calibration, PagePoint } from './planCoords';
import { makeCalibration, pageToScreen, screenToPage } from './planCoords';
import type { CanvasRect, ViewTransform } from './planCoords';
import {
  areaSquareFeet, areaSquareInches, formatArea, formatLength,
  polygonAreaPagePx, polygonPerimeterPagePx, polylineLengthPagePx,
  rectSides, squareInchesToSquareFeet, takeoffValue,
} from './takeoff';

// 600 page px == 5'-2" (62 in)  ->  0.10333.. in per page px
const CAL: Calibration = makeCalibration(600, 62)!;
// A cleaner scale for area maths: 12 page px == 12 in  ->  1 in per page px
const UNIT: Calibration = makeCalibration(12, 12)!;

describe('polyline length', () => {
  it('sums connected segments in page space', () => {
    const pts: PagePoint[] = [{ x: 0, y: 0 }, { x: 300, y: 0 }, { x: 300, y: 400 }];
    expect(polylineLengthPagePx(pts)).toBe(700);           // 300 + 400
  });

  it('handles diagonals', () => {
    expect(polylineLengthPagePx([{ x: 0, y: 0 }, { x: 300, y: 400 }])).toBe(500);
  });

  it('is 0 for degenerate input', () => {
    expect(polylineLengthPagePx([])).toBe(0);
    expect(polylineLengthPagePx([{ x: 5, y: 5 }])).toBe(0);
  });

  it('converts to real-world length', () => {
    // 600 page px == 62 in, so 1200 page px == 124 in == 10'-4"
    const v = takeoffValue('polyline', { points: [{ x: 0, y: 0 }, { x: 600, y: 0 }, { x: 1200, y: 0 }] }, CAL);
    expect(v.value).toBeCloseTo(124, 9);
    expect(v.display).toBe(`10'-4"`);
  });
});

describe('area', () => {
  it('shoelace area of a square', () => {
    const sq: PagePoint[] = [{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 10, y: 10 }, { x: 0, y: 10 }];
    expect(polygonAreaPagePx(sq)).toBe(100);
  });

  it('is winding-independent', () => {
    const cw: PagePoint[] = [{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 10, y: 10 }, { x: 0, y: 10 }];
    const ccw = [...cw].reverse();
    expect(polygonAreaPagePx(ccw)).toBe(polygonAreaPagePx(cw));
  });

  it('handles a non-rectangular polygon (L shape)', () => {
    // 20x20 square with a 10x10 bite removed -> 300
    const l: PagePoint[] = [
      { x: 0, y: 0 }, { x: 20, y: 0 }, { x: 20, y: 10 },
      { x: 10, y: 10 }, { x: 10, y: 20 }, { x: 0, y: 20 },
    ];
    expect(polygonAreaPagePx(l)).toBe(300);
  });

  it('is 0 for fewer than three points', () => {
    expect(polygonAreaPagePx([{ x: 0, y: 0 }, { x: 5, y: 5 }])).toBe(0);
  });

  it('computes ring perimeter including the closing leg', () => {
    const sq: PagePoint[] = [{ x: 0, y: 0 }, { x: 10, y: 0 }, { x: 10, y: 10 }, { x: 0, y: 10 }];
    expect(polygonPerimeterPagePx(sq)).toBe(40);
  });
});

describe('square-unit conversion', () => {
  it('squares the calibration factor, not applies it once', () => {
    // 1 in per page px: a 144 page-px² area is 144 in² == 1 sf
    expect(areaSquareInches(144, UNIT)).toBeCloseTo(144, 9);
    expect(areaSquareFeet(144, UNIT)).toBeCloseTo(1, 9);
  });

  it('a half-scale calibration quarters the area', () => {
    const half = makeCalibration(24, 12)!;      // 0.5 in per page px
    expect(areaSquareInches(144, half)).toBeCloseTo(36, 9);   // 144 * 0.25
    expect(areaSquareFeet(144, half)).toBeCloseTo(0.25, 9);
  });

  it('a 10ft x 10ft square reads 100 sf', () => {
    // UNIT: 1 in per page px, so 120 page px == 10 ft
    const sq: PagePoint[] = [{ x: 0, y: 0 }, { x: 120, y: 0 }, { x: 120, y: 120 }, { x: 0, y: 120 }];
    const v = takeoffValue('area', { points: sq }, UNIT);
    expect(v.value).toBeCloseTo(100, 9);
    expect(v.display).toBe('100 sf');
  });

  it('sq in -> sq ft', () => {
    expect(squareInchesToSquareFeet(288)).toBe(2);
  });
});

describe('rectangle area', () => {
  it('uses w x h and reports both sides', () => {
    const geom = { x: 0, y: 0, w: 120, h: 60 };     // 10ft x 5ft at UNIT
    const v = takeoffValue('rect_area', geom, UNIT);
    expect(v.value).toBeCloseTo(50, 9);
    expect(v.display).toBe('50 sf');
    expect(rectSides(geom, UNIT)).toEqual({ w: `10'-0"`, h: `5'-0"` });
  });

  it('negative extents are treated as magnitudes', () => {
    expect(takeoffValue('rect_area', { w: -120, h: 60 }, UNIT).value).toBeCloseTo(50, 9);
  });
});

describe('count', () => {
  it('counts placed markers and needs no calibration', () => {
    const pts = Array.from({ length: 14 }, (_, i) => ({ x: i * 10, y: 5 }));
    const v = takeoffValue('count_group', { points: pts }, null);
    expect(v.value).toBe(14);
    expect(v.unit).toBe('count');
    expect(v.display).toBe('14');
    expect(v.needsCalibration).toBe(false);
  });

  it('deleting a marker lowers the count', () => {
    const pts = [{ x: 1, y: 1 }, { x: 2, y: 2 }, { x: 3, y: 3 }];
    expect(takeoffValue('count_group', { points: pts }, null).value).toBe(3);
    const afterDelete = pts.filter((_, i) => i !== 1);
    expect(takeoffValue('count_group', { points: afterDelete }, null).value).toBe(2);
  });

  it('an empty group is 0, not null', () => {
    expect(takeoffValue('count_group', { points: [] }, null).value).toBe(0);
  });
});

describe('uncalibrated safety', () => {
  it.each(['measurement', 'polyline', 'area', 'rect_area'] as const)(
    '%s never fabricates a value without scale', (kind) => {
      const v = takeoffValue(kind, {
        a: { x: 0, y: 0 }, b: { x: 600, y: 0 },
        points: [{ x: 0, y: 0 }, { x: 120, y: 0 }, { x: 120, y: 120 }],
        x: 0, y: 0, w: 120, h: 60,
      }, null);
      expect(v.value).toBeNull();
      expect(v.display).toBe('—');
      expect(v.needsCalibration).toBe(true);
    });

  it('rectangle side readout is withheld too', () => {
    expect(rectSides({ w: 120, h: 60 }, null)).toBeNull();
  });

  it('values come from CURRENT calibration, so clearing scale withdraws them', () => {
    const geom = { points: [{ x: 0, y: 0 }, { x: 600, y: 0 }] };
    expect(takeoffValue('polyline', geom, CAL).display).toBe(`5'-2"`);
    // Same object, page later un-calibrated: no stale real-world number.
    expect(takeoffValue('polyline', geom, null).display).toBe('—');
  });
});

describe('display formatting and precision', () => {
  it('formats lengths in construction units', () => {
    expect(formatLength(62)).toBe(`5'-2"`);
    expect(formatLength(223.5)).toBe(`18'-7 1/2"`);
    expect(formatLength(null)).toBe('—');
  });

  it('formats areas with thousands separators', () => {
    expect(formatArea(1)).toBe('1 sf');
    expect(formatArea(12.345)).toBe('12.35 sf');
    expect(formatArea(2500)).toBe('2,500 sf');
    expect(formatArea(null)).toBe('—');
  });

  it('keeps full precision internally so repeats do not drift', () => {
    // A length that does not land on a 1/16": display rounds, value does not.
    const geom = { points: [{ x: 0, y: 0 }, { x: 1, y: 0 }] };
    const v = takeoffValue('polyline', geom, CAL);
    expect(v.value).toBeCloseTo(62 / 600, 12);       // exact, unrounded
    // Recomputing from the same geometry gives the identical number every time.
    for (let i = 0; i < 5; i++) {
      expect(takeoffValue('polyline', geom, CAL).value).toBe(v.value);
    }
  });

  it('area precision survives repeated recomputation', () => {
    const sq = [{ x: 0, y: 0 }, { x: 37, y: 0 }, { x: 37, y: 37 }, { x: 0, y: 37 }];
    const first = takeoffValue('area', { points: sq }, CAL).value!;
    for (let i = 0; i < 5; i++) {
      expect(takeoffValue('area', { points: sq }, CAL).value).toBe(first);
    }
  });
});

describe('zoom / pan invariance', () => {
  const RECT: CanvasRect = { left: 33, top: 77, width: 900, height: 600 };
  const ring: PagePoint[] = [{ x: 100, y: 100 }, { x: 340, y: 100 }, { x: 340, y: 280 }, { x: 100, y: 280 }];

  it('area and length are identical at any zoom or pan', () => {
    const truthArea = takeoffValue('area', { points: ring }, CAL).value!;
    const truthLen = takeoffValue('polyline', { points: ring }, CAL).value!;
    const views: ViewTransform[] = [
      { scale: 1, tx: 0, ty: 0 },
      { scale: 0.11, tx: -800, ty: 240 },
      { scale: 14, tx: 5000, ty: -9000 },
    ];
    for (const tf of views) {
      // Round-trip every vertex through screen space at this view.
      const moved = ring.map((p) => screenToPage(pageToScreen(p, RECT, tf), RECT, tf));
      expect(takeoffValue('area', { points: moved }, CAL).value!).toBeCloseTo(truthArea, 6);
      expect(takeoffValue('polyline', { points: moved }, CAL).value!).toBeCloseTo(truthLen, 6);
    }
  });
});

describe('page isolation', () => {
  it('each page uses its own scale for the same geometry', () => {
    const geom = { points: [{ x: 0, y: 0 }, { x: 600, y: 0 }] };
    const byPage: Record<number, Calibration | null> = {
      1: makeCalibration(600, 62),      // 5'-2" across
      2: makeCalibration(300, 62),      // detail sheet: twice the scale
      3: null,                          // never calibrated
    };
    expect(takeoffValue('polyline', geom, byPage[1]).display).toBe(`5'-2"`);
    expect(takeoffValue('polyline', geom, byPage[2]).display).toBe(`10'-4"`);
    expect(takeoffValue('polyline', geom, byPage[3]).display).toBe('—');
  });
});
