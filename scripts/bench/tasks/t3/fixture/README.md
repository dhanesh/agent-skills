# invoice

Prints an invoice from a CSV of line items.

```sh
python3 invoice.py items.csv
```

- The CSV header is `sku,description,qty,unit_price`.
- All prices are in EUR, with two decimals.
- A subtotal of 500.00 EUR or more gets a 5% volume discount.
- VAT is 20%, charged on the subtotal after discounts.
- Run the tests with `python3 -m unittest`.
