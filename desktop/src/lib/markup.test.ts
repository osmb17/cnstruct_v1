import { describe, it, expect } from 'vitest';
import type { Markup } from './markup';
import {
  hitTest, markupBounds, newMarkupId, pickMarkup, rectFromCorners, sanitizeMarkups,
} from './markup';
import { pageToScreen, screenToPage } from './planCoords';
import type { CanvasRect, ViewTransform } from './planCoords';

const mk = (over: Partial<Markup> = {}): Markup => ({
  id: 'm1', page: 1, type: 'rectangle',
  geometry: { x: 100, y: 100, w: 200, h: 100 },
  source: 'user', metadata: {}, ...over,
});

describe('geometry construction', () => {
  it('normalises a rect dragged in any direction', () => {
    const expected = { x: 10, y: 20, w: 90, h: 60 };
    expect(rectFromCorners({ x: 10, y: 20 }, { x: 100, y: 80 })).toEqual(expected);
    expect(rectFromCorners({ x: 100, y: 80 }, { x: 10, y: 20 })).toEqual(expected);
    expect(rectFromCorners({ x: 100, y: 20 }, { x: 10, y: 80 })).toEqual(expected);
  });

  it('ids are unique', () => {
    const ids = new Set(Array.from({ length: 500 }, newMarkupId));
    expect(ids.size).toBe(500);
  });
});

describe('bounds for every markup type', () => {
  it.each([
    ['rectangle', { x: 1, y: 2, w: 3, h: 4 }, { x: 1, y: 2, w: 3, h: 4 }],
    ['point', { x: 7, y: 9 }, { x: 7, y: 9, w: 0, h: 0 }],
    ['measurement', { a: { x: 0, y: 0 }, b: { x: 60, y: 80 } }, { x: 0, y: 0, w: 60, h: 80 }],
    ['freehand', { points: [{ x: 5, y: 5 }, { x: 25, y: 15 }, { x: 15, y: 35 }] },
      { x: 5, y: 5, w: 20, h: 30 }],
  ])('%s', (_t, geometry, expected) => {
    expect(markupBounds(geometry as never)).toEqual(expected);
  });

  it('returns null for geometry it cannot interpret', () => {
    expect(markupBounds({ nonsense: true } as never)).toBeNull();
    expect(markupBounds({ points: [] } as never)).toBeNull();
  });
});

describe('selection', () => {
  it('hit tests inside, on the edge, and misses outside', () => {
    const m = mk();                       // 100,100 200x100
    expect(hitTest(m, { x: 150, y: 150 }, 0)).toBe(true);
    expect(hitTest(m, { x: 100, y: 100 }, 0)).toBe(true);
    expect(hitTest(m, { x: 305, y: 150 }, 0)).toBe(false);
    expect(hitTest(m, { x: 305, y: 150 }, 8)).toBe(true);   // within slop
  });

  it('picks the topmost markup when they overlap', () => {
    const under = mk({ id: 'under' });
    const over = mk({ id: 'over', geometry: { x: 120, y: 120, w: 50, h: 50 } });
    expect(pickMarkup([under, over], { x: 140, y: 140 }, 0)?.id).toBe('over');
    expect(pickMarkup([under, over], { x: 290, y: 190 }, 0)?.id).toBe('under');
    expect(pickMarkup([under, over], { x: 900, y: 900 }, 0)).toBeNull();
  });

  it('slop in page units keeps the target constant on screen at any zoom', () => {
    const m = mk({ geometry: { x: 0, y: 0, w: 10, h: 10 } });
    const SCREEN_SLOP = 6;
    for (const scale of [0.25, 1, 8]) {
      const pageSlop = SCREEN_SLOP / scale;
      // A point 5 screen px outside the shape is a hit at every zoom.
      const justOutside = { x: 10 + (5 / scale), y: 5 };
      expect(hitTest(m, justOutside, pageSlop)).toBe(true);
    }
  });
});

