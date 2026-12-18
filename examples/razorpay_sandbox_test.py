"""Live Razorpay sandbox check with the owner's own test keys.

Keys come ONLY from the environment, never from this file:

    RAZORPAY_KEY_ID=rzp_test_... RAZORPAY_KEY_SECRET=... \
        python examples/razorpay_sandbox_test.py

Creates one test order (Rs 500) and reads it back. Test mode only:
live keys are refused by the adapter guard. No real money moves.
"""

from __future__ import annotations

import os
import sys

import httpx

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from agenttrust.rails_razorpay import API_BASE, RazorpayRouteSandboxRail


def main() -> int:
    rail = RazorpayRouteSandboxRail()  # raises if keys missing/live
    print(f"Key mode: {'test' if rail.key_id.startswith('rzp_test_') else 'UNKNOWN'}")
    auth = (rail.key_id, rail.key_secret)
    order = httpx.post(
        f"{API_BASE}/orders",
        auth=auth,
        json={"amount": 50000, "currency": "INR",
              "receipt": "agenttrust-sandbox-check"},
        timeout=30,
    )
    print("Create order:", order.status_code)
    if order.status_code != 200:
        print(order.text[:300])
        return 1
    oid = order.json()["id"]
    back = httpx.get(f"{API_BASE}/orders/{oid}", auth=auth, timeout=30)
    print("Read back:", back.status_code, back.json().get("status"))
    print("SANDBOX TEST PASSED" if back.status_code == 200 else "FAILED")
    return 0 if back.status_code == 200 else 1


if __name__ == "__main__":
    raise SystemExit(main())
