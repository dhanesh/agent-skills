"""Load and save the library's JSON file."""
import json
import os

VERSION = 1


class StoreError(ValueError):
    pass


def empty():
    return {"version": VERSION, "items": {}, "members": {}, "checkouts": {}, "holds": []}


def load(path):
    if not os.path.exists(path):
        return empty()
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except ValueError as exc:
        raise StoreError("%s is not valid JSON (%s)" % (path, exc)) from None
    if data.get("version") != VERSION:
        raise StoreError("%s has version %r; this shelf reads version %d"
                         % (path, data.get("version"), VERSION))
    for key, default in (("items", {}), ("members", {}), ("checkouts", {}), ("holds", [])):
        data.setdefault(key, default)
    return data


def save(path, data):
    data["version"] = VERSION
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, sort_keys=True)
        fh.write("\n")
    os.replace(tmp, path)
