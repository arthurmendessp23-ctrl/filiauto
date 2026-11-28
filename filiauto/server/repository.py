"""Tenant membership and revocable sessions in emulator-backed Firestore."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import re
import secrets
import time

from google.api_core.client_options import ClientOptions
from google.auth.credentials import AnonymousCredentials
from google.cloud import firestore

from .config import PROFILES


SESSION_SECONDS = 4 * 60 * 60
TENANT_ROLES = {"owner", "operator", "reader"}


class AccessDenied(Exception):
    pass


class RateLimited(Exception):
    pass


def now():
    return datetime.now(timezone.utc)


def key(value):
    return sha256(value.encode()).hexdigest()


@dataclass(frozen=True)
class TenantContext:
    tenant_id: str
    uid: str
    role: str
    display_name: str
    can_rename: bool


class Repository:
    def __init__(self, profile):
        if profile.name=='production':
            from .production import firestore_client
            self.db=firestore_client(profile);return
        if profile.name not in PROFILES or profile.project != PROFILES[profile.name].project:
            raise RuntimeError("O repositório exige um perfil de emulador Filiauto.")
        self.db = firestore.Client(
            project=profile.project, credentials=AnonymousCredentials(),
            client_options=ClientOptions(api_endpoint=profile.firestore_host),
        )
        # Firestore.Client selects plaintext gRPC only when its emulator variable is present.
        if self.db._emulator_host != profile.firestore_host:
            raise RuntimeError("O cliente Firestore não está conectado ao emulador selecionado.")

    def provision(self, account, acquisition=None, profile=None):
        uid = account["localId"]
        user = self.db.collection("users").document(uid)
        tenant = self.db.collection("tenants").document(key(uid))
        membership = tenant.collection("members").document(uid)
        index = user.collection("memberships").document(tenant.id)

        @firestore.transactional
        def create(transaction):
            existing=user.get(transaction=transaction)
            if existing.exists:
                # Fill legacy sandbox metadata only from the Auth account, never
                # from profile input. This grants no membership or privileges.
                if not existing.to_dict().get('email'):
                    transaction.update(user,{'email':account['email']})
                return
            transaction.create(user, {"createdAt": firestore.SERVER_TIMESTAMP, "schemaVersion": 1,**(profile or {}),'email':account['email']})
            transaction.create(tenant, {
                "displayName": "Minha operação", "status": "active",
                "schemaVersion": 1, "createdAt": firestore.SERVER_TIMESTAMP, "welcomeEligible": True,
                **({'billingManaged':True,'acquisition':acquisition} if acquisition is not None else {}),
                **({'freeEligible':True} if acquisition and acquisition.get('free_fallback') else {}),
            })
            transaction.create(membership, {"role": "owner", "active": True})
            transaction.create(index, {"tenantId": tenant.id})

        create(self.db.transaction())

    def limit_auth(self, address, action):
        window = int(time.time()) // 60
        ref = self.db.collection("rateLimits").document(key(f"{address}:{action}:{window}"))

        @firestore.transactional
        def reserve(transaction):
            data = ref.get(transaction=transaction).to_dict() or {}
            if data.get("count", 0) >= 20:
                raise RateLimited
            transaction.set(ref, {
                "count": data.get("count", 0) + 1,
                "expiresAt": now() + timedelta(minutes=2),
            })

        reserve(self.db.transaction())

    def open_session(self, account):
        token = secrets.token_urlsafe(32)
        self.db.collection("sessions").document(key(token)).create({
            "uid": account["localId"], "email": account["email"],
            "expiresAt": now() + timedelta(seconds=SESSION_SECONDS),
            "authVersion": str(account.get("passwordUpdatedAt", account.get("validSince", ""))),
        })
        return token

    def session_ref(self, token):
        if not re.fullmatch(r"[\w-]{43}", token or "", re.ASCII):
            raise AccessDenied
        return self.db.collection("sessions").document(key(token))

    def session(self, token):
        data = self.session_ref(token).get().to_dict()
        if not data or data["expiresAt"] <= now():
            raise AccessDenied
        return data

    def close_session(self, token):
        if token:
            self.session_ref(token).delete()

    def tenant_context(self, uid, tenant_id, transaction=None):
        if not re.fullmatch(r"[a-f0-9]{64}", tenant_id):
            raise AccessDenied
        tenant = self.db.collection("tenants").document(tenant_id)
        member = tenant.collection("members").document(uid).get(transaction=transaction).to_dict()
        role = (member or {}).get("role")
        if role not in TENANT_ROLES or member.get("active") is not True:
            raise AccessDenied
        workspace = tenant.get(transaction=transaction).to_dict()
        if not workspace or workspace.get("status") != "active":
            raise AccessDenied
        override = tenant.collection("entitlements").document("workspaceRename").get(
            transaction=transaction
        ).to_dict()
        enabled = not override or override["expiresAt"] <= now() or override["enabled"] is True
        return TenantContext(tenant_id, uid, role, workspace["displayName"], role == "owner" and enabled)

    def list_tenants(self, uid):
        index = self.db.collection("users").document(uid).collection("memberships")
        result = []
        for link in index.limit(100).stream():
            try:
                result.append(self.tenant_context(uid, link.id))
            except AccessDenied:
                continue
        return result

    def rename(self, uid, tenant_id, display_name):
        @firestore.transactional
        def update(transaction):
            scope = self.tenant_context(uid, tenant_id, transaction)
            if not scope.can_rename:
                raise AccessDenied
            tenant = self.db.collection("tenants").document(scope.tenant_id)
            transaction.update(tenant, {"displayName": display_name})
            transaction.create(tenant.collection("audit").document(), {
                "actor": scope.uid, "action": "workspace.rename", "at": firestore.SERVER_TIMESTAMP,
            })

        update(self.db.transaction())
