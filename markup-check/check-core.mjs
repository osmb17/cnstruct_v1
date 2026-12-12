// In-memory stand-in for the workspace host: answers the Open PDF Studio bridge
// (postMessage) with the one file the user picked. Nothing leaves the browser.
// No DOM dependency, so node:test can run it. Version 1 = the picked file;
// each save is version n+1.

let counter = 0;

export function createCheckBridge({ post, bundleOrigin, getFile, isOwnFrame, onStatus, ref }) {
  const myRef = ref || `check-${++counter}`;
  const status = onStatus || (() => {});
  let versions = null; // [{ naam, bytes, modified }], index 0 = version 1

  function load() {
    if (versions) return versions;
    const file = getFile();
    if (!file) throw fail('No PDF has been picked on this page yet.');
    versions = [{ naam: file.name, bytes: file.bytes.slice(0), modified: new Date().toISOString() }];
    return versions;
  }

  function own(id) {
    if (id !== undefined && id !== myRef) throw fail('This page may not open that file.');
  }

  function fail(fout, code) {
    return Object.assign(new Error(fout), code ? { code } : {});
  }

  function copyOf(v) { return v.bytes.slice(0); }

  function handleKind(v) {
    switch (v.soort) {
      case 'hallo':
        return { waarde: true };
      case 'open': {
        own(v.bestand);
        const list = load();
        const n = v.versie !== undefined && v.versie !== null ? v.versie : list.length;
        if (!Number.isInteger(n) || n < 1 || n > list.length) throw fail('No such version.');
        const bytes = copyOf(list[n - 1]);
        return {
          waarde: { bestand: myRef, naam: list[n - 1].naam, versie: n, alleen_lezen: v.versie != null, bytes },
          transfer: [bytes],
        };
      }
      case 'opslaan': {
        own(v.bestand);
        const list = load();
        if (!(v.bytes instanceof ArrayBuffer)) throw fail('No file received.');
        list.push({ naam: list[0].naam, bytes: v.bytes, modified: new Date().toISOString() });
        status(`Saved in this browser only (version ${list.length})`);
        return { waarde: { bestand: myRef, naam: list[0].naam, versie: list.length, conflict: false, melding: null, vergrendeld: false } };
      }
      case 'versies': {
        own(v.bestand);
        return { waarde: load().map((x, i) => ({ version: i + 1, modified: x.modified, author: 'This browser' })) };
      }
      case 'lijst':
        return { waarde: [] };
      case 'geopend':
        status('Open in the app. Saves stay in this browser only.');
        return { waarde: true };
      case 'melding':
        status('App says: ' + String(v.tekst ?? ''));
        return { waarde: true };
      default:
        throw fail('Unknown request: ' + v.soort, 'onbekende_soort');
    }
  }

  async function handle(event) {
    if (!event || event.origin !== bundleOrigin) return;
    if (isOwnFrame && !isOwnFrame(event.source)) return;
    const v = event.data;
    if (!v || v.werkplek !== 1 || typeof v.soort !== 'string') return;
    try {
      const { waarde, transfer } = handleKind(v);
      post({ werkplek: 1, antwoord: v.id, ok: true, waarde }, transfer || []);
    } catch (err) {
      post({ werkplek: 1, antwoord: v.id, ok: false, fout: err.message, ...(err.code ? { code: err.code } : {}) }, []);
    }
  }

  // Latest save (or the picked file) for the Download button.
  function latest() {
    if (!versions) return null;
    const x = versions[versions.length - 1];
    return { naam: x.naam, bytes: x.bytes, versie: versions.length };
  }

  return { handle, latest, ref: myRef };
}
