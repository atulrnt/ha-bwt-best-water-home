from __future__ import annotations

import datetime as dt


async def async_get_zone(name: str | None) -> dt.tzinfo | None:
    """Load an IANA time zone without blocking the event loop. Return None if unusable."""

    name = (name or "").strip()
    if not name:
        return None
    if name == "UTC":
        return dt.UTC
    # Imported here to allow unit tests of pure modules without HA installed.
    from homeassistant.util import dt as dt_util

    try:
        return await dt_util.async_get_time_zone(name)
    except (ValueError, OSError):  # Older Home Assistant versions let malformed names raise.
        return None
