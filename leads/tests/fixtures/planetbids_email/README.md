# PlanetBids email fixtures

`opportunity_alert_sbcounty_146656.eml` is a sanitized copy of a genuine
PlanetBids "Opportunity Alert". It was sent by the County of Santa Barbara
portal (43874) for bid 146656 and received 2026-10-21.

Sanitizing: every routing, authentication and delivery header (Received,
ARC, DKIM, SPF, Delivered-To, Return-Path, X-*) was removed. The recipient
and Message-ID were replaced with `example.invalid` placeholders, and the
vendor name in the greeting was replaced with "VENDOR". The From, Subject
and Date headers and the HTML body are otherwise unchanged. The body holds
only public bid data and PlanetBids' own template. The raw email stays
outside Git, in the gitignored `leads_discovery/email/`.
