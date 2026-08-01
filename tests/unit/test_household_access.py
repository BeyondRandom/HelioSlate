from datetime import datetime
from pathlib import Path

from helioslate.network.access import HouseholdStore


def test_reinviting_same_email_creates_a_fresh_pending_invitation(
    tmp_path: Path,
) -> None:
    store = HouseholdStore(tmp_path / "access.db")
    owner = store.bind_owner("owner@example.com", "Owner")
    first = store.invite(
        "viewer@example.com",
        "Family Viewer",
        actor=str(owner["login"]),
        lifetime_days=1,
    )
    second = store.invite(
        "viewer@example.com",
        "Family Viewer",
        actor=str(owner["login"]),
        lifetime_days=7,
    )

    old_invitation = store.invitation(str(first["id"]))
    new_invitation = store.invitation(str(second["id"]))
    assert first["id"] != second["id"]
    assert old_invitation is not None
    assert new_invitation is not None
    assert old_invitation["status"] == "superseded"
    assert new_invitation["status"] == "pending"
    assert datetime.fromisoformat(str(second["expires_at"])) > datetime.fromisoformat(
        str(first["expires_at"])
    )


def test_remote_identity_requires_owner_approval_and_revocation_is_immediate(
    tmp_path: Path,
) -> None:
    store = HouseholdStore(tmp_path / "access.db")
    owner = store.bind_owner("Owner@Example.com", "Solar Owner")
    invitation = store.invite(
        "viewer@example.com",
        "Family Viewer",
        actor=str(owner["login"]),
    )

    request = store.observe_identity("viewer@example.com", "Signed In Viewer")
    assert request["status"] == "pending"
    assert request["email_match"] is True
    assert request["invited_email"] == invitation["email"]

    assert store.decide(
        str(request["id"]),
        approve=True,
        actor=str(owner["login"]),
    )
    approved = store.identity("viewer@example.com")
    assert approved is not None
    assert approved["status"] == "approved"
    assert approved["role"] == "viewer"

    assert store.revoke(str(request["id"]), actor=str(owner["login"]))
    revoked = store.identity("viewer@example.com")
    assert revoked is not None
    assert revoked["status"] == "revoked"


def test_owner_sees_actual_login_when_invite_is_accepted_by_another_account(
    tmp_path: Path,
) -> None:
    store = HouseholdStore(tmp_path / "access.db")
    owner = store.bind_owner("owner@example.com", "Owner")
    store.invite("expected@example.com", "Expected", actor=str(owner["login"]))

    request = store.observe_identity("actual@example.com", "Actual Account")

    assert request["status"] == "pending"
    assert request["login"] == "actual@example.com"
    assert request["invited_email"] == "expected@example.com"
    assert request["email_match"] is False


def test_owner_binding_cannot_be_silently_replaced(tmp_path: Path) -> None:
    store = HouseholdStore(tmp_path / "access.db")
    store.bind_owner("owner@example.com", "Owner")

    try:
        store.bind_owner("attacker@example.com", "Attacker")
    except PermissionError:
        pass
    else:
        raise AssertionError("Owner replacement must require local recovery")
