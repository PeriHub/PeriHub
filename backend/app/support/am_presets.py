"""Built-in AM material presets (public library `Material` rows tagged "am", owned by a system user).

Why: the license-gated AM workflow (ee/am.py, Phase 2) lets users pick a polymer preset that fills the block, thermal
and additive sections of the deck. They are plain library materials so sharing/listing needs no new code; `properties`
is a library Material (`{name, params}`) plus an `am` key with the PeriLab keys verbatim, which the frontend merges
into the deck (src/lib/utils/am-deck.ts) and drops before the material reaches the (strict) backend Material model.

Migration 0001_initial inserts `AM_PRESETS` with plain table inserts (the ORM models would break on a later column
change); `seed()` is the ORM equivalent for the unit tests, which build the schema without alembic.
Unit system: mm, s, t, K (density t/mm^3, specific heat mm^2/(s^2 K) = 1e6 * J/(kg K), conductivity W/(m K) as PLA).
"""

from sqlalchemy.orm import Session

from ..db.models import VISIBILITY_PUBLIC, Material, User

SYSTEM_EMAIL = "system@perihub.local"
SOURCE = "PeriHub built-in"

# Shared by all presets (PLA values from PeriLab test/fullscale_tests/test_Additive/additive_gcode.yaml).
_THERMAL = {
    "Thermal Model": "Thermal Flow+Heat Transfer",
    "Type": "Bond based",
    "Bed Temperature": 298.15,
    "Bed Thermal Conductivity": 1.2,
    "Environmental Temperature": 298.15,
    "Heat Transfer Coefficient": 15.0e-3,
}


def _preset(name, density, specific_heat, conductivity, print_temp, hdt):
    return {
        "name": name,
        "tags": ["am"],
        "source": SOURCE,
        "properties": {
            "name": name,
            "params": {},
            "am": {
                "block": {"Density": density, "Specific Heat Capacity": specific_heat},
                "thermal": {**_THERMAL, "Thermal Conductivity": conductivity},
                "additive": {
                    "Print Temperature": print_temp,
                    "Heat Deflection Temperature": hdt,
                    "HDT Overprints": 2,
                    "HDT Band Lower": 20.0,
                    "HDT Band Upper": 10.0,
                },
            },
        },
    }


# Everything except PLA's block/thermal/additive numbers is a typical datasheet/literature value, not a measurement:
# the HDT (K, ~0.45 MPa), PETG and ABS rows are assumptions to be replaced by the user's own filament data.
# The HDT band (overprints, K below / above the HDT at the first overprint) is the same starting value for all
# presets, to be tuned per filament.
AM_PRESETS: list[dict] = [
    _preset("PLA", 1.31e-9, 1800.0e6, 0.12, 653.15, 328.15),  # HDT 55 C
    _preset("PETG", 1.27e-9, 1200.0e6, 0.20, 513.15, 343.15),  # 240 C print, HDT 70 C, cp ~1200 J/(kg K)
    _preset("ABS", 1.05e-9, 1400.0e6, 0.17, 523.15, 371.15),  # 250 C print, HDT 98 C, cp ~1400 J/(kg K)
]


def seed(session: Session) -> None:
    """Create the system user and any missing preset (idempotent). Flushes; the caller commits."""
    owner = session.query(User).filter(User.email == SYSTEM_EMAIL).one_or_none()
    if owner is None:
        owner = User(email=SYSTEM_EMAIL, display_name="PeriHub", auth_provider="local", role="viewer")
        session.add(owner)
        session.flush()
    have = {name for (name,) in session.query(Material.name).filter(Material.owner_id == owner.id)}
    for preset in AM_PRESETS:
        if preset["name"] not in have:
            session.add(Material(owner_id=owner.id, visibility=VISIBILITY_PUBLIC, **preset))
    session.flush()
