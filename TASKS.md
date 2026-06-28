# CNSTRUCT — To-Do List

---

## 🔴 Now (Active)

- [ ] **D84 Wingwall** — review rules, confirm formulas against 2025 standard plan
- [ ] **D85 Wingwall** — review rules, confirm formulas against 2025 standard plan
- [ ] Run full test suite after wingwall changes (`pytest vistadetail/tests/test_engine.py -x -q`)
- [ ] Add Caltrans page to the app

---

## 🟡 Phase 1 — Ship RebarGenerator v1

- [ ] Make GitHub repo private
- [ ] Enable private contributions on GitHub profile
- [ ] Final UX polish pass on current Streamlit app
- [ ] Confirm all supported structure types are production-ready
- [ ] Get domain access from Dane (cnstruct.io registrar login)

---

## 🟠 Phase 2 — Website + Purchase Flow (cnstruct.io)

- [ ] Build Next.js landing page (hero, features, pricing)
- [ ] Set up Clerk for user authentication (signup, login, account dashboard)
- [ ] Set up Stripe Checkout for subscriptions
- [ ] Deploy to Vercel
- [ ] Point cnstruct.io DNS to Vercel
- [ ] Download button in account dashboard (post-subscription)
- [ ] Confirmation email on signup

---

## 🔵 Phase 3 — Desktop App

- [ ] Replace Streamlit UI with React frontend
- [ ] Wrap Python engine as a local API (FastAPI)
- [ ] Package with Tauri → .dmg (Mac) + .exe (Windows)
- [ ] License verification on app launch (calls hosted API)
- [ ] Host license/auth API on Railway
- [ ] End-to-end test: subscribe → download → launch → verified

---

## 🟣 Phase 4 — VistaProgram (Pro Tier / PDF Intake)

- [ ] Run headwall regression to validate caltrans_params fix
- [ ] Push VistaProgram commits (resolve index.lock first)
- [ ] Port D84/D85 wingwall solver to VistaProgram
- [ ] Port D80 box culvert solver to VistaProgram
- [ ] Port D91 junction structure solver to VistaProgram
- [ ] Wire VistaProgram as PDF upload → parametric → barlist pipeline
- [ ] Position as Pro tier upgrade on cnstruct.io

---

## 🌐 Phase 5 — Expansion

- [ ] WSDOT standard plans (Washington DOT)
- [ ] ODOT standard plans (Oregon DOT)
- [ ] TxDOT standard plans (Texas DOT)
