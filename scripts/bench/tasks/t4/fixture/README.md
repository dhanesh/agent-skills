# shelf

A small command line tool for a community tool library. Members borrow hand, power and
garden tools for a set number of days, and can place holds on tools that are out.

```sh
python3 shelf.py add-item saw "Hand saw" hand
python3 shelf.py add-member ana Ana
python3 shelf.py checkout saw ana
python3 shelf.py report overdue
```

Run the tests with `make test`. Python 3.9 or later, standard library only.
