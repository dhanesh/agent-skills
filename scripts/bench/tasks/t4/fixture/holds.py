"""Holds: a queue of members waiting for a tool."""


class HoldError(ValueError):
    pass


def place_hold(data, item_id, member_id):
    for h in data["holds"]:
        if h["item"] == item_id and h["member"] == member_id:
            raise HoldError("member %s already holds item %s" % (member_id, item_id))
    data["holds"].append({"item": item_id, "member": member_id})


def holders(data, item_id):
    """Members waiting for item_id, first in line first."""
    return [h["member"] for h in data["holds"] if h["item"] == item_id]


def first_hold(data, item_id):
    queue = holders(data, item_id)
    return queue[0] if queue else None


def remove_hold(data, item_id, member_id):
    data["holds"] = [h for h in data["holds"]
                     if not (h["item"] == item_id and h["member"] == member_id)]
