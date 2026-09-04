import { describe, it, expect } from 'vitest';
import {
  buildSheetList, filterSheets, sheetContext, sheetLabel, sheetSubtitle, stepSheet,
} from './sheets';

const pages = (n: number) => Array.from({ length: n }, (_, i) => i + 1);

describe('sheet list is built from the RENDERED pages', () => {
  it('a freshly rendered set is fully navigable with no barlist at all', () => {
    // The architecture rule: navigation must not wait on Generate Barlist.
    const sheets = buildSheetList(pages(78), null);
    expect(sheets).toHaveLength(78);
    expect(sheets[46].page).toBe(47);
    expect(sheetLabel(sheets[46])).toBe('Page 47');
    expect(sheets.every((s) => s.sheetNumber === null)).toBe(true);
  });

  it.each([1, 2, 20, 78, 200])('handles a %i-page set', (n) => {
    const sheets = buildSheetList(pages(n), null);
    expect(sheets).toHaveLength(n);
    expect(sheets[n - 1].page).toBe(n);
  });

  it('upgrades labels when extraction later supplies sheet numbers', () => {
    const rows = [
      { PageNumber: 1, SheetNumber: 'S-001', StructureLabel: 'General Notes' },
      { PageNumber: 47, SheetNumber: 'S-501', StructureLabel: 'Headwall' },
    ];
    const sheets = buildSheetList(pages(78), rows);
    expect(sheetLabel(sheets[0])).toBe('S-001');
    expect(sheetLabel(sheets[46])).toBe('S-501');
    // Untouched pages keep the honest fallback.
    expect(sheetLabel(sheets[1])).toBe('Page 2');
  });

  it('never invents a sheet number or a title', () => {
    const sheets = buildSheetList(pages(3), [
      { PageNumber: 2, SheetNumber: 'nan', StructureLabel: 'nan' },
    ]);
    expect(sheets[1].sheetNumber).toBeNull();
    expect(sheetSubtitle(sheets[1])).toBe('');
    expect(sheetLabel(sheets[1])).toBe('Page 2');
  });

  it('lists real structures as context, capped so a row stays compact', () => {
    const rows = Array.from({ length: 6 }, (_, i) => ({
      PageNumber: 1, SheetNumber: 'S-1', StructureLabel: `Structure ${i}`,
    }));
    expect(buildSheetList(pages(1), rows)[0].structures).toHaveLength(3);
  });

  it('counts evidence and review badges per sheet', () => {
    const rows = [
      { PageNumber: 1, NeedsReview: 'true' },
      { PageNumber: 1, NeedsReview: 'true' },
      { PageNumber: 2, NeedsReview: 'false' },
    ];
    const sheets = buildSheetList(pages(2), rows, { 1: 5, 2: 0 });
    expect(sheets[0]).toMatchObject({ evidenceCount: 5, reviewCount: 2 });
    expect(sheets[1]).toMatchObject({ evidenceCount: 0, reviewCount: 0 });
  });

  it('a sheet with no barlist carries no badges at all', () => {
    const [s] = buildSheetList(pages(1), null);
    expect(s.evidenceCount).toBe(0);
    expect(s.reviewCount).toBe(0);
    expect(s.structures).toEqual([]);
  });
});

describe('search', () => {
  const sheets = buildSheetList(pages(78), [
    { PageNumber: 1, SheetNumber: 'S-001', StructureLabel: 'General Notes' },
    { PageNumber: 5, SheetNumber: 'S-101', StructureLabel: 'Foundation Plan' },
    { PageNumber: 47, SheetNumber: 'S-501', StructureLabel: 'Details' },
  ]);
  const found = (q: string) => filterSheets(sheets, q).map((s) => s.page);

  it('matches a sheet number', () => {
    expect(found('S-101')).toEqual([5]);
    expect(found('s-5')).toEqual([47]);
  });

  it('matches a structure name, case-insensitively', () => {
    expect(found('foundation')).toEqual([5]);
    expect(found('DETAIL')).toEqual([47]);
  });

  it('a bare number matches that page exactly, not every page containing it', () => {
    expect(found('47')).toEqual([47]);
    expect(found('7')).toEqual([7]);          // not 7,17,27,37,47,57,67,70..78
  });

  it('matches "page N"', () => {
    expect(found('page 12')).toEqual([12]);
  });

  it('clearing the search restores the whole set', () => {
    expect(filterSheets(sheets, '')).toHaveLength(78);
    expect(filterSheets(sheets, '   ')).toHaveLength(78);
  });

  it('an unmatched query returns nothing rather than everything', () => {
    expect(found('zzzz')).toEqual([]);
  });

  it('stays fast on a 200-sheet set', () => {
    const big = buildSheetList(pages(200), null);
    const t0 = performance.now();
    for (let i = 0; i < 50; i += 1) filterSheets(big, 'page 1');
    expect(performance.now() - t0).toBeLessThan(200);
  });
});

describe('current-sheet context', () => {
  it('always says where you are in the set', () => {
    const [s] = buildSheetList([47], null);
    expect(sheetContext(s, 78)).toBe('Page 47 of 78');
  });

  it('leads with the sheet number when one exists', () => {
    const sheets = buildSheetList([47], [{ PageNumber: 47, SheetNumber: 'S-501' }]);
    expect(sheetContext(sheets[0], 78)).toBe('S-501 · Page 47 of 78');
  });

  it('degrades safely with no active sheet', () => {
    expect(sheetContext(null, 78)).toBe('Page — of 78');
    expect(sheetContext(null, 0)).toBe('');
  });
});

describe('previous / next sheet', () => {
  const p = pages(78);
  it('steps forward and back', () => {
    expect(stepSheet(p, 47, 1)).toBe(48);
    expect(stepSheet(p, 47, -1)).toBe(46);
  });

  it('stops at both ends rather than wrapping', () => {
    expect(stepSheet(p, 78, 1)).toBeNull();
    expect(stepSheet(p, 1, -1)).toBeNull();
  });

  it('recovers when the current page is not in the list', () => {
    expect(stepSheet(p, 999, 1)).toBe(1);
    expect(stepSheet([], 1, 1)).toBeNull();
  });

  it('walks the whole 78-sheet set end to end', () => {
    let at = 1;
    const seen = [at];
    for (;;) {
      const next = stepSheet(p, at, 1);
      if (next == null) break;
      at = next; seen.push(at);
    }
    expect(seen).toHaveLength(78);
    expect(at).toBe(78);
  });
});
