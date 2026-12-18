"""Mock 108 ambulance dial (T2.3).

PRD.md section 4 "Out of scope": "No real ambulance integration (demo uses
a mock dial to a demo number -- the only simulated ACTION in the whole
system; all DATA is real)." This module is that one deliberate simulation --
it is never to be mistaken for a real emergency call, and every caller/log
line it produces says so explicitly.

If a verified demo number + Amazon Connect flow exists at demo time, a real
`dial_fn` can be injected (e.g. one that places an outbound Connect call to
that one verified number only); until then the default `_stub_dial` just
records the attempt. Either way `simulated=True` must stay set -- never dial
the real 108 emergency number from this code path.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable, Optional

DEMO_DISCLAIMER = (
    "SIMULATED 108 DIAL -- demo only, no real emergency services were "
    "contacted. In a real emergency, call 108/112 directly."
)


def _stub_dial(demo_number: str, patient_id: str, reason: str) -> dict:
    return {"dialed": False, "demo_number": demo_number, "note": "stub: no real Connect call placed"}


def mock_dial_108(
    patient_id: str,
    reason: str,
    location: Optional[str] = None,
    demo_number: str = "+910000000000",  # placeholder -- replace with the verified demo number at build time
    dial_fn: Callable[[str, str, str], dict] = _stub_dial,
) -> dict:
    """Simulate escalating a RED-tier event to emergency services.

    Always returns `simulated=True` and the fixed disclaimer, regardless of
    whether a real (but demo-only, verified-number) dial backend is wired
    in via `dial_fn` -- the simulated/real distinction lives in whether a
    call is actually placed, never in whether we call it "simulated".
    """
    dial_result = dial_fn(demo_number, patient_id, reason)
    return {
        "simulated": True,
        "disclaimer": DEMO_DISCLAIMER,
        "patient_id": patient_id,
        "reason": reason,
        "location": location,
        "demo_number": demo_number,
        "dialed": dial_result.get("dialed", False),
        "logged_at": datetime.now(timezone.utc).isoformat(),
    }
