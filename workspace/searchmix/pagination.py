"""Result list paging for API and CLI consumers.

Offset paging serves the CLI report views. Cursor paging encodes
the last seen score and id pair so a client can walk a ranked list
without repeats when scores tie.
"""
import base64
import json


def page_slice(items, page=1, page_size=10):
    """One offset page plus the metadata a client needs to continue."""
    if page < 1:
        raise ValueError("page must start at 1")
    if page_size < 1:
        raise ValueError("page_size must be positive")
    total = len(items)
    start = (page - 1) * page_size
    rows = list(items[start:start + page_size])
    return {
        "items": rows,
        "page": page,
        "page_size": page_size,
        "total": total,
        "total_pages": (total + page_size - 1) // page_size if total else 0,
        "has_next": start + page_size < total,
        "has_previous": page > 1 and total > 0,
    }


def encode_cursor(score, record_id):
    payload = json.dumps({"score": score, "id": record_id},
                         separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii")


def decode_cursor(cursor):
    try:
        payload = base64.urlsafe_b64decode(cursor.encode("ascii"))
        decoded = json.loads(payload.decode("utf-8"))
        return float(decoded["score"]), int(decoded["id"])
    except (ValueError, KeyError, TypeError) as exc:
        raise ValueError("cursor is not readable") from exc


def cursor_page(entries, cursor=None, page_size=10):
    """Ranked entries after the cursor position, score then id order."""
    if page_size < 1:
        raise ValueError("page_size must be positive")
    ordered = sorted(entries, key=lambda e: (-e["score"], e["id"]))
    if cursor is not None:
        last_score, last_id = decode_cursor(cursor)
        ordered = [
            entry for entry in ordered
            if entry["score"] < last_score
            or (entry["score"] == last_score and entry["id"] > last_id)
        ]
    rows = ordered[:page_size]
    next_cursor = None
    if len(ordered) > page_size and rows:
        next_cursor = encode_cursor(rows[-1]["score"], rows[-1]["id"])
    return {"items": rows, "next_cursor": next_cursor,
            "remaining": max(0, len(ordered) - len(rows))}
