from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from sqlalchemy import Boolean, DateTime, Integer, String, create_engine, select, update
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


class Base(DeclarativeBase):
    pass


class PairingCode(Base):
    __tablename__ = "pairing_codes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0)


class AuthorizedClient(Base):
    __tablename__ = "authorized_clients"

    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    id: Mapped[str | None] = mapped_column(String(36), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PairingRequest(Base):
    __tablename__ = "pairing_requests"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    secret_digest: Mapped[str] = mapped_column(String(64))
    client_name: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def digest_secret(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def normalize_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


class PairingStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(f"sqlite:///{path}", connect_args={"timeout": 10})
        Base.metadata.create_all(self.engine)
        with self.engine.begin() as connection:
            code_columns = {
                row[1]
                for row in connection.exec_driver_sql(
                    "PRAGMA table_info(pairing_codes)"
                )
            }
            if "attempts" not in code_columns:
                connection.exec_driver_sql(
                    "ALTER TABLE pairing_codes ADD COLUMN attempts INTEGER DEFAULT 0"
                )
            client_columns = {
                row[1]
                for row in connection.exec_driver_sql(
                    "PRAGMA table_info(authorized_clients)"
                )
            }
            if "id" not in client_columns:
                connection.exec_driver_sql(
                    "ALTER TABLE authorized_clients ADD COLUMN id VARCHAR(36)"
                )
            if "revoked_at" not in client_columns:
                connection.exec_driver_sql(
                    "ALTER TABLE authorized_clients ADD COLUMN revoked_at DATETIME"
                )
            if "expires_at" not in client_columns:
                connection.exec_driver_sql(
                    "ALTER TABLE authorized_clients ADD COLUMN expires_at DATETIME"
                )
                connection.exec_driver_sql(
                    "UPDATE authorized_clients "
                    "SET expires_at = datetime(created_at, '+180 days') "
                    "WHERE expires_at IS NULL"
                )
            missing_ids = connection.exec_driver_sql(
                "SELECT digest FROM authorized_clients WHERE id IS NULL"
            ).fetchall()
            for (digest,) in missing_ids:
                connection.exec_driver_sql(
                    "UPDATE authorized_clients SET id = ? WHERE digest = ?",
                    (str(uuid4()), digest),
                )

    def create_code(self, lifetime_minutes: int = 10) -> tuple[str, datetime]:
        now = datetime.now(UTC)
        expires = now + timedelta(minutes=lifetime_minutes)
        code = f"{secrets.randbelow(1_000_000):06d}"
        with Session(self.engine) as session:
            for existing in session.scalars(
                select(PairingCode).where(PairingCode.used.is_(False))
            ):
                existing.used = True
            session.add(
                PairingCode(
                    digest=digest_secret(code),
                    expires_at=expires,
                    used=False,
                )
            )
            session.commit()
        return code, expires

    def request_access(
        self,
        code: str,
        client_name: str,
        lifetime_minutes: int = 10,
    ) -> tuple[str, str, datetime] | None:
        now = datetime.now(UTC)
        with Session(self.engine) as session:
            active = list(
                session.scalars(
                    select(PairingCode).where(PairingCode.used.is_(False))
                )
            )
            pairing = next(
                (
                    item
                    for item in active
                    if item.digest == digest_secret(code)
                    and normalize_utc(item.expires_at) >= now
                ),
                None,
            )
            if pairing is None:
                for item in active:
                    item.attempts += 1
                    if item.attempts >= 8 or normalize_utc(item.expires_at) < now:
                        item.used = True
                session.commit()
                return None
            if pairing.attempts >= 8:
                pairing.used = True
                session.commit()
                return None
            pairing.used = True
            request_id = str(uuid4())
            request_secret = secrets.token_urlsafe(32)
            expires_at = now + timedelta(minutes=lifetime_minutes)
            session.add(
                PairingRequest(
                    id=request_id,
                    secret_digest=digest_secret(request_secret),
                    client_name=client_name,
                    status="pending",
                    created_at=now,
                    expires_at=expires_at,
                )
            )
            session.commit()
            return request_id, request_secret, expires_at

    def request_status(
        self,
        request_id: str,
        request_secret: str,
    ) -> dict[str, str] | None:
        now = datetime.now(UTC)
        with Session(self.engine) as session:
            pairing_request = session.get(PairingRequest, request_id)
            if pairing_request is None or not hmac.compare_digest(
                pairing_request.secret_digest,
                digest_secret(request_secret),
            ):
                return None
            if (
                pairing_request.status in {"pending", "approved"}
                and normalize_utc(pairing_request.expires_at) < now
            ):
                pairing_request.status = "expired"
                session.commit()
            if pairing_request.status == "approved":
                claimed_request_id = session.scalar(
                    update(PairingRequest)
                    .where(
                        PairingRequest.id == request_id,
                        PairingRequest.status == "approved",
                    )
                    .values(status="claimed")
                    .returning(PairingRequest.id)
                )
                if claimed_request_id is None:
                    session.rollback()
                    return {"status": "claimed"}
                token = secrets.token_urlsafe(32)
                session.add(
                    AuthorizedClient(
                        id=str(uuid4()),
                        digest=digest_secret(token),
                        name=pairing_request.client_name,
                        created_at=now,
                        expires_at=now + timedelta(days=180),
                        last_used_at=None,
                        revoked_at=None,
                    )
                )
                session.commit()
                return {"status": "approved", "access_token": token}
            return {"status": pairing_request.status}

    def requests(self) -> list[dict[str, str]]:
        now = datetime.now(UTC)
        with Session(self.engine) as session:
            requests = list(
                session.scalars(
                    select(PairingRequest)
                    .where(PairingRequest.status == "pending")
                    .order_by(PairingRequest.created_at)
                )
            )
            changed = False
            for request in requests:
                if normalize_utc(request.expires_at) < now:
                    request.status = "expired"
                    changed = True
            if changed:
                session.commit()
            active = [
                request
                for request in requests
                if request.status == "pending"
            ]
        return [
            {
                "id": request.id,
                "client_name": request.client_name,
                "status": request.status,
                "created_at": normalize_utc(request.created_at).isoformat(),
                "expires_at": normalize_utc(request.expires_at).isoformat(),
            }
            for request in active
        ]

    def decide(self, request_id: str, *, approve: bool) -> bool:
        now = datetime.now(UTC)
        with Session(self.engine) as session:
            request = session.get(PairingRequest, request_id)
            if (
                request is None
                or request.status != "pending"
                or normalize_utc(request.expires_at) < now
            ):
                if request is not None and normalize_utc(request.expires_at) < now:
                    request.status = "expired"
                    session.commit()
                return False
            request.status = "approved" if approve else "denied"
            session.commit()
            return True

    def authorize(self, token: str) -> bool:
        with Session(self.engine) as session:
            client = session.get(AuthorizedClient, digest_secret(token))
            if (
                client is None
                or client.revoked_at is not None
                or (
                    client.expires_at is not None
                    and normalize_utc(client.expires_at) < datetime.now(UTC)
                )
            ):
                return False
            now = datetime.now(UTC)
            if (
                client.last_used_at is None
                or now - normalize_utc(client.last_used_at) >= timedelta(minutes=5)
            ):
                client.last_used_at = now
                session.commit()
            return True

    def clients(self) -> list[dict[str, str | None]]:
        now = datetime.now(UTC)
        with Session(self.engine) as session:
            clients = list(
                session.scalars(
                    select(AuthorizedClient)
                    .where(AuthorizedClient.revoked_at.is_(None))
                    .order_by(AuthorizedClient.created_at)
                )
            )
            clients = [
                client
                for client in clients
                if client.expires_at is None or normalize_utc(client.expires_at) >= now
            ]
        return [
            {
                "id": client.id,
                "name": client.name,
                "created_at": normalize_utc(client.created_at).isoformat(),
                "expires_at": (
                    normalize_utc(client.expires_at).isoformat()
                    if client.expires_at
                    else None
                ),
                "last_used_at": (
                    normalize_utc(client.last_used_at).isoformat()
                    if client.last_used_at
                    else None
                ),
            }
            for client in clients
        ]

    def revoke(self, client_id: str) -> bool:
        with Session(self.engine) as session:
            client = session.scalar(
                select(AuthorizedClient).where(AuthorizedClient.id == client_id)
            )
            if client is None or client.revoked_at is not None:
                return False
            client.revoked_at = datetime.now(UTC)
            session.commit()
            return True
