import { describe, it, expect } from 'vitest';
import type { RowLike } from './evidence';
import {
  DEFAULT_LAYERS, denormalizeBBox, drawableLinks, evidenceCenter, evidenceCoverage,
  evidenceLinksFromRows, isLayerVisible, layerForMarkupType, linkForEntity,
  linksForPage, normalizeBBox, parseRowBBox,
} from './evidence';
import type { CanvasRect, ViewTransform } from './planCoords';
import { pageToScreen, screenToPage } from './planCoords';

const PAGE = { w: 2400, h: 3300 };

// Shapes taken from real cached output: a row WITH coordinates (March jobs)
// and rows WITHOUT (recent jobs, where the merge drops BBox).
const ROW_WITH_BOX: RowLike = {
  _row_idx: 0, PageNumber: 1, BarMark: '500',
  BBox: '310,580,280,120', EvidenceText: '2 #6 pipe hoops',
  GoverningDetailRef: 'Detail 1/S3',
};
const ROW_NO_BOX: RowLike = {
  _row_idx: 1, PageNumber: 1, BarMark: '400',
  BBox: 'nan', EvidenceText: '@12oc mk 400 and/or mk 401 (plan)',
};
const ROW_PAGE_2: RowLike = {
  _row_idx: 2, PageNumber: 2, BarMark: '601',
  BBox: '100,200,300,50', EvidenceText: '33 #6 horizontals',
};

describe('parsing existing provenance', () => {
  it('parses the barlist BBox column', () => {
    expect(parseRowBBox('310,580,280,120')).toEqual({ x: 310, y: 580, w: 280, h: 120 });
    expect(parseRowBBox('[310, 580, 280, 120]')).toEqual({ x: 310, y: 580, w: 280, h: 120 });
  });

  it('returns null instead of guessing when there are no coordinates', () => {
    for (const bad of [null, undefined, '', '   ', 'nan', 'NaN', 'see plan',
                       '310,580', '310,580,0,120', '310,580,280,-4']) {
      expect(parseRowBBox(bad)).toBeNull();
    }
  });
});

describe('normalisation', () => {
  it('normalises against page size and back', () => {
    const box = { x: 600, y: 330, w: 240, h: 165 };
    const n = normalizeBBox(box, PAGE)!;
    expect(n).toEqual([0.25, 0.1, 0.1, 0.05]);
    expect(denormalizeBBox(n, PAGE)).toEqual(box);
  });

  it('survives a re-render at a different DPI — the reason we normalise', () => {
    const box = { x: 600, y: 330, w: 240, h: 165 };
    const n = normalizeBBox(box, PAGE)!;
    // Same page rendered at half the resolution: the box still covers the
    // same part of the drawing.
    const half = denormalizeBBox(n, { w: 1200, h: 1650 })!;
    expect(half).toEqual({ x: 300, y: 165, w: 120, h: 82.5 });
  });

  it('withholds a box when the page size is unknown', () => {
    expect(normalizeBBox({ x: 1, y: 2, w: 3, h: 4 }, null)).toBeNull();
    expect(denormalizeBBox([0.1, 0.1, 0.1, 0.1], null)).toBeNull();
    expect(denormalizeBBox(null, PAGE)).toBeNull();
  });
});

describe('barlist -> drawing', () => {
  const links = evidenceLinksFromRows([ROW_WITH_BOX, ROW_NO_BOX, ROW_PAGE_2],
    { 1: PAGE, 2: PAGE });

  it('every row with a page gets a link, so navigation always works', () => {
    expect(links).toHaveLength(3);
    expect(links.map((l) => l.page)).toEqual([1, 1, 2]);
    expect(links.every((l) => l.entity_type === 'bar_record')).toBe(true);
    expect(links.every((l) => l.source === 'ai')).toBe(true);
  });

  it('carries real coordinates through to a highlight', () => {
    const l = linkForEntity(links, '0')!;
    expect(l.bbox_normalized).toEqual([310 / 2400, 580 / 3300, 280 / 2400, 120 / 3300]);
    // Round-tripping through normalisation is float maths, so compare
    // approximately rather than pretending it is exact.
    const back = denormalizeBBox(l.bbox_normalized, PAGE)!;
    expect(back.x).toBeCloseTo(310, 9);
    expect(back.y).toBeCloseTo(580, 9);
    expect(back.w).toBeCloseTo(280, 9);
    expect(back.h).toBeCloseTo(120, 9);
    const c = evidenceCenter(l, PAGE)!;
    expect(c.x).toBeCloseTo(450, 9);
    expect(c.y).toBeCloseTo(640, 9);
  });

  it('a row without coordinates keeps its evidence text but gets NO box', () => {
    const l = linkForEntity(links, '1')!;
    expect(l.bbox_normalized).toBeNull();
    expect(l.evidence_text).toContain('@12oc mk 400');
    expect(l.metadata!.has_coordinates).toBe(false);
    // It must not appear in the drawable set — nothing is fabricated.
    expect(drawableLinks(links).map((l2) => l2.entity_id)).toEqual(['0', '2']);
  });

  it('skips rows with no page rather than defaulting to page 1', () => {
    expect(evidenceLinksFromRows([{ _row_idx: 9, BBox: '1,2,3,4' }])).toEqual([]);
    expect(evidenceLinksFromRows([{ PageNumber: 1, BBox: '1,2,3,4' }])).toEqual([]);
  });

  it('yields no box when that page has not been measured yet', () => {
    const [l] = evidenceLinksFromRows([ROW_WITH_BOX], {});   // no page size
    expect(l.bbox_normalized).toBeNull();
    expect(l.evidence_text).toBe('2 #6 pipe hoops');
  });
});

