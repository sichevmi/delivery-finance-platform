from datetime import date

from app.modules.accounting import credit as c

FIRST = date(2026, 2, 1)

print("=== differentiated 100000/12%/4m ===")
d = c.build_schedule("100000", "12", 4, FIRST, c.DIFFERENTIATED)
for r in d:
    print(r)
print("totals", c.totals(d))

print("=== annuity 12m rows 1-3 ===")
s = c.build_schedule("100000", "12", 12, FIRST, c.ANNUITY)
for r in s[:3]:
    print(r)
print("pending_principal s[2:]", c.pending_principal(s[2:]))

print("=== rebuild annuity s[2:] - 10000 ===")
for r in c.rebuild_pending(s[2:], "10000", "12", c.ANNUITY):
    print(r)

print("=== rebuild differentiated d[1:] - 10000 ===")
for r in c.rebuild_pending(d[1:], "10000", "12", c.DIFFERENTIATED):
    print(r)

print("=== rebuild full ===")
print(c.rebuild_pending(d[1:], c.pending_principal(d[1:]), "12", c.DIFFERENTIATED))

print("=== summarize ===")
rows = [dict(row, paid=True, paid_date=date(2026, 2, 1)) for row in s[:2]] + [
    dict(row, paid=False, paid_date=None) for row in s[2:]
]
print(c.summarize(rows, date(2026, 2, 20)))

print("=== preview ===")
p = c.preview("50000", "15", 2, FIRST)
print({k: v for k, v in p.items() if k != "schedule"})
print(p["schedule"])
print("=== progress/status ===")
print(c.progress("25000", "100000"), c.progress("0", "0"))
print(c.effective_status(False, date(2026, 1, 1), date(2026, 2, 1)))
print(c.effective_status(False, date(2026, 2, 1), date(2026, 2, 1)))
print(
    c.paid_kind(True, date(2026, 1, 31), date(2026, 2, 1)),
    c.paid_kind(True, date(2026, 2, 1), date(2026, 2, 1)),
    c.paid_kind(False, None, date(2026, 2, 1)),
)
