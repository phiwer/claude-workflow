"""Reports on orders."""
import store


def line(order_id):
    """Return one report line for an order."""
    return f"{order_id}: {store.total_of(order_id)}"
