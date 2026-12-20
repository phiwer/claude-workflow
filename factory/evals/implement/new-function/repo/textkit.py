"""Small text helpers."""


def shorten(text, limit):
    """Cut text to at most limit characters."""
    if limit < 0:
        raise ValueError("limit must not be negative")
    return text[:limit]
