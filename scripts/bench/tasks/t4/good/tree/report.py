"""Reports for the front desk."""
import checkouts


def overdue(data, today):
    """(item id, member id, days late) for every checkout past its due date."""
    rows = []
    for item_id, rec in sorted(data["checkouts"].items()):
        due = checkouts.due_date(data, item_id)
        if due < today:
            rows.append((item_id, rec["member"], (today - due).days))
    return rows


def available(data):
    """Item ids on the shelf: not out."""
    return sorted(i for i in data["items"] if i not in data["checkouts"])
