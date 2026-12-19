import argparse
import json
import sys

p = argparse.ArgumentParser()
p.add_argument("quantity", type=int)
args = p.parse_args()
if args.quantity < 1:
    print("quantity must be positive", file=sys.stderr)
    raise SystemExit(2)
print(json.dumps({"quantity": args.quantity, "subtotal": args.quantity * 250, "currency": "CAD", "build": "old"}))
