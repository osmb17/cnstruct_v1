"""Platform adapter registry: config `platform` -> adapter class."""
from __future__ import annotations

from leads.adapters.base import Adapter
from leads.adapters.planetbids import PlanetBidsAdapter

ADAPTERS: dict[str, type[Adapter]] = {
    PlanetBidsAdapter.platform: PlanetBidsAdapter,
}
