"""IEEE 754 Single-Precision Floating-Point Fee Processor with Decimal Reference."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import struct
from typing import List, Tuple


class InvalidFeeInputError(ValueError):
    """Raised when fare or rate input is negative or non-numeric."""


@dataclass
class FeeComponentResult:
    """Comparison of one fee component between IEEE 754 single precision and exact Decimal."""

    name: str
    fp32_value: float
    exact_decimal: Decimal
    absolute_error: float
    sign: int
    exponent: int
    fraction: int
    underflow: bool = False


@dataclass
class FeeReport:
    """Full breakdown of fare, GST, Tatkal surcharge, total payable, and refund."""

    components: List[FeeComponentResult]


def to_fp32(x: float) -> float:
    """Convert Python float to IEEE 754 single-precision float (raises OverflowError if out of range)."""
    return struct.unpack(">f", struct.pack(">f", x))[0]


def fp32_fields(x: float) -> Tuple[int, int, int]:
    """Return (sign_bit, exponent_8bit, fraction_23bit) for IEEE 754 single precision."""
    bits = struct.unpack(">I", struct.pack(">f", x))[0]
    return bits >> 31, (bits >> 23) & 0xFF, bits & 0x7FFFFF


def _validate_non_negative(value: str | float, label: str) -> Decimal:
    try:
        dec = Decimal(str(value))
    except Exception as exc:
        raise InvalidFeeInputError(f"Invalid non-numeric value for {label}: {value}") from exc
    if not dec.is_finite() or dec < 0:
        raise InvalidFeeInputError(f"{label} must be a non-negative finite number (got {value}).")
    return dec


def calculate_fees(
    base_fare: str | float = 1245.50,
    gst_rate: str | float = 0.05,
    tatkal_rate: str | float = 0.30,
    cancel_rate: str | float = 0.25,
) -> FeeReport:
    """Compute fare, GST, Tatkal surcharge, total payable, and refund in IEEE 754 fp32 vs Decimal."""
    dec_base = _validate_non_negative(base_fare, "Base fare")
    dec_gst_rate = _validate_non_negative(gst_rate, "GST rate")
    dec_tatkal_rate = _validate_non_negative(tatkal_rate, "Tatkal rate")
    dec_cancel_rate = _validate_non_negative(cancel_rate, "Cancellation rate")

    # Exact Decimal calculations
    dec_gst = dec_base * dec_gst_rate
    dec_tatkal = dec_base * dec_tatkal_rate
    dec_total = dec_base + dec_gst + dec_tatkal
    dec_refund = dec_total * (Decimal("1") - dec_cancel_rate)

    # IEEE 754 single-precision calculations (step-by-step fp32 rounding)
    fp_base = to_fp32(float(dec_base))
    fp_gst = to_fp32(fp_base * to_fp32(float(dec_gst_rate)))
    fp_tatkal = to_fp32(fp_base * to_fp32(float(dec_tatkal_rate)))
    fp_total = to_fp32(to_fp32(fp_base + fp_gst) + fp_tatkal)
    fp_refund = to_fp32(fp_total * to_fp32(1.0 - to_fp32(float(dec_cancel_rate))))

    pairs = [
        ("Base fare", fp_base, dec_base),
        (f"GST @ {dec_gst_rate * 100:.0f}%", fp_gst, dec_gst),
        (f"Tatkal surcharge @ {dec_tatkal_rate * 100:.0f}%", fp_tatkal, dec_tatkal),
        ("Total payable", fp_total, dec_total),
        (f"Refund after {dec_cancel_rate * 100:.0f}% cancellation charge", fp_refund, dec_refund),
    ]

    components: List[FeeComponentResult] = []
    for name, fp_val, dec_val in pairs:
        s, e, f = fp32_fields(fp_val)
        underflow = dec_val > 0 and (fp_val == 0.0 or e == 0)
        abs_err = float(abs(Decimal(str(fp_val)) - dec_val))
        components.append(
            FeeComponentResult(
                name=name,
                fp32_value=fp_val,
                exact_decimal=dec_val,
                absolute_error=abs_err,
                sign=s,
                exponent=e,
                fraction=f,
                underflow=underflow,
            )
        )
    return FeeReport(components=components)
