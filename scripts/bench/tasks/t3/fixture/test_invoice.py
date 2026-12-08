import os
import tempfile
import unittest
from decimal import Decimal

import invoice


def write_csv(rows):
    fd, path = tempfile.mkstemp(suffix=".csv")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write("sku,description,qty,unit_price\n")
        for row in rows:
            fh.write(",".join(str(x) for x in row) + "\n")
    return path


class InvoiceTest(unittest.TestCase):
    def test_small_invoice_has_no_volume_discount(self):
        t = invoice.totals(invoice.read_items(write_csv([("A1", "Pen", 2, "10.00")])))
        self.assertEqual(t["volume"], Decimal("0.00"))
        self.assertEqual(t["total"], Decimal("24.00"))

    def test_volume_discount_from_500(self):
        t = invoice.totals(invoice.read_items(write_csv([("B2", "Chair", 5, "100.00")])))
        self.assertEqual(t["volume"], Decimal("25.00"))
        self.assertEqual(t["vat"], Decimal("95.00"))
        self.assertEqual(t["total"], Decimal("570.00"))

    def test_render_lists_totals(self):
        text = invoice.render(invoice.read_items(write_csv([("A1", "Pen", 1, "1.00")])))
        self.assertIn("Total: 1.20 EUR", text)


if __name__ == "__main__":
    unittest.main()