describe('drawing -> barlist', () => {
  it('an evidence overlay resolves back to exactly one row', () => {
    const links = evidenceLinksFromRows([ROW_WITH_BOX, ROW_PAGE_2], { 1: PAGE, 2: PAGE });
    const clicked = links[0];
    expect(clicked.entity_type).toBe('bar_record');
    expect(clicked.entity_id).toBe('0');
    expect(linkForEntity(links, clicked.entity_id)).toBe(clicked);
  });

  it('ids are stable and unique per row', () => {
    const links = evidenceLinksFromRows([ROW_WITH_BOX, ROW_NO_BOX, ROW_PAGE_2], { 1: PAGE, 2: PAGE });
    expect(new Set(links.map((l) => l.id)).size).toBe(3);
    const again = evidenceLinksFromRows([ROW_WITH_BOX], { 1: PAGE });
    expect(again[0].id).toBe(links[0].id);      // same row -> same id
  });
});

describe('multiple evidence regions / multi-page', () => {
  it('filters by page so sheets stay independent', () => {
    const links = evidenceLinksFromRows([ROW_WITH_BOX, ROW_NO_BOX, ROW_PAGE_2], { 1: PAGE, 2: PAGE });
    expect(linksForPage(links, 1).map((l) => l.entity_id)).toEqual(['0', '1']);
    expect(linksForPage(links, 2).map((l) => l.entity_id)).toEqual(['2']);
    expect(linksForPage(links, 3)).toEqual([]);
  });

  it('reports coverage honestly', () => {
    const links = evidenceLinksFromRows([ROW_WITH_BOX, ROW_NO_BOX, ROW_PAGE_2], { 1: PAGE, 2: PAGE });
    expect(evidenceCoverage(links)).toEqual({ total: 3, withBox: 2, pages: [1, 2] });
  });

  it('handles many regions on one page', () => {
    const rows: RowLike[] = Array.from({ length: 12 }, (_, i) => ({
      _row_idx: i, PageNumber: 1, BBox: `${i * 100},${i * 50},80,40`, EvidenceText: `row ${i}`,
    }));
    const links = evidenceLinksFromRows(rows, { 1: PAGE });
    expect(drawableLinks(links)).toHaveLength(12);
    expect(new Set(links.map((l) => l.id)).size).toBe(12);
  });
});

describe('zoom / pan alignment', () => {
  const RECT: CanvasRect = { left: 55, top: 91, width: 800, height: 600 };

  it('evidence lands on the same drawing position at any view', () => {
    const [l] = evidenceLinksFromRows([ROW_WITH_BOX], { 1: PAGE });
    const box = denormalizeBBox(l.bbox_normalized, PAGE)!;
    const views: ViewTransform[] = [
      { scale: 1, tx: 0, ty: 0 },
      { scale: 0.12, tx: -400, ty: 260 },
      { scale: 11, tx: 3000, ty: -7000 },
    ];
    for (const tf of views) {
      const back = screenToPage(pageToScreen({ x: box.x, y: box.y }, RECT, tf), RECT, tf);
      expect(back.x).toBeCloseTo(box.x, 6);
      expect(back.y).toBeCloseTo(box.y, 6);
    }
    // The stored link is never rewritten by viewing.
    expect(l.bbox_normalized![0]).toBeCloseTo(310 / 2400, 12);
  });
});

describe('layer toggles', () => {
  it('routes every markup type to a layer', () => {
    expect(layerForMarkupType('ai_evidence')).toBe('aiEvidence');
    for (const t of ['rectangle', 'point', 'note', 'freehand']) {
      expect(layerForMarkupType(t)).toBe('userMarkup');
    }
    for (const t of ['measurement', 'polyline', 'area', 'rect_area', 'count_group']) {
      expect(layerForMarkupType(t)).toBe('measurements');
    }
  });

  it('hides only the toggled layer', () => {
    const onlyMarkup = { aiEvidence: false, structures: false, userMarkup: true, measurements: false };
    expect(isLayerVisible('ai_evidence', onlyMarkup)).toBe(false);
    expect(isLayerVisible('rectangle', onlyMarkup)).toBe(true);
    expect(isLayerVisible('area', onlyMarkup)).toBe(false);
  });

  it('defaults to everything visible', () => {
    expect(DEFAULT_LAYERS).toEqual({
      aiEvidence: true, structures: false, userMarkup: true, measurements: true,
    });
    for (const t of ['ai_evidence', 'note', 'polyline']) {
      expect(isLayerVisible(t, DEFAULT_LAYERS)).toBe(true);
    }
    // Structures are context, not the thing being checked — off by default.
    expect(isLayerVisible('structure_region', DEFAULT_LAYERS)).toBe(false);
  });
});
