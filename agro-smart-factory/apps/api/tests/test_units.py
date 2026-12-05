"""Pure unit-conversion rules."""

import uuid
from decimal import Decimal

import pytest

from app.core.errors import ValidationFailed
from app.models.catalog import Unit
from app.services.units import convert_between_units


def u(code: str, dim: str, factor: str) -> Unit:
    return Unit(id=uuid.uuid4(), code=code, name=code, dimension=dim, factor_to_base=Decimal(factor))


KG, G, L, ML, U = (
    u("kg", "mass", "1"),
    u("g", "mass", "0.001"),
    u("L", "volume", "1"),
    u("mL", "volume", "0.001"),
    u("u", "count", "1"),
)


def test_same_dimension():
    assert convert_between_units(Decimal("2500"), G, KG) == Decimal("2.5")
    assert convert_between_units(Decimal("1.5"), L, ML) == Decimal("1500")


def test_mass_volume_requires_density():
    with pytest.raises(ValidationFailed):
        convert_between_units(Decimal("1"), L, KG)


def test_mass_volume_with_density():
    # milk density 1.03 kg/L
    assert convert_between_units(Decimal("100"), L, KG, Decimal("1.03")) == Decimal("103.00")
    assert convert_between_units(Decimal("103"), KG, L, Decimal("1.03")) == Decimal("100")


def test_incompatible_dimensions():
    with pytest.raises(ValidationFailed):
        convert_between_units(Decimal("1"), U, KG, Decimal("1"))
