"""Prices in whole cents."""


def with_vat(cents, percent):
    """Return the price including VAT, rounded down."""
    if cents < 0 or percent < 0:
        raise ValueError("cents and percent must not be negative")
    return cents + cents * percent // 100
