"""Checking tools out and in."""
import datetime

import catalog
import holds
import members


class CheckoutError(ValueError):
    pass


def parse_date(text):
    return datetime.date.fromisoformat(text)


def out_count(data, member_id):
    return sum(1 for c in data["checkouts"].values() if c["member"] == member_id)


def checkout(data, item_id, member_id, today):
    catalog.get_item(data, item_id)
    members.get_member(data, member_id)
    if item_id in data["checkouts"]:
        raise CheckoutError("item %s is already out" % item_id)
    first = holds.first_hold(data, item_id)
    if first is not None and first != member_id:
        raise CheckoutError("item %s is held for member %s" % (item_id, first))
    if out_count(data, member_id) >= members.limit(data, member_id, "items"):
        raise CheckoutError("member %s has the most items their tier allows" % member_id)
    data["checkouts"][item_id] = {"member": member_id, "out": today.isoformat()}
    if first == member_id:
        holds.remove_hold(data, item_id, member_id)


def return_item(data, item_id):
    if item_id not in data["checkouts"]:
        raise CheckoutError("item %s is not out" % item_id)
    del data["checkouts"][item_id]


def due_date(data, item_id):
    """The day the checkout of item_id is due back: one period of the item's kind per
    checkout and per renewal. A record with no "renewals" key has none (version 1 files)."""
    rec = data["checkouts"][item_id]
    periods = 1 + rec.get("renewals", 0)
    return parse_date(rec["out"]) + datetime.timedelta(
        days=catalog.period(data, item_id) * periods)


def renew(data, item_id, today):
    """Add one period to the checkout of item_id; return the new due date."""
    if item_id not in data["checkouts"]:
        raise CheckoutError("item %s is not out" % item_id)
    rec = data["checkouts"][item_id]
    member_id = rec["member"]
    if due_date(data, item_id) < today:
        raise CheckoutError("item %s is overdue; return it first" % item_id)
    waiting = [m for m in holds.holders(data, item_id) if m != member_id]
    if waiting:
        raise CheckoutError("item %s is held for member %s" % (item_id, waiting[0]))
    done = rec.get("renewals", 0)
    if done >= members.limit(data, member_id, "renewals"):
        raise CheckoutError("member %s has renewed item %s the most times their tier "
                            "allows" % (member_id, item_id))
    rec["renewals"] = done + 1
    return due_date(data, item_id)
