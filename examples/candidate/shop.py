import argparse
import json
import sys

p = argparse.ArgumentParser()
p.add_argument("quantity", type=int)
args = p.parse_args()
if args.quantity < 1:
    print("quantity must be positive", file=sys.stderr)
    raise SystemExit(2)
# Intentional example regression: applying the unit price only once.
print(json.dumps({"build": "new", "currency": "CAD", "subtotal": 250, "quantity": args.quantity}))
