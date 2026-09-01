import { describe, it, expect } from 'vitest';
import type { ReviewFilter } from './review';
import {
  DERIVED_FIELDS, REVIEWABLE_FIELDS, changedFields, isDerivedField, isEditableField,
  matchesReviewFilter, nextUnreviewed, reviewProgress, reviewStatusOf, stepRow,
} from './review';

const row = (idx: number, status?: string, over: Record<string, unknown> = {}) => ({
  _row_idx: idx, BarMark: '500', BarSize: '#5', Quantity: '6', Spacing: '12in',
  Location: 'top mat', Description: 'top mat EW', CutLengthFinal: '8ft 0in',
  ...(status ? { _review_status: status } : {}), ...over,
});

describe('review status', () => {
  it('an AI row with no recorded review is unreviewed', () => {
    expect(reviewStatusOf(row(0))).toBe('unreviewed');
    expect(reviewStatusOf({})).toBe('unreviewed');
  });

  it('never reads an unknown status as reviewed', () => {
    for (const s of ['', 'nan', 'approved', 'true', 'ai_confirmed']) {
      expect(reviewStatusOf(row(0, s))).toBe('unreviewed');
    }
  });

  it('reads the two real states', () => {
    expect(reviewStatusOf(row(0, 'confirmed'))).toBe('confirmed');
    expect(reviewStatusOf(row(0, 'corrected'))).toBe('corrected');
  });
});

describe('field ownership', () => {
  it('source-interpretation fields are editable', () => {
    for (const f of ['BarMark', 'BarSize', 'Quantity', 'Spacing', 'Location', 'Description']) {
      expect(isEditableField(f)).toBe(true);
      expect(isDerivedField(f)).toBe(false);
    }
  });

  it('calculator-derived fields are never editable here', () => {
    for (const f of ['CutLengthFinal', 'DimA', 'DimB', 'DimG', 'BarShape', 'BendChartType']) {
      expect(isDerivedField(f)).toBe(true);
      expect(isEditableField(f)).toBe(false);
    }
  });

  it('the two sets never overlap', () => {
    const a = new Set(REVIEWABLE_FIELDS.map((f) => f.key));
    for (const f of DERIVED_FIELDS) expect(a.has(f.key)).toBe(false);
  });

  it('internal columns are neither', () => {
    for (const f of ['Confidence', 'BBox', '_row_idx', 'NeedsReviewReason']) {
      expect(isEditableField(f)).toBe(false);
      expect(isDerivedField(f)).toBe(false);
    }
  });
});

describe('changed fields', () => {
  const original = row(0);

  it('reports only what actually changed', () => {
    expect(changedFields(original, { Quantity: '9', BarSize: '#5' }))
      .toEqual({ Quantity: '9' });
  });

  it('a multi-field edit stays one coherent set', () => {
    expect(changedFields(original, { Quantity: '12', BarSize: '#6' }))
      .toEqual({ Quantity: '12', BarSize: '#6' });
  });

  it('an untouched form produces no correction', () => {
    expect(changedFields(original, {
      BarMark: '500', BarSize: '#5', Quantity: '6', Spacing: '12in',
    })).toEqual({});
  });

  it('silently drops any attempt to change a derived field', () => {
    expect(changedFields(original, { CutLengthFinal: '99ft', DimA: '1-1' })).toEqual({});
  });

  it('treats a nan cell as blank rather than as the text "nan"', () => {
    expect(changedFields(row(0, undefined, { Spacing: 'nan' }), { Spacing: '' })).toEqual({});
    expect(changedFields(row(0, undefined, { Spacing: 'nan' }), { Spacing: '12in' }))
      .toEqual({ Spacing: '12in' });
  });
});

describe('progress', () => {
  it('counts confirmed and corrected separately and never assumes review', () => {
    const rows = [row(0, 'confirmed'), row(1, 'corrected'), row(2), row(3, 'confirmed')];
    expect(reviewProgress(rows)).toEqual({
      total: 4, reviewed: 3, confirmed: 2, corrected: 1, unreviewed: 1,
    });
  });

  it('a fresh extraction is zero reviewed', () => {
    const rows = [row(0), row(1), row(2)];
    expect(reviewProgress(rows)).toEqual({
      total: 3, reviewed: 0, confirmed: 0, corrected: 0, unreviewed: 3,
    });
  });

  it('handles an empty barlist', () => {
    expect(reviewProgress([])).toEqual({
      total: 0, reviewed: 0, confirmed: 0, corrected: 0, unreviewed: 0,
    });
  });
});

describe('filtering', () => {
  const rows = [row(0, 'confirmed'), row(1, 'corrected'), row(2)];
  const only = (f: ReviewFilter) => rows.filter((r) => matchesReviewFilter(r, f))
    .map((r) => r._row_idx);

  it('filters by each state', () => {
    expect(only('all')).toEqual([0, 1, 2]);
    expect(only('confirmed')).toEqual([0]);
    expect(only('corrected')).toEqual([1]);
    expect(only('unreviewed')).toEqual([2]);
  });
});

describe('navigation', () => {
  it('finds the next unreviewed row after the current one', () => {
    const rows = [row(0, 'confirmed'), row(1), row(2), row(3, 'corrected')];
    expect(nextUnreviewed(rows, 0)?._row_idx).toBe(1);
    expect(nextUnreviewed(rows, 1)?._row_idx).toBe(2);
  });

  it('wraps around to earlier unreviewed rows', () => {
    const rows = [row(0), row(1, 'confirmed'), row(2, 'confirmed')];
    expect(nextUnreviewed(rows, 2)?._row_idx).toBe(0);
  });

  it('returns null when everything is reviewed, rather than looping', () => {
    expect(nextUnreviewed([row(0, 'confirmed'), row(1, 'corrected')], 0)).toBeNull();
    expect(nextUnreviewed([], null)).toBeNull();
  });

  it('starts from the top when nothing is selected', () => {
    expect(nextUnreviewed([row(0), row(1)], null)?._row_idx).toBe(0);
  });

  it('steps previous and next, stopping at the ends', () => {
    const rows = [row(0), row(1), row(2)];
    expect(stepRow(rows, 0, 1)?._row_idx).toBe(1);
    expect(stepRow(rows, 2, -1)?._row_idx).toBe(1);
    expect(stepRow(rows, 2, 1)).toBeNull();
    expect(stepRow(rows, 0, -1)).toBeNull();
  });

  it('falls back to the first row when the selection is not in the list', () => {
    // e.g. the filter changed under the reviewer.
    expect(stepRow([row(5), row(6)], 99, 1)?._row_idx).toBe(5);
  });
});
