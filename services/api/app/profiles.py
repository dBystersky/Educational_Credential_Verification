"""Weight profiles: the user-tunable weighting the aggregator runs under.

A profile is a named set of module weights plus the two verdict band edges.
`default` is seeded from Settings on startup and always exists.

Normalisation is deliberately server-side (spec rev A): the frontend sends
whatever raw numbers the user dragged sliders to, and the API is the single
place that turns them into weights summing to 1.0. That keeps the arithmetic
in the report reproducible from the stored profile alone.
"""

import logging
from datetime import UTC, datetime

from app.config import get_settings
from app.db import get_db
from app.pipeline.aggregator import DEFAULT_PROFILE, Weighting
from app.pipeline.registry import module_names

logger = logging.getLogger(__name__)

MAX_PROFILE_NAME = 64


class ProfileError(ValueError):
    """Invalid profile input - surfaced as a 4xx, never a 500."""


def _now() -> datetime:
    return datetime.now(UTC)


def normalise(weights: dict[str, float]) -> dict[str, float]:
    """Validate raw user weights and scale them to sum to 1.0.

    Rejects unknown modules, negative weights and an all-zero set (which would
    leave nothing to score with). Modules omitted by the caller are weighted 0 -
    an explicit way to switch a module off without unregistering it.
    """
    known = set(module_names())
    unknown = sorted(set(weights) - known)
    if unknown:
        raise ProfileError(
            f"Unknown module(s): {', '.join(unknown)}. Known: {', '.join(sorted(known))}."
        )

    cleaned = {name: float(weights.get(name, 0.0)) for name in known}
    negative = sorted(n for n, w in cleaned.items() if w < 0)
    if negative:
        raise ProfileError(f"Weights must be >= 0; got negative for {', '.join(negative)}.")

    total = sum(cleaned.values())
    if total <= 0:
        raise ProfileError("At least one module must have a weight above zero.")

    return {name: round(w / total, 6) for name, w in cleaned.items()}


def _validate_bands(likely_authentic_at: float, likely_forged_below: float) -> None:
    if not 0.0 <= likely_forged_below <= 1.0 or not 0.0 <= likely_authentic_at <= 1.0:
        raise ProfileError("Band edges must lie in [0, 1].")
    if likely_forged_below >= likely_authentic_at:
        raise ProfileError(
            "likely_forged_below must be less than likely_authentic_at, "
            "otherwise the inconclusive band is empty or inverted."
        )


def _to_weighting(doc: dict) -> Weighting:
    bands = doc.get("bands", {})
    settings = get_settings()
    return Weighting(
        profile=doc["_id"],
        weights=dict(doc["weights"]),
        likely_authentic_at=bands.get("likely_authentic", settings.band_likely_authentic),
        likely_forged_below=bands.get("likely_forged", settings.band_likely_forged),
    )


def _to_api(doc: dict) -> dict:
    return {
        "name": doc["_id"],
        "weights": doc["weights"],
        "bands": doc.get("bands", {}),
        "updated_at": doc.get("updated_at"),
        "is_default": doc["_id"] == DEFAULT_PROFILE,
    }


async def seed_default() -> None:
    """Keep `default` in step with the configured seed values.

    `default` tracks config rather than being a one-time seed. Changing a weight
    or a band edge in Settings would otherwise be a silent no-op on any database
    that had already been seeded: config would say one thing, every verdict
    would use another, and nothing would report the disagreement.

    The cost is that `default` is not a durable place to keep custom tuning -
    it is rewritten on the next start. Save a named profile for that; the UI's
    Save box does exactly that.
    """
    settings = get_settings()
    seeded = {
        "weights": normalise(settings.module_weights),
        "bands": {
            "likely_authentic": settings.band_likely_authentic,
            "likely_forged": settings.band_likely_forged,
        },
    }
    existing = await get_db().weight_profiles.find_one({"_id": DEFAULT_PROFILE})

    if existing is not None:
        same_weights = existing.get("weights") == seeded["weights"]
        same_bands = existing.get("bands") == seeded["bands"]
        if same_weights and same_bands:
            return
        logger.warning(
            "default profile differed from config; resyncing (weights %s, bands %s -> %s)",
            "ok" if same_weights else "stale",
            existing.get("bands"),
            seeded["bands"],
        )

    await save(
        DEFAULT_PROFILE,
        settings.module_weights,
        settings.band_likely_authentic,
        settings.band_likely_forged,
    )
    logger.info("default weight profile in sync with config")


