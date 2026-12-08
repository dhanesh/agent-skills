#!/usr/bin/env python3
"""invoice: print an invoice from a CSV of line items.

Usage: invoice.py <items.csv>

The CSV has a header row `sku,description,qty,unit_price`. Prices are in EUR. The
invoice lists each line, the subtotal, the volume discount (5% off a subtotal of 500.00
or more), VAT at 20% and the total.
"""
import csv
import sys
from decimal import Decimal, ROUND_HALF_UP

VAT_RATE = Decimal("0.20")
VOLUME_THRESHOLD = Decimal("500.00")
VOLUME_RATE = Decimal("0.05")
CENT = Decimal("0.01")


def money(value):
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def read_items(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return [{"sku": row["sku"], "description": row["description"],
                 "qty": int(row["qty"]), "unit_price": Decimal(row["unit_price"])}
                for row in csv.DictReader(fh)]


def totals(items):
    subtotal = money(sum((i["qty"] * i["unit_price"] for i in items), Decimal("0")))
    volume = money(subtotal * VOLUME_RATE) if subtotal >= VOLUME_THRESHOLD else Decimal("0.00")
    net = subtotal - volume
    vat = money(net * VAT_RATE)
    return {"subtotal": subtotal, "volume": volume, "vat": vat, "total": net + vat}


def render(items):
    out = ["%-8s %-24s %4d x %8s = %9s" % (i["sku"], i["description"], i["qty"],
                                            i["unit_price"], money(i["qty"] * i["unit_price"]))
           for i in items]
    t = totals(items)
    out.append("Subtotal: %s EUR" % t["subtotal"])
    if t["volume"]:
        out.append("Volume discount (5%%): -%s EUR" % t["volume"])
    out.append("VAT (20%%): %s EUR" % t["vat"])
    out.append("Total: %s EUR" % t["total"])
    return "\n".join(out) + "\n"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        sys.stderr.write("usage: invoice.py <items.csv>\n")
        return 2
    sys.stdout.write(render(read_items(argv[0])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