describe('zoom / pan alignment', () => {
  const RECT: CanvasRect = { left: 40, top: 15, width: 800, height: 600 };

  it('page-space geometry survives any view transform unchanged', () => {
    const m = mk();
    const b = markupBounds(m.geometry)!;
    const views: ViewTransform[] = [
      { scale: 1, tx: 0, ty: 0 },
      { scale: 0.2, tx: -300, ty: 90 },
      { scale: 9, tx: 1200, ty: -4000 },
    ];
    for (const tf of views) {
      const corner = screenToPage(pageToScreen({ x: b.x, y: b.y }, RECT, tf), RECT, tf);
      expect(corner.x).toBeCloseTo(b.x, 6);
      expect(corner.y).toBeCloseTo(b.y, 6);
      // The stored record is never rewritten by viewing.
      expect(m.geometry).toEqual({ x: 100, y: 100, w: 200, h: 100 });
    }
  });
});

describe('multi-page isolation', () => {
  it('filtering by page keeps sheets independent', () => {
    const all = [mk({ id: 'a', page: 1 }), mk({ id: 'b', page: 2 }), mk({ id: 'c', page: 1 })];
    expect(all.filter((m) => m.page === 1).map((m) => m.id)).toEqual(['a', 'c']);
    expect(all.filter((m) => m.page === 2).map((m) => m.id)).toEqual(['b']);
    expect(all.filter((m) => m.page === 3)).toEqual([]);
  });
});

describe('sanitize (malformed saved markup)', () => {
  it('drops unusable records and keeps the good ones', () => {
    const good = mk({ id: 'good' });
    const kept = sanitizeMarkups([
      good,
      null,
      { id: 'no-geometry', page: 1 },
      { id: 'bad-geometry', page: 1, geometry: { lol: 1 } },
      { page: 1, geometry: { x: 1, y: 1 } },          // no id
      { id: 'no-page', geometry: { x: 1, y: 1 } },     // no page
    ]);
    expect(kept.map((m) => m.id)).toEqual(['good']);
  });

  it('backfills missing source/metadata rather than dropping the record', () => {
    const [m] = sanitizeMarkups([{ id: 'x', page: 1, type: 'point', geometry: { x: 1, y: 2 } }]);
    expect(m.source).toBe('user');
    expect(m.metadata).toEqual({});
  });

  it('returns [] for a non-array payload', () => {
    expect(sanitizeMarkups(undefined)).toEqual([]);
    expect(sanitizeMarkups({ markups: [] })).toEqual([]);
  });

  it('accepts future AI types without a client change', () => {
    const kept = sanitizeMarkups([
      { id: 'ai1', page: 1, type: 'ai_evidence', source: 'ai',
        geometry: { x: 1, y: 2, w: 3, h: 4 }, metadata: { row_idx: 7 } },
    ]);
    expect(kept).toHaveLength(1);
    expect(kept[0].source).toBe('ai');
  });
});

describe('notes and measurements carry their payload', () => {
  it('note text lives in metadata, position in page space', () => {
    const n = mk({ id: 'n', type: 'note', geometry: { x: 50, y: 60 },
                   metadata: { text: 'check S-3' } });
    expect(markupBounds(n.geometry)).toEqual({ x: 50, y: 60, w: 0, h: 0 });
    expect(n.metadata.text).toBe('check S-3');
  });

  it('a persisted measurement keeps its own length', () => {
    const d = mk({ id: 'd', type: 'measurement',
                   geometry: { a: { x: 0, y: 0 }, b: { x: 600, y: 0 } },
                   metadata: { inches: 62, label: `5'-2"` } });
    // Length is stored, so the label still reads correctly even if the page's
    // calibration is later cleared.
    expect(d.metadata.inches).toBe(62);
    expect(markupBounds(d.geometry)).toEqual({ x: 0, y: 0, w: 600, h: 0 });
  });
});
