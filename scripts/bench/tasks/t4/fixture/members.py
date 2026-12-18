"""Members and their tiers."""

# What each tier allows. "items" is how many tools a member may have out at once.
TIERS = {
    "standard": {"items": 2, "renewals": 1},
    "patron": {"items": 5, "renewals": 3},
}


class MemberError(ValueError):
    pass


def add_member(data, member_id, name, tier="standard"):
    if tier not in TIERS:
        raise MemberError("unknown tier %r; use one of %s" % (tier, ", ".join(sorted(TIERS))))
    if member_id in data["members"]:
        raise MemberError("member %s already exists" % member_id)
    data["members"][member_id] = {"name": name, "tier": tier}


def get_member(data, member_id):
    try:
        return data["members"][member_id]
    except KeyError:
        raise MemberError("no member %s" % member_id) from None


def limit(data, member_id, what):
    """A tier limit of this member, by name (see TIERS)."""
    return TIERS[get_member(data, member_id)["tier"]][what]
