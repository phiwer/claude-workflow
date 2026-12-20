"""Stores orders in memory."""

_orders = {}


def save(order_id, total):
    """Store the total of an order."""
    _orders[order_id] = total


def total_of(order_id):
    """Return the total of an order."""
    if order_id not in _orders:
        raise ValueError(f"unknown order {order_id}")
    return _orders[order_id]
