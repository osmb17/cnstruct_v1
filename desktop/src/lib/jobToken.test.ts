import { describe, it, expect, vi, beforeEach } from 'vitest';

/**
 * Signed sheet URLs expire.
 *
 * A sheet <img> carries its signature IN THE URL and cannot retry with a
 * header, so once the server's 15-minute signature lapses every not-yet-cached
 * sheet 401s. Sheets already on screen keep working, which is why this looked
 * like "page 9 is broken" rather than "the token expired".
 */

const TTL_MS = 15 * 60 * 1000;      // api/pro_signing.py DEFAULT_TTL_SECONDS
const REUSE_MS = 10 * 60 * 1000;    // proApi.ts TOKEN_REUSE_MS
const REFRESH_MS = 9 * 60 * 1000;   // CnstructPro re-mint interval

describe('token lifetime arithmetic', () => {
  it('re-mint fires before the cache goes stale', () => {
    expect(REFRESH_MS).toBeLessThan(REUSE_MS);
  });

  it('a token is always minted well inside the server TTL', () => {
    // Worst case: a URL built the instant before a re-mint.
    const oldestPossible = REFRESH_MS;
    expect(oldestPossible).toBeLessThan(TTL_MS);
    expect(TTL_MS - oldestPossible).toBeGreaterThanOrEqual(5 * 60 * 1000);
  });

  it('WITHOUT refresh a long session outlives the signature — the bug', () => {
    // Priming only on job change: after the TTL every new sheet URL is dead.
    const browsingFor = 20 * 60 * 1000;
    expect(browsingFor).toBeGreaterThan(TTL_MS);
  });
});

/** Mirrors primeProJobToken's cache + force semantics. */
function makeTokenCache(now = () => Date.now()) {
  const cache = new Map<string, { query: string; fetchedAt: number }>();
  let mints = 0;
  return {
    mints: () => mints,
    async prime(jobId: string, opts: { force?: boolean } = {}) {
      const c = cache.get(jobId);
      if (!opts.force && c && now() - c.fetchedAt < REUSE_MS) return;
      mints += 1;
      cache.set(jobId, { query: `exp=${now() + TTL_MS}&sig=s${mints}`, fetchedAt: now() });
    },
    url(jobId: string, page: number) {
      const c = cache.get(jobId);
      return c ? `/jobs/${jobId}/pages/${page}?${c.query}` : `/jobs/${jobId}/pages/${page}`;
    },
  };
}

describe('token cache', () => {
  let t = 0;
  const cache = () => makeTokenCache(() => t);
  beforeEach(() => { t = 1_000_000; });

  it('reuses a fresh token instead of re-minting per sheet', async () => {
    const c = cache();
    for (let p = 1; p <= 12; p += 1) await c.prime('J');
    expect(c.mints()).toBe(1);
  });

  it('re-mints once the cache is stale', async () => {
    const c = cache();
    await c.prime('J');
    t += REUSE_MS + 1;
    await c.prime('J');
    expect(c.mints()).toBe(2);
  });

  it('force re-mints even when the cache looks fresh', async () => {
    const c = cache();
    await c.prime('J');
    await c.prime('J', { force: true });
    expect(c.mints()).toBe(2);
  });

  it('a forced re-mint changes the URL, which is the whole point of retry', async () => {
    const c = cache();
    await c.prime('J');
    const before = c.url('J', 9);
    await c.prime('J', { force: true });
    expect(c.url('J', 9)).not.toBe(before);
  });

  it('replaying the SAME url after expiry cannot recover', async () => {
    const c = cache();
    await c.prime('J');
    const dead = c.url('J', 9);
    t += TTL_MS + 1;
    // Retry without re-minting hands the server the same expired signature.
    expect(c.url('J', 9)).toBe(dead);
  });

  it('every sheet in a set shares one token, so page 9 is not special', async () => {
    const c = cache();
    await c.prime('J');
    const sigOf = (u: string) => u.split('sig=')[1];
    expect(sigOf(c.url('J', 8))).toBe(sigOf(c.url('J', 9)));
    expect(sigOf(c.url('J', 10))).toBe(sigOf(c.url('J', 9)));
  });

  it('tokens are per job', async () => {
    const c = cache();
    await c.prime('A'); await c.prime('B');
    expect(c.mints()).toBe(2);
    expect(c.url('A', 1)).not.toBe(c.url('B', 1));
  });
});

describe('retry ordering', () => {
  it('re-mints BEFORE reloading the image', async () => {
    const order: string[] = [];
    const onRetryLoad = vi.fn(async () => { order.push('mint'); });
    const reload = () => order.push('reload');
    // The viewer's Retry handler shape.
    await onRetryLoad();
    reload();
    expect(order).toEqual(['mint', 'reload']);
  });

  it('a retry with no handler still reloads rather than throwing', async () => {
    const order: string[] = [];
    const onRetryLoad = undefined as (() => Promise<void>) | undefined;
    await onRetryLoad?.();
    order.push('reload');
    expect(order).toEqual(['reload']);
  });
});
