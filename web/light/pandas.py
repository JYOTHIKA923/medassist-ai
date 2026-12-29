"""A very small stand-in for pandas, used only on GitHub Pages so that the page loads quickly on a phone.

build_pages.py reads the CSV files with the real pandas and stores the tables in frames.json. This file offers
only the table operations that the app uses. A missing value is NaN, as in pandas.
"""
import json
from pathlib import Path

NAN = float("nan")
_tables = None


def isna(value):
    return value is None or value != value


class Text:
    def __init__(self, items): self.items = items
    def strip(self): return Series([x.strip() if isinstance(x, str) else x for x in self.items])
    def upper(self): return Series([x.upper() if isinstance(x, str) else x for x in self.items])


class Series:
    def __init__(self, items): self.items = list(items)
    def __iter__(self): return iter(self.items)
    def __len__(self): return len(self.items)
    def __eq__(self, other): return Series([x == other for x in self.items])
    __hash__ = None
    def dropna(self): return Series([x for x in self.items if not isna(x)])
    def astype(self, kind): return Series([kind(x) for x in self.items])
    def isin(self, values): return Series([x in set(values) for x in self.items])
    @property
    def str(self): return Text(self.items)


class Rows:
    def __init__(self, rows): self.rows = rows
    def __getitem__(self, i): return self.rows[i]


class DataFrame:
    def __init__(self, rows=(), columns=()):
        self.rows, self.columns = [dict(r) for r in rows], list(columns)
    def __len__(self): return len(self.rows)
    @property
    def empty(self): return not self.rows
    @property
    def iloc(self): return Rows(self.rows)
    def __getitem__(self, key):
        if isinstance(key, Series):
            return DataFrame([r for r, keep in zip(self.rows, key) if keep], self.columns)
        return Series([r[key] for r in self.rows])
    def fillna(self, value):
        return DataFrame([{k: value if isna(v) else v for k, v in r.items()} for r in self.rows], self.columns)
    def iterrows(self): return enumerate(self.rows)
    def drop_duplicates(self, keys):
        first = {}
        for r in self.rows:
            first.setdefault(tuple(r[k] for k in keys), r)
        return DataFrame(first.values(), self.columns)


def read_csv(path, **_):
    global _tables
    path = Path(path)
    if _tables is None:
        _tables = json.loads((path.parent / "frames.json").read_text(encoding="utf-8"))
    t = _tables[path.name]
    return DataFrame([{c: NAN if v is None else v for c, v in zip(t["columns"], row)} for row in t["rows"]], t["columns"])
