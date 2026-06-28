# Deploying the CNSTRUCT site (cnstruct.io)

The marketing / investor site is a static Next.js app. It builds to fully
prerendered HTML, so it can host on Vercel's free tier with no server runtime.

## 1. First deploy to Vercel

1. Push this repo to GitHub (the site lives in the `website/` subfolder).
2. On <https://vercel.com> → **Add New → Project** → import the repo.
3. When prompted, set **Root Directory = `website`**. Vercel auto-detects
   Next.js; framework preset, build command (`next build`), and output are
   correct by default. No environment variables are needed yet.
4. Deploy. You'll get a `*.vercel.app` URL to review.

## 2. Point cnstruct.io at Vercel

In Vercel: **Project → Settings → Domains → Add** `cnstruct.io` (and
`www.cnstruct.io`). Vercel shows the exact records. With the apex domain you
have two options at your registrar's DNS:

| Record | Host | Value |
|--------|------|-------|
| `A`     | `@`   | `76.76.21.21` (Vercel's apex IP — confirm the value Vercel shows you) |
| `CNAME` | `www` | `cname.vercel-dns.com` |

Some registrars support `ALIAS`/`ANAME` at the apex — if so, point `@` to
`cname.vercel-dns.com` instead of the A record. TLS certificates are issued
automatically by Vercel once DNS resolves (usually minutes, up to ~24h).

## 3. Turning on real downloads

The download buttons are gated by `RELEASE_READY` in `src/lib/site.ts`:

- **`false` (current):** buttons become a "Request early access" mailto to
  `SITE.contactEmail`. No dead links in front of investors.
- **`true`:** buttons link to the installer URLs in `DOWNLOADS`. Those default
  to GitHub Releases asset paths
  (`github.com/osmb17/cnstruct_v1/releases/latest/download/...`).

Flip `RELEASE_READY` to `true` once signed installers are published, and adjust
the `url`/`ready` fields per platform (Windows starts as `ready: false`).

## 4. Things to set before launch

- `SITE.contactEmail` in `src/lib/site.ts` — set to your real inbox.
- Add an Open Graph image: drop `opengraph-image.png` (1200×630) into
  `src/app/` and Next will wire it into the metadata automatically.
- Optional: add `src/app/icon.png` to replace the default favicon with the
  CNSTRUCT mark.
