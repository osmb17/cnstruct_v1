import test from 'node:test';
import assert from 'node:assert/strict';
import { createCheckBridge } from './check-core.mjs';

const ORIGIN = 'https://cnstruct-markup.vercel.app';
const bytesOf = (...n) => new Uint8Array(n).buffer;

function setup({ file = { name: 'plan.pdf', bytes: bytesOf(1, 2, 3) }, withFrame = true } = {}) {
  const sent = [];
  const frame = {};
  const bridge = createCheckBridge({
    post: (message, transfer) => sent.push({ message, transfer }),
    bundleOrigin: ORIGIN,
    getFile: () => file,
    ...(withFrame ? { isOwnFrame: (s) => s === frame } : {}),
    onStatus: (t) => sent.status = t,
  });
  const ask = (data, extra = {}) =>
    bridge.handle({ origin: ORIGIN, source: frame, data: { werkplek: 1, id: 1, ...data }, ...extra });
  return { bridge, sent, ask, frame };
}

test('ignores wrong origin, missing werkplek, foreign source, replies', async () => {
  const { sent, ask, bridge } = setup();
  await ask({ soort: 'hallo' }, { origin: 'https://evil.example' });
  await ask({ soort: 'hallo', werkplek: 2 });
  await ask({ soort: 'hallo' }, { source: {} });
  await bridge.handle({ origin: ORIGIN, source: undefined, data: null });
  await ask({ soort: undefined, antwoord: 1 });
  assert.equal(sent.length, 0);
});

test('hallo answers true, to the bundle origin', async () => {
  const { sent, ask } = setup();
  await ask({ soort: 'hallo', id: 7 });
  assert.deepEqual(sent[0].message, { werkplek: 1, antwoord: 7, ok: true, waarde: true });
});

test('open returns the picked file as version 1 with bytes transferred', async () => {
  const { sent, ask, bridge } = setup();
  await ask({ soort: 'open', bestand: bridge.ref });
  const { message, transfer } = sent[0];
  assert.equal(message.ok, true);
  assert.deepEqual(
    { ...message.waarde, bytes: undefined },
    { bestand: bridge.ref, naam: 'plan.pdf', versie: 1, alleen_lezen: false, bytes: undefined });
  assert.deepEqual([...new Uint8Array(message.waarde.bytes)], [1, 2, 3]);
  assert.deepEqual(transfer, [message.waarde.bytes]);
});

test('opslaan makes version 2, later open returns saved bytes, original kept', async () => {
  const { sent, ask, bridge } = setup();
  await ask({ soort: 'opslaan', bestand: bridge.ref, bytes: bytesOf(9, 9) });
  assert.deepEqual(sent[0].message.waarde,
    { bestand: bridge.ref, naam: 'plan.pdf', versie: 2, conflict: false, melding: null, vergrendeld: false });
  await ask({ soort: 'open', bestand: bridge.ref });
  assert.equal(sent[1].message.waarde.versie, 2);
  assert.deepEqual([...new Uint8Array(sent[1].message.waarde.bytes)], [9, 9]);
  await ask({ soort: 'open', bestand: bridge.ref, versie: 1 });
  assert.equal(sent[2].message.waarde.alleen_lezen, true);
  assert.deepEqual([...new Uint8Array(sent[2].message.waarde.bytes)], [1, 2, 3]);
  await ask({ soort: 'opslaan', bestand: bridge.ref, bytes: bytesOf(7) });
  assert.equal(sent[3].message.waarde.versie, 3);
  assert.equal(bridge.latest().versie, 3);
  assert.deepEqual([...new Uint8Array(bridge.latest().bytes)], [7]);
  assert.equal(sent.status, 'Saved in this browser only (version 3)');
});

test('opslaan without bytes fails; versies and lijst', async () => {
  const { sent, ask, bridge } = setup();
  await ask({ soort: 'opslaan', bestand: bridge.ref });
  assert.equal(sent[0].message.ok, false);
  await ask({ soort: 'opslaan', bestand: bridge.ref, bytes: bytesOf(1) });
  await ask({ soort: 'versies', bestand: bridge.ref });
  assert.deepEqual(sent[2].message.waarde.map((v) => v.version), [1, 2]);
  await ask({ soort: 'lijst' });
  assert.deepEqual(sent[3].message.waarde, []);
});

test('geopend and melding answer true and show status', async () => {
  const { sent, ask } = setup();
  await ask({ soort: 'geopend', bestand: 'x' });
  assert.equal(sent[0].message.waarde, true);
  await ask({ soort: 'melding', tekst: 'Hello', toon: 'info' });
  assert.equal(sent[1].message.waarde, true);
  assert.equal(sent.status, 'App says: Hello');
});

test('unknown soort, unknown file reference, no file picked', async () => {
  const { sent, ask } = setup();
  await ask({ soort: 'bogus', id: 3 });
  assert.deepEqual(sent[0].message, { werkplek: 1, antwoord: 3, ok: false, fout: 'Unknown request: bogus', code: 'onbekende_soort' });
  await ask({ soort: 'open', bestand: 'other' });
  assert.equal(sent[1].message.ok, false);
  const none = setup({ file: null });
  await none.ask({ soort: 'open', bestand: none.bridge.ref });
  assert.equal(none.sent[0].message.ok, false);
});

test('works without isOwnFrame (core only checks origin and werkplek)', async () => {
  const { sent, ask } = setup({ withFrame: false });
  await ask({ soort: 'hallo' }, { source: {} });
  assert.equal(sent.length, 1);
});
