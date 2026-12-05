"""Explicit unit conversions. Mass↔volume only with a validated item density."""

from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ValidationFailed
from app.models.catalog import Item, ItemUnitConversion, Unit

Q4 = Decimal("0.0001")


def q4(value: Decimal) -> Decimal:
    return value.quantize(Q4, rounding=ROUND_HALF_UP)


def convert_between_units(quantity: Decimal, from_unit: Unit, to_unit: Unit, density_kg_per_l: Decimal | None
                          = None) -> Decimal:
    """Pure conversion between two generic units (density in kg/L for mass↔volume)."""
    if from_unit.id == to_unit.id:
        return quantity
    if from_unit.dimension == to_unit.dimension:
        return quantity * from_unit.factor_to_base / to_unit.factor_to_base
    dims = {from_unit.dimension, to_unit.dimension}
    if dims == {"mass", "volume"}:
        if density_kg_per_l is None or density_kg_per_l <= 0:
            raise ValidationFailed(
                "Conversion masse/volume impossible sans densité validée pour cet article",
                {"from": from_unit.code, "to": to_unit.code},
            )
        base = quantity * from_unit.factor_to_base  # kg or L
        converted = base * density_kg_per_l if from_unit.dimension == "volume" else base / density_kg_per_l
        return converted / to_unit.factor_to_base
    raise ValidationFailed(
        f"Unités incompatibles : {from_unit.code} → {to_unit.code}",
        {"from": from_unit.code, "to": to_unit.code},
    )


def to_item_base(db: Session, item: Item, quantity: Decimal, unit: Unit) -> Decimal:
    """Convert a quantity expressed in `unit` into the item's base unit."""
    if unit.tenant_id != item.tenant_id:
        raise ValidationFailed("Unité invalide")
    if unit.id == item.base_unit_id:
        return q4(quantity)
    specific = db.scalars(
        select(ItemUnitConversion).where(
            ItemUnitConversion.item_id == item.id, ItemUnitConversion.unit_id == unit.id
        )
    ).first()
    if specific is not None:
        return q4(quantity * specific.factor)
    density = item.density_kg_per_l if item.density_validated_at is not None else None
    return q4(convert_between_units(quantity, unit, item.base_unit, density))
