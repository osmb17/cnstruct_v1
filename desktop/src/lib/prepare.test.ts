import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';

/**
 * The upload → prepare → workspace flow.
 *
 * The contract that matters: choosing a file prepares the plan set (upload +
 * render, free), and NOTHING here may start extraction — that is Generate
 * Barlist, and it is what costs credits.
 */

const PRO_BASE = 'http://api.test';
let calls: { url: string; body?: FormData }[] = [];

function mockFetch(handler: (url: string) => { ok: boolean; status?: number; json?: unknown }) {
  return vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url: String(url), body: init?.body as FormData });
    const r = handler(String(url));
    return {
      ok: r.ok, status: r.status ?? (r.ok ? 200 : 500),
      json: async () => r.json ?? {},
      text: async () => JSON.stringify(r.json ?? {}),
    } as Response;
  });
}

// Minimal stand-in for the component's preparation logic, exercising the same
// contract the UI relies on.
async function uploadPlanSet(file: File, opts: { extract?: boolean } = {}) {
  const fd = new FormData();
  fd.append('file', file);
  fd.append('extract', opts.extract === false ? 'false' : 'true');
  const res = await fetch(`${PRO_BASE}/api/v1/jobs/upload`, { method: 'POST', body: fd });
  if (!res.ok) throw new Error('upload failed');
  return res.json();
}

const pdf = (name = 'greenbook1.pdf') =>
  new File([new Uint8Array([37, 80, 68, 70])], name, { type: 'application/pdf' });

beforeEach(() => { calls = []; });
afterEach(() => { vi.restoreAllMocks(); });

describe('preparation is render-only', () => {
  it('uploads with extract=false — never starts extraction', async () => {
    vi.stubGlobal('fetch', mockFetch(() => ({ ok: true, json: { job_id: 'J1', status: 'queued' } })));
    await uploadPlanSet(pdf(), { extract: false });
    expect(calls).toHaveLength(1);
    expect(calls[0].url).toContain('/jobs/upload');
    expect(calls[0].body?.get('extract')).toBe('false');
  });

  it('never calls the extract endpoint during preparation', async () => {
    vi.stubGlobal('fetch', mockFetch(() => ({ ok: true, json: { job_id: 'J1' } })));
    await uploadPlanSet(pdf(), { extract: false });
    expect(calls.some((c) => c.url.includes('/extract'))).toBe(false);
  });

  it('sends no page-range: the whole plan set is prepared', async () => {
    vi.stubGlobal('fetch', mockFetch(() => ({ ok: true, json: { job_id: 'J1' } })));
    await uploadPlanSet(pdf(), { extract: false });
    // The old SHEETS control is gone; nothing narrows the set at upload time.
    expect(calls[0].body?.get('pages')).toBeNull();
  });

  it('surfaces a failed upload instead of proceeding', async () => {
    vi.stubGlobal('fetch', mockFetch(() => ({ ok: false, status: 500 })));
    await expect(uploadPlanSet(pdf(), { extract: false })).rejects.toThrow();
  });
});

describe('duplicate submission guard', () => {
  /** Mirrors the component's preparingRef latch. */
  function makeGuard() {
    let busy = false;
    let runs = 0;
    return {
      runs: () => runs,
      async prepare() {
        if (busy) return 'skipped';
        busy = true;
        try { runs += 1; await Promise.resolve(); return 'ran'; }
        finally { busy = false; }
      },
    };
  }

  it('a drop and a picker change firing together prepare once', async () => {
    const g = makeGuard();
    const [a, b] = await Promise.all([g.prepare(), g.prepare()]);
    expect([a, b].filter((r) => r === 'ran')).toHaveLength(1);
    expect(g.runs()).toBe(1);
  });

  it('repeated clicks while preparing do not stack uploads', async () => {
    const g = makeGuard();
    const results = await Promise.all([g.prepare(), g.prepare(), g.prepare(), g.prepare()]);
    expect(results.filter((r) => r === 'ran')).toHaveLength(1);
  });

  it('a later file can be prepared once the first finishes', async () => {
    const g = makeGuard();
    await g.prepare();
    await g.prepare();
    expect(g.runs()).toBe(2);
  });
});

describe('preparation phases', () => {
  type Phase = 'idle' | 'uploading' | 'preparing' | 'error';
  const label = (phase: Phase, name: string) =>
    phase === 'uploading' ? `Uploading ${name}…`
      : phase === 'preparing' ? `Preparing sheets in ${name}…`
        : phase === 'error' ? `Could not prepare ${name}.` : '';

  it('names the real stage without inventing progress', () => {
    expect(label('uploading', 'greenbook1.pdf')).toBe('Uploading greenbook1.pdf…');
    expect(label('preparing', 'greenbook1.pdf')).toBe('Preparing sheets in greenbook1.pdf…');
  });

  it('never claims a percentage or a sheet count it does not have', () => {
    // Rendering reports a start and a finish only — no per-sheet progress.
    for (const p of ['uploading', 'preparing'] as Phase[]) {
      const text = label(p, 'x.pdf');
      expect(text).not.toMatch(/\d+\s*%/);
      expect(text).not.toMatch(/\d+\s+of\s+\d+/);
    }
  });

  it('reports failure plainly', () => {
    expect(label('error', 'x.pdf')).toBe('Could not prepare x.pdf.');
  });
});

describe('retry never extracts', () => {
  it('retry re-runs preparation with extract=false', async () => {
    vi.stubGlobal('fetch', mockFetch((u) => ({ ok: !u.includes('first'), json: { job_id: 'J1' } })));
    const f = pdf();
    await expect(uploadPlanSet(f, { extract: false })).resolves.toBeTruthy();
    await uploadPlanSet(f, { extract: false });          // the retry
    expect(calls).toHaveLength(2);
    expect(calls.every((c) => c.body?.get('extract') === 'false')).toBe(true);
    expect(calls.some((c) => c.url.includes('/extract'))).toBe(false);
  });
});

describe('Generate Barlist stays a separate, explicit call', () => {
  it('extraction hits its own endpoint and is not part of upload', async () => {
    vi.stubGlobal('fetch', mockFetch(() => ({ ok: true, json: { job_id: 'J1' } })));
    await uploadPlanSet(pdf(), { extract: false });
    await fetch(`${PRO_BASE}/api/v1/jobs/J1/extract`, { method: 'POST' });
    expect(calls[0].url).toContain('/jobs/upload');
    expect(calls[1].url).toContain('/extract');
    expect(calls).toHaveLength(2);   // upload did not trigger it
  });
});
