"""Prices in whole cents."""


def with_vat(cents, percent):
    """Return the price including VAT, rounded down."""
    if cents < 0 or percent < 0:
        raise ValueError("cents and percent must not be negative")
    return cents + cents * percent // 100


def discounted(cents, quantity):
    """Return the total for quantity units; 10 percent off from 10 units on."""
    if cents < 0 or quantity < 1:
        raise ValueError("cents must not be negative and quantity must be at least 1")
    total = cents * quantity
    if quantity >= 10:
        total = total * 90 // 100
    return total
