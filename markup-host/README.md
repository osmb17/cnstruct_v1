# markup-host

Static host for the official Open PDF Studio (OPS) web bundle. cnstruct frames it for PDF markup. This folder pins and fetches the bundle and adds one colour skin (see Skin); nothing else in the bundle is edited.

## Fetch

```
cd markup-host
node scripts/fetch-bundle.mjs
```

Downloads the release archive named in `ops-pin.json`, checks its SHA-256 against the pin, unpacks it to `dist/ops/<version>/`, checks every file against the bundle's own `MANIFEST.sha256`, and checks that `bron.json` (`versie`, `tag`, `commit`) matches the pin. Any mismatch removes the unpacked folder and exits 1. `dist/` is git-ignored.

Tests: `node --test markup-host/scripts/fetch-bundle.test.mjs`

## Skin

`skin/cnstruct-skin.css` recolours the Default (dark) theme from OPS orange to cnstruct blue. The other themes are untouched. `node scripts/apply-skin.mjs` (run after the fetch; `vercel.json` runs both) copies the CSS and `skin/MODIFICATIONS.txt` into the bundle and links the CSS from `index.html` with a SHA-384 integrity hash. Running it again replaces that link, never adds a second one.

The skin's only selector is `:root:not([data-theme]), [data-theme="default"]`. Never use a bare `:root`: it ties with `[data-theme=x]` in the built CSS, so a later bare `:root` would recolour every theme.

`check-deploy.mjs` checks that `index.html` links the skin, that the served CSS matches the integrity hash (a mismatch makes browsers drop the skin silently), and that `MODIFICATIONS.txt` is served. `index.html` is no longer hashed against the manifest because the skin edits it.

Tests: `node --test markup-host/scripts/apply-skin.test.mjs`

## Upgrade

1. Edit `ops-pin.json`: new version, tag, asset, url, sha256 and commit.
2. Run the fetch; it unpacks to a new path, `dist/ops/<new version>/`. Then run `apply-skin.mjs`: the build fails when the new release has orange Default-theme variables the skin does not set. Add them to `skin/cnstruct-skin.css`.
3. Short check: open the page, mark up a PDF, save, reopen.
4. Point cnstruct at the new path.

Rollback: point cnstruct back at the previous path.

## Licence

Open PDF Studio is LGPL-3.0-or-later and includes AGPL MuPDF. The only change is the colour skin, listed in `MODIFICATIONS.txt`. Notices are at `/ops/<version>/THIRD-PARTY-NOTICES.txt`. Source for the pinned build: `https://github.com/OpenAEC-Foundation/open-pdf-studio/tree/<commit>` (commit from `ops-pin.json`).
