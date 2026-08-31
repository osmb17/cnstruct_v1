import { describe, it, expect } from 'vitest';
import type { PageScale, ScaleSource } from './scale';
import {
  ARCHITECTURAL_SCALES, ENGINEERING_SCALES,
  canReplace, formatScaleFactor, inchesPerPagePxFromScale, pageScaleFromCalibration,
  pageScaleFromEntry, parseScale, pxPerPaperInch, scaleFactorFromCalibration,
  sourceLabel, statusForSource, toCalibration,
} from './scale';
import { makeCalibration } from './planCoords';
import { takeoffValue } from './takeoff';

// A 34x22 in (2448x1584 pt) sheet rendered at 300 dpi -> 10200 px wide.

describe('scale parsing', () => {
  it.each([
    [`1/8" = 1'-0"`, 96],
    [`1/4" = 1'-0"`, 48],
    [`3/8" = 1'-0"`, 32],
    [`1/2" = 1'-0"`, 24],
    [`3/4" = 1'-0"`, 16],
    [`1" = 1'-0"`, 12],
    [`1 1/2" = 1'-0"`, 8],
    [`1/4"=1'`, 48],                    // terse
    [`1/4 in = 1 ft`, 48],              // words
    [`1/4” = 1’-0”`, 48],               // unicode
    [`1" = 20'`, 240],                  // civil
    [`1" = 100'`, 1200],
    [`1:48`, 48],                       // pure ratio
    [`3" = 1'-0"`, 4],
    [`1/2" = 6"`, 12],                  // inches on both sides
  ])('parses %s -> factor %s', (input, expected) => {
    expect(parseScale(input as string)).toBeCloseTo(expected as number, 9);
  });

  it('rejects invalid scales rather than guessing', () => {
    for (const bad of [
      '', '   ', 'not a scale', 'NTS', 'none', null, undefined,
      `0" = 1'-0"`,        // zero paper
      `1/4" = 0'`,         // zero real
      `1/0" = 1'`,         // zero denominator
      `1/4" = 1' = 2'`,    // two equals
      '1:0', '1:-5',
    ]) {
      expect(parseScale(bad as string)).toBeNull();
    }
  });

  it('every preset round-trips through the parser', () => {
    for (const s of [...ARCHITECTURAL_SCALES, ...ENGINEERING_SCALES]) {
      expect(parseScale(s.label)).toBeCloseTo(s.factor, 9);
      expect(formatScaleFactor(s.factor)).toBe(s.label);
    }
  });

  it('formats an unknown factor as a plain ratio', () => {
    expect(formatScaleFactor(37.5)).toBe('1:37.5');
  });
});

describe('ratio conversion (the unit chain)', () => {
  it('measures px per paper inch instead of assuming a DPI', () => {
    expect(pxPerPaperInch(10200, 2448)).toBeCloseTo(300, 9);
    expect(pxPerPaperInch(1224, 612)).toBeCloseTo(144, 9);   // a page rendered smaller
    expect(pxPerPaperInch(0, 612)).toBeNull();
    expect(pxPerPaperInch(1224, 0)).toBeNull();
  });

  it('converts a stated scale into inches per page pixel', () => {
    // 1/4"=1'-0" at 300 dpi: 1 paper inch = 300 px = 48 real inches
    expect(inchesPerPagePxFromScale(48, 300)).toBeCloseTo(48 / 300, 12);
    // so 300 page px measures 4 ft
    expect(300 * inchesPerPagePxFromScale(48, 300)!).toBeCloseTo(48, 9);
  });

  it('inverts back to the drawing ratio', () => {
    expect(scaleFactorFromCalibration(48 / 300, 300)).toBeCloseTo(48, 9);
  });

  it('withholds a basis when the paper size is unknown', () => {
    expect(inchesPerPagePxFromScale(48, null)).toBeNull();
    expect(scaleFactorFromCalibration(0.16, null)).toBeNull();
  });
});

describe('manual scale entry', () => {
  it('produces a confirmed, labelled page scale', () => {
    const s = pageScaleFromEntry(2, `3/8" = 1'-0"`, 300)!;
    expect(s.page).toBe(2);
    expect(s.scaleFactor).toBe(32);
    expect(s.label).toBe(`3/8" = 1'-0"`);
    expect(s.source).toBe('manual_scale_entry');
    expect(s.status).toBe('confirmed');
    expect(s.inchesPerPagePx).toBeCloseTo(32 / 300, 12);
  });

  it('refuses an invalid entry and an unknown paper size', () => {
    expect(pageScaleFromEntry(1, 'gibberish', 300)).toBeNull();
    expect(pageScaleFromEntry(1, `1/4" = 1'-0"`, null)).toBeNull();
  });
});

