from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from sqlalchemy import DateTime, String, Text, UniqueConstraint, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

EMAIL_PATTERN = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}$")
DEVICE_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


class Base(DeclarativeBase):
    pass


class HouseholdOwner(Base):
    __tablename__ = "household_owner"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    login: Mapped[str] = mapped_column(String(255), unique=True)
    display_name: Mapped[str | None] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class HouseholdInvitation(Base):
    __tablename__ = "household_invitations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    email: Mapped[str] = mapped_column(String(255), index=True)
    display_name: Mapped[str | None] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(16))
    tailscale_invite_id: Mapped[str | None] = mapped_column(String(128))
    tailscale_invite_url: Mapped[str | None] = mapped_column(Text)
    onboarding_url: Mapped[str | None] = mapped_column(Text)
    email_status: Mapped[str | None] = mapped_column(String(32))
    email_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class HouseholdMember(Base):
    __tablename__ = "household_members"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    login: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    display_name: Mapped[str | None] = mapped_column(String(160))
    invited_email: Mapped[str | None] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RemoteDashboardSession(Base):
    __tablename__ = "remote_dashboard_sessions"
    __table_args__ = (
        UniqueConstraint("login", "client_id", name="uq_remote_dashboard_login_client"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    login: Mapped[str] = mapped_column(String(255), index=True)
    client_id: Mapped[str] = mapped_column(String(64))
    device_label: Mapped[str] = mapped_column(String(160))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class AccessAudit(Base):
    __tablename__ = "access_audit"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    event: Mapped[str] = mapped_column(String(48), index=True)
    actor: Mapped[str | None] = mapped_column(String(255))
    subject: Mapped[str | None] = mapped_column(String(255))
    detail: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def normalize_email(value: str) -> str:
    normalized = value.strip().casefold()
    if len(normalized) > 255 or not EMAIL_PATTERN.fullmatch(normalized):
        raise ValueError("Enter a valid email address")
    return normalized


def normalize_login(value: str) -> str:
    return normalize_email(value)


def normalize_name(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        return None
    return cleaned[:160]


def utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class HouseholdStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(f"sqlite:///{path}", connect_args={"timeout": 10})
        with self.engine.connect() as connection:
            connection.exec_driver_sql("PRAGMA journal_mode=WAL")
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")
        Base.metadata.create_all(self.engine)
        self._migrate_invitations()

    def _migrate_invitations(self) -> None:
        with self.engine.connect() as connection:
            columns = {
                row[1]
                for row in connection.exec_driver_sql(
                    "PRAGMA table_info(household_invitations)"
                )
            }
        additions = {
            "tailscale_invite_id": "VARCHAR(128)",
            "tailscale_invite_url": "TEXT",
            "onboarding_url": "TEXT",
            "email_status": "VARCHAR(32)",
            "email_sent_at": "DATETIME",
            "cancelled_at": "DATETIME",
        }
        with self.engine.begin() as connection:
            for name, sql_type in additions.items():
                if name not in columns:
                    connection.exec_driver_sql(
                        f"ALTER TABLE household_invitations ADD COLUMN {name} {sql_type}"
                    )

    def _audit(
        self,
        session: Session,
        event: str,
        *,
        actor: str | None = None,
        subject: str | None = None,
        detail: str | None = None,
    ) -> None:
        session.add(
            AccessAudit(
                id=str(uuid4()),
                event=event,
                actor=actor,
                subject=subject,
                detail=detail,
                created_at=datetime.now(UTC),
            )
        )

    def bind_owner(self, login: str, display_name: str | None) -> dict[str, object]:
        login = normalize_login(login)
        display_name = normalize_name(display_name)
        with Session(self.engine) as session:
            owner = session.scalar(select(HouseholdOwner))
            if owner is None:
                owner = HouseholdOwner(
                    id=str(uuid4()),
                    login=login,
                    display_name=display_name,
                    created_at=datetime.now(UTC),
                )
                session.add(owner)
                self._audit(session, "owner_bound", actor=login, subject=login)
                session.commit()
            elif owner.login != login:
                raise PermissionError(
                    "This HelioSlate system is already bound to another owner"
                )
            elif display_name and owner.display_name != display_name:
                owner.display_name = display_name
                session.commit()
            return owner_dict(owner)

    def owner(self) -> dict[str, object] | None:
        with Session(self.engine) as session:
            owner = session.scalar(select(HouseholdOwner))
            return owner_dict(owner) if owner else None

    def invite(
        self,
        email: str,
        display_name: str | None,
        *,
        actor: str,
        lifetime_days: int = 30,
    ) -> dict[str, object]:
        email = normalize_email(email)
        display_name = normalize_name(display_name)
        now = datetime.now(UTC)
        with Session(self.engine) as session:
            existing_member = session.scalar(
                select(HouseholdMember).where(
                    HouseholdMember.login == email,
                    HouseholdMember.status == "approved",
                )
            )
            if existing_member is not None:
                raise ValueError("That account already has access")
            for invitation in session.scalars(
                select(HouseholdInvitation).where(
                    HouseholdInvitation.email == email,
                    HouseholdInvitation.status == "pending",
                )
            ):
                invitation.status = "superseded"
            invitation = HouseholdInvitation(
                id=str(uuid4()),
                email=email,
                display_name=display_name,
                status="pending",
                tailscale_invite_id=None,
                tailscale_invite_url=None,
                onboarding_url=None,
                email_status="not_sent",
                email_sent_at=None,
                cancelled_at=None,
                created_at=now,
                expires_at=now + timedelta(days=lifetime_days),
            )
            session.add(invitation)
            self._audit(
                session,
                "invitation_created",
                actor=actor,
                subject=email,
            )
            session.commit()
            return invitation_dict(invitation)

    def attach_network_invite(
        self,
        invitation_id: str,
        *,
        tailscale_invite_id: str,
        tailscale_invite_url: str,
        onboarding_url: str,
        actor: str,
    ) -> dict[str, object]:
        with Session(self.engine) as session:
            invitation = session.get(HouseholdInvitation, invitation_id)
            if invitation is None or invitation.status != "pending":
                raise ValueError("That invitation is no longer pending")
            invitation.tailscale_invite_id = tailscale_invite_id[:128]
            invitation.tailscale_invite_url = tailscale_invite_url
            invitation.onboarding_url = onboarding_url
            self._audit(
                session,
                "network_invitation_created",
                actor=actor,
                subject=invitation.email,
            )
            session.commit()
            return invitation_dict(invitation)

    def mark_email(self, invitation_id: str, *, sent: bool, actor: str) -> None:
        with Session(self.engine) as session:
            invitation = session.get(HouseholdInvitation, invitation_id)
            if invitation is None:
                raise ValueError("Invitation not found")
            invitation.email_status = "sent" if sent else "draft_ready"
            invitation.email_sent_at = datetime.now(UTC) if sent else None
            self._audit(
                session,
                "invitation_email_sent" if sent else "invitation_email_draft_created",
                actor=actor,
                subject=invitation.email,
            )
            session.commit()

    def invitation(self, invitation_id: str) -> dict[str, object] | None:
        with Session(self.engine) as session:
            invitation = session.get(HouseholdInvitation, invitation_id)
            return invitation_dict(invitation) if invitation else None

    def cancel_invitation(self, invitation_id: str, *, actor: str) -> dict[str, object] | None:
        with Session(self.engine) as session:
            invitation = session.get(HouseholdInvitation, invitation_id)
            if invitation is None or invitation.status != "pending":
                return None
            invitation.status = "cancelled"
            invitation.cancelled_at = datetime.now(UTC)
            self._audit(
                session,
                "invitation_cancelled",
                actor=actor,
                subject=invitation.email,
            )
            session.commit()
            return invitation_dict(invitation)

    def observe_identity(
        self,
        login: str,
        display_name: str | None,
    ) -> dict[str, object]:
        login = normalize_login(login)
        display_name = normalize_name(display_name)
        now = datetime.now(UTC)
        with Session(self.engine) as session:
            owner = session.scalar(select(HouseholdOwner))
            if owner and owner.login == login:
                return {
                    "id": owner.id,
                    "login": owner.login,
                    "display_name": owner.display_name,
                    "role": "owner",
                    "status": "approved",
                    "invited_email": owner.login,
                    "email_match": True,
                }
            member = session.scalar(
                select(HouseholdMember).where(HouseholdMember.login == login)
            )
            if member is not None:
                member.last_seen_at = now
                if display_name:
                    member.display_name = display_name
                session.commit()
                result = member_dict(member)
                if member.status == "approved":
                    # Each open dashboard compares revisions independently. Reading
                    # a request on one phone must not consume it for other devices.
                    result["refresh_id"] = session.scalar(
                        select(AccessAudit.id)
                        .where(
                            AccessAudit.event == "dashboard_refresh_requested",
                            AccessAudit.subject == member.login,
                        )
                        .order_by(AccessAudit.created_at.desc())
                        .limit(1)
                    )
                return result
            invitations = list(
                session.scalars(
                    select(HouseholdInvitation)
                    .where(HouseholdInvitation.status == "pending")
                    .order_by(HouseholdInvitation.created_at.desc())
                )
            )
            active = [
                invite for invite in invitations if utc(invite.expires_at) >= now
            ]
            exact = next((invite for invite in active if invite.email == login), None)
            invitation = exact or (active[0] if len(active) == 1 else None)
            member = HouseholdMember(
                id=str(uuid4()),
                login=login,
                display_name=display_name,
                invited_email=invitation.email if invitation else None,
                role="viewer",
                status="pending",
                created_at=now,
                approved_at=None,
                revoked_at=None,
                last_seen_at=now,
            )
            session.add(member)
            self._audit(
                session,
                "access_requested",
                actor=login,
                subject=login,
                detail=(
                    f"invited_email={invitation.email}"
                    if invitation
                    else "no matching invitation"
                ),
            )
            session.commit()
            return member_dict(member)

    def identity(self, login: str) -> dict[str, object] | None:
        login = normalize_login(login)
        with Session(self.engine) as session:
            owner = session.scalar(select(HouseholdOwner))
            if owner and owner.login == login:
                return {
                    "id": owner.id,
                    "login": owner.login,
                    "display_name": owner.display_name,
                    "role": "owner",
                    "status": "approved",
                    "invited_email": owner.login,
                    "email_match": True,
                }
            member = session.scalar(
                select(HouseholdMember).where(HouseholdMember.login == login)
            )
            return member_dict(member) if member else None

    def observe_dashboard(
        self,
        login: str,
        client_id: str,
        device_label: str | None,
    ) -> dict[str, object]:
        login = normalize_login(login)
        client_id = client_id.strip()
        if not DEVICE_ID_PATTERN.fullmatch(client_id):
            raise ValueError("Invalid dashboard identifier")
        label = normalize_name(device_label) or "Remote browser"
        now = datetime.now(UTC)
        with Session(self.engine) as session:
            dashboard = session.scalar(
                select(RemoteDashboardSession).where(
                    RemoteDashboardSession.login == login,
                    RemoteDashboardSession.client_id == client_id,
                )
            )
            if dashboard is None:
                dashboard = RemoteDashboardSession(
                    id=str(uuid4()),
                    login=login,
                    client_id=client_id,
                    device_label=label,
                    first_seen_at=now,
                    last_seen_at=now,
                )
                session.add(dashboard)
            else:
                dashboard.device_label = label
                dashboard.last_seen_at = now
            session.flush()
            dashboards = list(
                session.scalars(
                    select(RemoteDashboardSession)
                    .where(RemoteDashboardSession.login == login)
                    .order_by(RemoteDashboardSession.last_seen_at.desc())
                )
            )
            for stale_dashboard in dashboards[20:]:
                session.delete(stale_dashboard)
            session.commit()
            return dashboard_dict(dashboard)

    def dashboard_sessions(self) -> list[dict[str, object]]:
        now = datetime.now(UTC)
        cutoff = now - timedelta(days=30)
        with Session(self.engine) as session:
            stale = list(
                session.scalars(
                    select(RemoteDashboardSession).where(
                        RemoteDashboardSession.last_seen_at < cutoff
                    )
                )
            )
            for dashboard in stale:
                session.delete(dashboard)
            owner = session.scalar(select(HouseholdOwner))
            members = {
                member.login: member
                for member in session.scalars(select(HouseholdMember))
            }
            dashboards = list(
                session.scalars(
                    select(RemoteDashboardSession)
                    .where(RemoteDashboardSession.last_seen_at >= cutoff)
                    .order_by(RemoteDashboardSession.last_seen_at.desc())
                )
            )
            if stale:
                session.commit()
            return [
                dashboard_dict(
                    dashboard,
                    display_name=(
                        owner.display_name
                        if owner and owner.login == dashboard.login
                        else (
                            members[dashboard.login].display_name
                            if dashboard.login in members
                            else None
                        )
                    ),
                    role=(
                        "owner"
                        if owner and owner.login == dashboard.login
                        else "viewer"
                    ),
                    active=now - utc(dashboard.last_seen_at) <= timedelta(minutes=5),
                )
                for dashboard in dashboards
            ]

    def decide(
        self,
        member_id: str,
        *,
        approve: bool,
        actor: str,
    ) -> bool:
        with Session(self.engine) as session:
            member = session.get(HouseholdMember, member_id)
            if member is None or member.status != "pending":
                return False
            now = datetime.now(UTC)
            member.status = "approved" if approve else "denied"
            member.approved_at = now if approve else None
            member.revoked_at = now if not approve else None
            if approve and member.invited_email:
                invitation = session.scalar(
                    select(HouseholdInvitation)
                    .where(
                        HouseholdInvitation.email == member.invited_email,
                        HouseholdInvitation.status == "pending",
                    )
                    .order_by(HouseholdInvitation.created_at.desc())
                )
                if invitation:
                    invitation.status = "accepted"
            self._audit(
                session,
                "access_approved" if approve else "access_denied",
                actor=actor,
                subject=member.login,
            )
            session.commit()
            return True

    def revoke(self, member_id: str, *, actor: str) -> bool:
        with Session(self.engine) as session:
            member = session.get(HouseholdMember, member_id)
            if member is None or member.status != "approved":
                return False
            member.status = "revoked"
            member.revoked_at = datetime.now(UTC)
            self._audit(
                session,
                "access_revoked",
                actor=actor,
                subject=member.login,
            )
            session.commit()
            return True

    def network_invite_for_member(self, member_id: str) -> str | None:
        with Session(self.engine) as session:
            member = session.get(HouseholdMember, member_id)
            if member is None or not member.invited_email:
                return None
            invitation = session.scalar(
                select(HouseholdInvitation)
                .where(
                    HouseholdInvitation.email == member.invited_email,
                    HouseholdInvitation.tailscale_invite_id.is_not(None),
                )
                .order_by(HouseholdInvitation.created_at.desc())
            )
            return invitation.tailscale_invite_id if invitation else None

    def pending(self) -> list[dict[str, object]]:
        with Session(self.engine) as session:
            members = list(
                session.scalars(
                    select(HouseholdMember)
                    .where(HouseholdMember.status == "pending")
                    .order_by(HouseholdMember.created_at)
                )
            )
            return [member_dict(member) for member in members]

    def approved_viewer(
        self, member_id: str, *, actor: str, refresh: bool = False
    ) -> str | None:
        with Session(self.engine) as session:
            member = session.get(HouseholdMember, member_id)
            if not member or member.status != "approved" or member.role != "viewer":
                return None
            login = member.login
            if refresh:
                self._audit(
                    session, "dashboard_refresh_requested", actor=actor, subject=login
                )
                session.commit()
            return login

    def members(self) -> list[dict[str, object]]:
        with Session(self.engine) as session:
            members = list(
                session.scalars(
                    select(HouseholdMember)
                    .where(HouseholdMember.status == "approved")
                    .order_by(HouseholdMember.created_at)
                )
            )
            return [member_dict(member) for member in members]

    def invitations(self) -> list[dict[str, object]]:
        now = datetime.now(UTC)
        with Session(self.engine) as session:
            invitations = list(
                session.scalars(
                    select(HouseholdInvitation)
                    .where(HouseholdInvitation.status == "pending")
                    .order_by(HouseholdInvitation.created_at.desc())
                )
            )
            changed = False
            for invitation in invitations:
                if utc(invitation.expires_at) < now:
                    invitation.status = "expired"
                    changed = True
            if changed:
                session.commit()
            return [
                invitation_dict(invitation)
                for invitation in invitations
                if invitation.status == "pending"
            ]

    def audit(self, limit: int = 100) -> list[dict[str, object]]:
        with Session(self.engine) as session:
            rows = list(
                session.scalars(
                    select(AccessAudit)
                    .order_by(AccessAudit.created_at.desc())
                    .limit(max(1, min(limit, 500)))
                )
            )
            return [
                {
                    "id": row.id,
                    "event": row.event,
                    "actor": row.actor,
                    "subject": row.subject,
                    "detail": row.detail,
                    "created_at": utc(row.created_at).isoformat(),
                }
                for row in rows
            ]


def owner_dict(owner: HouseholdOwner) -> dict[str, object]:
    return {
        "id": owner.id,
        "login": owner.login,
        "display_name": owner.display_name,
        "created_at": utc(owner.created_at).isoformat(),
    }


def invitation_dict(invitation: HouseholdInvitation) -> dict[str, object]:
    return {
        "id": invitation.id,
        "email": invitation.email,
        "display_name": invitation.display_name,
        "status": invitation.status,
        "network_status": (
            "invited" if invitation.tailscale_invite_id else "not_configured"
        ),
        "tailscale_invite_id": invitation.tailscale_invite_id,
        "onboarding_url": invitation.onboarding_url,
        "email_status": invitation.email_status or "not_sent",
        "email_sent_at": (
            utc(invitation.email_sent_at).isoformat()
            if invitation.email_sent_at
            else None
        ),
        "created_at": utc(invitation.created_at).isoformat(),
        "expires_at": utc(invitation.expires_at).isoformat(),
    }


def member_dict(member: HouseholdMember) -> dict[str, object]:
    return {
        "id": member.id,
        "login": member.login,
        "display_name": member.display_name,
        "invited_email": member.invited_email,
        "email_match": (
            member.invited_email is not None
            and member.invited_email.casefold() == member.login.casefold()
        ),
        "role": member.role,
        "status": member.status,
        "created_at": utc(member.created_at).isoformat(),
        "approved_at": utc(member.approved_at).isoformat() if member.approved_at else None,
        "revoked_at": utc(member.revoked_at).isoformat() if member.revoked_at else None,
        "last_seen_at": utc(member.last_seen_at).isoformat(),
    }


def dashboard_dict(
    dashboard: RemoteDashboardSession,
    *,
    display_name: str | None = None,
    role: str = "viewer",
    active: bool = True,
) -> dict[str, object]:
    return {
        "id": dashboard.id,
        "login": dashboard.login,
        "display_name": display_name,
        "device_label": dashboard.device_label,
        "role": role,
        "active": active,
        "first_seen_at": utc(dashboard.first_seen_at).isoformat(),
        "last_seen_at": utc(dashboard.last_seen_at).isoformat(),
    }