async def save(
    name: str,
    weights: dict[str, float],
    likely_authentic_at: float,
    likely_forged_below: float,
) -> dict:
    name = name.strip()
    if not name or len(name) > MAX_PROFILE_NAME:
        raise ProfileError(f"Profile name must be 1-{MAX_PROFILE_NAME} characters.")

    _validate_bands(likely_authentic_at, likely_forged_below)
    doc = {
        "_id": name,
        "weights": normalise(weights),
        "bands": {
            "likely_authentic": likely_authentic_at,
            "likely_forged": likely_forged_below,
        },
        "updated_at": _now(),
    }
    await get_db().weight_profiles.replace_one({"_id": name}, doc, upsert=True)
    return _to_api(doc)


async def list_profiles() -> list[dict]:
    cursor = get_db().weight_profiles.find().sort("_id", 1)
    return [_to_api(doc) async for doc in cursor]


async def get_profile(name: str) -> dict | None:
    doc = await get_db().weight_profiles.find_one({"_id": name})
    return _to_api(doc) if doc else None


async def resolve(name: str | None) -> Weighting:
    """Look up a profile by name for an analysis run.

    Falls back to Settings when the store is empty (e.g. first boot, or a unit
    test with no Mongo) so scoring never hard-fails on a missing profile.
    """
    wanted = name or DEFAULT_PROFILE
    doc = await get_db().weight_profiles.find_one({"_id": wanted})
    if doc is None:
        if name:
            raise ProfileError(f"Unknown weight profile '{name}'.")
        return Weighting.from_settings()
    return _to_weighting(doc)


def weighting_from_raw(weights: dict[str, float], bands: dict | None = None) -> Weighting:
    """An ad-hoc, unsaved weighting - what the rescore slider sends."""
    settings = get_settings()
    bands = bands or {}
    authentic = float(bands.get("likely_authentic", settings.band_likely_authentic))
    forged = float(bands.get("likely_forged", settings.band_likely_forged))
    _validate_bands(authentic, forged)
    return Weighting(
        profile="custom",
        weights=normalise(weights),
        likely_authentic_at=authentic,
        likely_forged_below=forged,
    )


async def reconcile_profiles() -> None:
    """Bring stored profiles back in line with the registered module set.

    Modules get merged, renamed and added over a project's life. A profile
    saved against the old set would otherwise weight a module that no longer
    exists (harmless but confusing) or omit one that does - and an omitted
    module silently scores at weight 0, which looks like a working profile
    while quietly ignoring a whole analyser.

    Rules:
      * unknown modules are dropped
      * `default` gains any missing module at its configured seed weight
      * a user profile gains missing modules at 0 and logs a warning - their
        explicit relative intent is preserved rather than guessed at, but the
        gap is surfaced so someone retunes it
      * weights are renormalised afterwards
    """
    settings = get_settings()
    known = set(module_names())
    db = get_db()

    async for doc in db.weight_profiles.find():
        name = doc["_id"]
        stored = dict(doc.get("weights", {}))
        dropped = sorted(set(stored) - known)
        missing = sorted(known - set(stored))
        if not dropped and not missing:
            continue

        weights = {k: v for k, v in stored.items() if k in known}
        for module in missing:
            if name == DEFAULT_PROFILE:
                weights[module] = settings.module_weights.get(module, 0.0)
            else:
                weights[module] = 0.0

        if sum(weights.values()) <= 0:
            weights = dict(settings.module_weights)
            logger.warning("profile %s had no usable weights left; reset to seed", name)

        bands = doc.get("bands", {})
        await save(
            name,
            weights,
            bands.get("likely_authentic", settings.band_likely_authentic),
            bands.get("likely_forged", settings.band_likely_forged),
        )
        logger.warning(
            "reconciled weight profile %s: dropped=%s added=%s",
            name,
            dropped or "-",
            missing or "-",
        )
        if missing and name != DEFAULT_PROFILE:
            logger.warning(
                "profile %s now weights %s at 0 - retune it if those should count",
                name,
                ", ".join(missing),
            )
