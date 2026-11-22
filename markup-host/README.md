# markup-host

Static host for the official, unmodified Open PDF Studio (OPS) web bundle. cnstruct frames it for PDF markup. This folder only pins and fetches the bundle; nothing in the bundle is edited.

## Fetch

```
cd markup-host
node scripts/fetch-bundle.mjs
```

Downloads the release archive named in `ops-pin.json`, checks its SHA-256 against the pin, unpacks it to `dist/ops/<version>/`, checks every file against the bundle's own `MANIFEST.sha256`, and checks that `bron.json` (`versie`, `tag`, `commit`) matches the pin. Any mismatch removes the unpacked folder and exits 1. `dist/` is git-ignored.

Tests: `node --test markup-host/scripts/fetch-bundle.test.mjs`

## Upgrade

1. Edit `ops-pin.json`: new version, tag, asset, url, sha256 and commit.
2. Run the fetch; it unpacks to a new path, `dist/ops/<new version>/`.
3. Short check: open the page, mark up a PDF, save, reopen.
4. Point cnstruct at the new path.

Rollback: point cnstruct back at the previous path.

## Licence

Open PDF Studio is LGPL-3.0-or-later and includes AGPL MuPDF. It is served unmodified. Notices are at `/ops/<version>/THIRD-PARTY-NOTICES.txt`. Source for the pinned build: `https://github.com/OpenAEC-Foundation/open-pdf-studio/tree/<commit>` (commit from `ops-pin.json`).
