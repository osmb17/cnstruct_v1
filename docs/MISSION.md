# CNSTRUCT mission

CNSTRUCT simplifies and standardizes reinforcing-steel detailing by transforming
verified construction information into accurate, fabrication-ready barlists and
shop drawings.

The current emphasis is **known structures → deterministic detailing → trusted
output**. Prove accuracy through real detailing and fabrication work, preserve
corrections, and expand only as evidence supports it. A registered template is
not a declaration that every engineering assumption has been verified.

The long-term workflow is:

PLAN → IDENTIFY STRUCTURES → EXTRACT ENGINEERING INFORMATION → HUMAN VERIFICATION
→ CALCULATE REINFORCEMENT → GENERATE BARLIST + SHOP DRAWING → FIELD SCAN + VERIFY
→ RELEASE FOR FABRICATION → FABRICATE → DELIVER + INSTALL.

Classic is the direct, manual/verified-input expression of the detailing engine.
PRO belongs upstream: recognize supported structures, locate applicable details,
extract engineering inputs, and retain evidence for human confirmation. Models
must not invent reinforcement or replace deterministic engineering decisions.

The experimental SVG system is a candidate shared parametric drawing layer. It
must earn promotion through geometry, mark, engineering, and output validation.
Field verification and fabrication-release approval are intended checkpoints;
the current AR viewer is not a verified field-scanning system.

The proprietary dataset should connect source plans, structure identity, verified
geometry, engineering requirements, rule versions, calculations, bar records,
drawings, corrections, field verification, and fabrication/installation outcomes.
Incomplete correction or evaluation infrastructure is strategically important.
It must not be deleted merely because it is not connected to every workflow.

See [Architecture](ARCHITECTURE.md) for implementation boundaries,
[Repo Health](REPO_HEALTH.md) for present limitations, and
[Roadmap](ROADMAP.md) for the maintenance queue. This direction was established
by the owner for the 2026-09-14 consolidation pass.
