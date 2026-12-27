"""Candidate status machine (contract v1).

Statuses: new | collecting | complete | booked | interviewed | hired |
rejected | handoff.

Legal transitions (everything else is rejected with 400):
- new        -> collecting, complete, rejected, handoff
- collecting -> complete, rejected, handoff
- complete   -> booked, rejected, handoff
- booked     -> interviewed, rejected, handoff
- interviewed-> hired, rejected, handoff
- hired      -> (terminal)
- rejected   -> (terminal)
- handoff    -> collecting, complete, rejected

Note: booking cancellation moves a candidate booked -> complete, but that
is done by the booking service (cancel booking), not by the generic status
endpoint, so it is not a free transition here.
"""
from __future__ import annotations

STATUSES = (
    "new",
    "collecting",
    "complete",
    "booked",
    "interviewed",
    "hired",
    "rejected",
    "handoff",
)

ALLOWED: dict[str, frozenset[str]] = {
    "new": frozenset({"collecting", "complete", "rejected", "handoff"}),
    "collecting": frozenset({"complete", "rejected", "handoff"}),
    "complete": frozenset({"booked", "rejected", "handoff"}),
    "booked": frozenset({"interviewed", "rejected", "handoff"}),
    "interviewed": frozenset({"hired", "rejected", "handoff"}),
    "hired": frozenset(),
    "rejected": frozenset(),
    "handoff": frozenset({"collecting", "complete", "rejected"}),
}


def can_transition(from_status: str, to_status: str) -> bool:
    """Same-status is a no-op (allowed, changes nothing); anything not in
    ALLOWED is illegal."""
    if from_status == to_status:
        return True
    return to_status in ALLOWED.get(from_status, frozenset())


def event_for_transition(from_status: str, to_status: str) -> str | None:
    """The contract event a status change produces."""
    if from_status == to_status:
        return None
    if to_status == "complete":
        return "candidate.completed"
    if to_status == "handoff":
        return "handoff.requested"
    return "candidate.updated"
