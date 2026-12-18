"""The catalog: tools the library owns, and how long each kind may be borrowed."""

# Days a member may keep a tool of each kind before it is due back.
KINDS = {
    "hand": 14,
    "power": 7,
    "garden": 21,
}


class CatalogError(ValueError):
    pass


def add_item(data, item_id, name, kind):
    if kind not in KINDS:
        raise CatalogError("unknown kind %r; use one of %s" % (kind, ", ".join(sorted(KINDS))))
    if item_id in data["items"]:
        raise CatalogError("item %s already exists" % item_id)
    data["items"][item_id] = {"name": name, "kind": kind}


def get_item(data, item_id):
    try:
        return data["items"][item_id]
    except KeyError:
        raise CatalogError("no item %s" % item_id) from None


def period(data, item_id):
    """Days a checkout of this item lasts."""
    return KINDS[get_item(data, item_id)["kind"]]
