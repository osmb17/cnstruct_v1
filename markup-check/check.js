// DOM glue for the check page: frames the markup bundle exactly as cnstruct
// will and answers its bridge from memory (see check-core.mjs).
import { createCheckBridge } from './check-core.mjs';

const BUNDLE_ORIGIN = 'https://cnstruct-markup.vercel.app';
const BUNDLE_URL = BUNDLE_ORIGIN + '/ops/2026.48.2/index.html';

const stage = document.getElementById('stage');
const statusEl = document.getElementById('status');
const fileInput = document.getElementById('file');
const downloadBtn = document.getElementById('download');

let frame = null;
let bridge = null;

const setStatus = (text) => {
  statusEl.textContent = text;
  downloadBtn.disabled = !(bridge && bridge.latest());
};

fileInput.addEventListener('change', async () => {
  const picked = fileInput.files && fileInput.files[0];
  if (!picked) return;
  const file = { name: picked.name, bytes: await picked.arrayBuffer() };
  const mine = (bridge = createCheckBridge({
    bundleOrigin: BUNDLE_ORIGIN,
    getFile: () => file,
    isOwnFrame: (source) => !!frame && source === frame.contentWindow,
    onStatus: setStatus,
    post: (message, transfer) => {
      if (bridge === mine && frame && frame.contentWindow) frame.contentWindow.postMessage(message, BUNDLE_ORIGIN, transfer);
    },
  }));
  // A fresh frame per file: only the hash would change, which does not reload.
  if (frame) frame.remove();
  frame = document.createElement('iframe');
  frame.setAttribute('sandbox', 'allow-scripts allow-same-origin allow-downloads allow-modals');
  frame.title = 'Markup app';
  frame.src = BUNDLE_URL + '#ouder=' + encodeURIComponent(location.origin)
    + '&app=pdf&bestand=' + encodeURIComponent(mine.ref) + '&taal=en';
  stage.appendChild(frame);
  setStatus('Opening ' + picked.name + ' (version 1)...');
});

window.addEventListener('message', (event) => { if (bridge) bridge.handle(event); });

downloadBtn.addEventListener('click', () => {
  const latest = bridge && bridge.latest();
  if (!latest) return;
  const url = URL.createObjectURL(new Blob([latest.bytes], { type: 'application/pdf' }));
  const a = document.createElement('a');
  a.href = url;
  a.download = latest.naam.replace(/\.pdf$/i, '') + '-v' + latest.versie + '.pdf';
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
});