describe('manual calibration', () => {
  it('records the implied drawing ratio when paper size is known', () => {
    // 600 px measured as 96 in -> 0.16 in/px -> x300 dpi = 48 => 1/4"=1'-0"
    const cal = makeCalibration(600, 96)!;
    const s = pageScaleFromCalibration(1, cal, 300);
    expect(s.source).toBe('manual_calibration');
    expect(s.status).toBe('confirmed');
    expect(s.scaleFactor).toBeCloseTo(48, 9);
    expect(s.label).toBe(`1/4" = 1'-0"`);
    expect(s.refPagePx).toBe(600);
    expect(s.refInches).toBe(96);
  });

  it('still yields a usable basis when paper size is unknown', () => {
    const s = pageScaleFromCalibration(1, makeCalibration(600, 62)!, null);
    expect(s.scaleFactor).toBeNull();
    expect(s.label).toBe('');
    expect(toCalibration(s)!.inchesPerPagePx).toBeCloseTo(62 / 600, 12);
  });
});

describe('source priority / trust', () => {
  const scaleWith = (source: ScaleSource): PageScale => ({
    page: 1, inchesPerPagePx: 0.16, scaleFactor: 48, label: `1/4" = 1'-0"`,
    source, status: statusForSource(source), confidence: null,
  });

  it('classifies sources', () => {
    expect(statusForSource('manual_calibration')).toBe('confirmed');
    expect(statusForSource('manual_scale_entry')).toBe('confirmed');
    expect(statusForSource('pdf_metadata')).toBe('suggested');
    expect(statusForSource('ai_detected')).toBe('suggested');
  });

  it('never lets a machine silently replace a human-confirmed scale', () => {
    for (const human of ['manual_calibration', 'manual_scale_entry'] as ScaleSource[]) {
      expect(canReplace(scaleWith(human), 'ai_detected')).toBe(false);
      expect(canReplace(scaleWith(human), 'pdf_metadata')).toBe(false);
    }
  });

  it('lets a human override anything, and a machine refine another machine', () => {
    expect(canReplace(scaleWith('ai_detected'), 'manual_scale_entry')).toBe(true);
    expect(canReplace(scaleWith('manual_calibration'), 'manual_scale_entry')).toBe(true);
    expect(canReplace(scaleWith('pdf_metadata'), 'ai_detected')).toBe(true);
    expect(canReplace(null, 'ai_detected')).toBe(true);
  });

  it('surfaces a distinguishable label for every source', () => {
    expect(sourceLabel('manual_calibration')).toMatch(/Manual/);
    expect(sourceLabel('manual_scale_entry')).toMatch(/Manual/);
    expect(sourceLabel('ai_detected')).toBe('AI detected');
    expect(sourceLabel('pdf_metadata')).toBe('PDF metadata');
    // An AI scale must never read as a manual one.
    expect(sourceLabel('ai_detected')).not.toMatch(/Manual/);
  });
});

describe('page isolation', () => {
  it('each page carries its own scale, source and status', () => {
    const byPage: Record<number, PageScale | null> = {
      1: pageScaleFromEntry(1, `1/4" = 1'-0"`, 300),
      2: pageScaleFromEntry(2, `1" = 20'`, 300),
      3: null,
    };
    expect(byPage[1]!.scaleFactor).toBe(48);
    expect(byPage[2]!.scaleFactor).toBe(240);
    expect(byPage[3]).toBeNull();
    // Same page distance reads differently per sheet.
    const geom = { points: [{ x: 0, y: 0 }, { x: 300, y: 0 }] };
    expect(takeoffValue('polyline', geom, toCalibration(byPage[1])).display).toBe(`4'-0"`);
    expect(takeoffValue('polyline', geom, toCalibration(byPage[2])).display).toBe(`20'-0"`);
    expect(takeoffValue('polyline', geom, toCalibration(byPage[3])).display).toBe('—');
  });
});

describe('equivalence: calibration vs stated scale', () => {
  it('a two-point calibration and the equivalent stated scale measure identically', () => {
    // Calibrate 600 px as 8'-0" (96 in) on a 300-dpi page == 1/4"=1'-0".
    const viaCal = pageScaleFromCalibration(1, makeCalibration(600, 96)!, 300);
    const viaEntry = pageScaleFromEntry(1, `1/4" = 1'-0"`, 300)!;
    expect(viaCal.inchesPerPagePx).toBeCloseTo(viaEntry.inchesPerPagePx, 12);

    const geom = { points: [{ x: 0, y: 0 }, { x: 1234.5, y: 678.9 }] };
    const a = takeoffValue('polyline', geom, toCalibration(viaCal));
    const b = takeoffValue('polyline', geom, toCalibration(viaEntry));
    expect(a.value).toBeCloseTo(b.value!, 9);
    expect(a.display).toBe(b.display);

    // And the same holds for area, where the factor is squared.
    const ring = { points: [{ x: 0, y: 0 }, { x: 600, y: 0 }, { x: 600, y: 600 }, { x: 0, y: 600 }] };
    const ea = takeoffValue('area', ring, toCalibration(viaCal));
    const eb = takeoffValue('area', ring, toCalibration(viaEntry));
    expect(ea.value).toBeCloseTo(eb.value!, 9);
    expect(ea.display).toBe('64 sf');       // 8ft x 8ft
  });
});
