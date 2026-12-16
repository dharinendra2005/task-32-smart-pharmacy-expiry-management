"""Input validation and cold-chain threshold rules."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Optional, Tuple


SAFE_TEMP_MIN_C = 2.0
SAFE_TEMP_MAX_C = 8.0
FAILURE_HIGH_TEMP_C = 12.0
FAILURE_LOW_TEMP_C = 0.0

SUPPORTED_DATE_FORMATS = ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d")


def parse_date(value: Any) -> date:
    """Parse a date string or date/datetime object into a Python date."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if value is None:
        raise ValueError("Date value cannot be empty.")

    text = str(value).strip()
    if not text:
        raise ValueError("Date value cannot be empty.")

    for fmt in SUPPORTED_DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(
        f"Invalid date '{text}'. Expected YYYY-MM-DD (or DD-MM-YYYY / DD/MM/YYYY)."
    )


def validate_non_negative_int(value: Any, field_name: str, allow_zero: bool = True) -> int:
    """Validate an integer field."""
    try:
        num = int(float(value))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a whole number.") from exc

    if float(value) != num:
        raise ValueError(f"{field_name} must be a whole number without decimals.")
    if allow_zero and num < 0:
        raise ValueError(f"{field_name} cannot be negative.")
    if not allow_zero and num <= 0:
        raise ValueError(f"{field_name} must be greater than zero.")
    return num


def validate_non_negative_float(value: Any, field_name: str, allow_zero: bool = True) -> float:
    """Validate a numeric price/quantity field."""
    try:
        num = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a valid number.") from exc

    if allow_zero and num < 0:
        raise ValueError(f"{field_name} cannot be negative.")
    if not allow_zero and num <= 0:
        raise ValueError(f"{field_name} must be greater than zero.")
    return round(num, 2)


def validate_inventory_fields(
    medicine_name: str,
    batch_number: str,
    quantity: Any,
    purchase_price: Any,
    selling_price: Any,
    expiry_date_value: Any,
    reorder_level: Any = 20,
) -> dict[str, Any]:
    """Validate all fields for adding or updating an inventory batch."""
    med = (medicine_name or "").strip()
    if not med:
        raise ValueError("Medicine name is required.")

    batch = (batch_number or "").strip()
    if not batch:
        raise ValueError("Batch number is required.")

    qty = validate_non_negative_int(quantity, "Quantity", allow_zero=True)
    reorder = validate_non_negative_int(reorder_level, "Reorder level", allow_zero=True)
    p_price = validate_non_negative_float(purchase_price, "Purchase price", allow_zero=False)
    s_price = validate_non_negative_float(selling_price, "Selling price", allow_zero=False)
    exp_date = parse_date(expiry_date_value)

    return {
        "medicine_name": med,
        "batch_number": batch,
        "quantity": qty,
        "reorder_level": reorder,
        "purchase_price": p_price,
        "selling_price": s_price,
        "expiry_date": exp_date.isoformat(),
    }


def validate_transfer_request(
    source_store_id: int,
    destination_store_id: int,
    requested_quantity: Any,
    available_quantity: int,
    expiry_date_value: Any,
    reference_date: Optional[date] = None,
) -> Tuple[bool, str]:
    """Validate business rules for an inter-store stock transfer request.

    Rules enforced:
    - Source and destination stores must differ.
    - Requested quantity must be a positive integer <= available_quantity.
    - Expired medicines (expiry_date < today) can NEVER be transferred.
    """
    if source_store_id == destination_store_id:
        return False, "Source store and destination store must be different."

    try:
        qty = validate_non_negative_int(requested_quantity, "Requested quantity", allow_zero=False)
    except ValueError as err:
        return False, str(err)

    if available_quantity <= 0:
        return False, "Source batch has zero stock available to transfer."

    if qty > available_quantity:
        return (
            False,
            f"Requested quantity ({qty}) exceeds available source stock ({available_quantity}).",
        )

    try:
        exp_date = parse_date(expiry_date_value)
    except ValueError as err:
        return False, str(err)

    ref = reference_date or date.today()
    if (exp_date - ref).days < 0:
        return (
            False,
            f"Blocked: Batch expired on {exp_date.isoformat()}. Expired medicines must never be transferred.",
        )

    return True, "Valid transfer request."


def classify_temperature(
    temp_c: float,
    min_safe: float = SAFE_TEMP_MIN_C,
    max_safe: float = SAFE_TEMP_MAX_C,
) -> str:
    """Classify refrigerator temperature status against the 2°C–8°C safe band."""
    if temp_c is None:
        raise ValueError("Temperature reading cannot be empty.")
    temp = float(temp_c)

    if temp >= FAILURE_HIGH_TEMP_C or temp <= FAILURE_LOW_TEMP_C:
        return "Failure Warning"
    if temp > max_safe:
        return "High Temp Warning"
    if temp < min_safe:
        return "Low Temp Warning"
    return "Normal"
