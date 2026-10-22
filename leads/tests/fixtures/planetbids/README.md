# PlanetBids fixtures

Sanitized subsets of real public responses from the County of Santa Barbara
vendor portal (portal 43874), captured 2026-10-20 from pages that need no login.
The raw captures stay outside Git.

Sanitizing: the contact name, phone and email were replaced with placeholders.
The internal `uploadedBy`/`userId` ids were dropped. Records were cut to a few
per file: listing 4 of 30, files 3 of 9, addenda 2 of 4. Field names, value
formats and the JSON:API structure are unchanged. Responses carry no tokens or
cookies.
