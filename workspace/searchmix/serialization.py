"""JSON serialization for records, results and fixture files.

Wire payloads carry the schema version so readers can reject shapes
they do not understand instead of guessing at field meanings.
"""
import json
import pathlib

from .models import SCHEMA_VERSION, Document


def document_to_dict(document):
    return {
        "id": document.id,
        "title": document.title,
        "body": document.body,
        "tags": list(document.tags),
        "updated_day": document.updated_day,
        "popularity": document.popularity,
        "feature_version": document.feature_version,
        "kind": document.kind,
    }


def document_from_dict(payload):
    if not isinstance(payload, dict):
        raise ValueError("document payload must be an object")
    missing = [key for key in ("id", "title") if key not in payload]
    if missing:
        raise ValueError("document payload missing fields %r" % (missing,))
    return Document(
        id=int(payload["id"]),
        title=str(payload["title"]),
        body=str(payload.get("body", "")),
        tags=tuple(payload.get("tags", ())),
        updated_day=int(payload.get("updated_day", 0)),
        popularity=float(payload.get("popularity", 0.0)),
        feature_version=int(payload.get("feature_version", 3)),
        kind=str(payload.get("kind", "doc")),
    )


def documents_to_json(documents):
    payload = {
        "schema_version": SCHEMA_VERSION,
        "documents": [document_to_dict(doc) for doc in documents],
    }
    return json.dumps(payload, sort_keys=True)


def documents_from_json(text):
    payload = json.loads(text)
    if isinstance(payload, dict):
        version = payload.get("schema_version", SCHEMA_VERSION)
        if version != SCHEMA_VERSION:
            raise ValueError(
                "schema_version %r does not match reader version %d"
                % (version, SCHEMA_VERSION))
        rows = payload.get("documents", [])
    else:
        rows = payload
    return [document_from_dict(row) for row in rows]


def result_payload_to_json(payload):
    return json.dumps(payload, sort_keys=True)


def load_fixture_documents(path):
    text = pathlib.Path(path).read_text(encoding="utf-8")
    return documents_from_json(text)


def load_fixture_queries(path):
    payload = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    if isinstance(payload, dict):
        queries = payload.get("queries", [])
    else:
        queries = payload
    return [str(query) for query in queries]


def dump_json_lines(rows):
    return "\n".join(json.dumps(row, sort_keys=True) for row in rows) + "\n"


def load_json_lines(text):
    return [json.loads(line) for line in text.splitlines() if line.strip()]
