# CNSTRUCT Marketing Site (cnstruct.io)

Static Next.js site for CNSTRUCT: hero, features, pricing, and download/early-access
CTAs pointing at the web app (app.cnstruct.io). Fully prerendered, no server runtime.
Deployed to Vercel with **Root Directory = `website`**; see [DEPLOY.md](DEPLOY.md)
for DNS, domains, and the `RELEASE_READY` download-gating flag in `src/lib/site.ts`.

Brand: steel/black, Ferra-style layout. Copy must stay WCAG 2.1 AA and avoid em dashes.

## Develop

```bash
npm install
npm run dev     # http://localhost:3000
npm run build   # production build (what Vercel runs)
```

Agent note: this repo pins a Next.js version with breaking changes; read
[AGENTS.md](AGENTS.md) before writing code here.
