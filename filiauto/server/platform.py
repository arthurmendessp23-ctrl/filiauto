"""Platform owner, tenant administration, membership and effective permissions."""
from datetime import timedelta
import secrets
import time

from google.cloud import firestore
import pyotp

from .repository import AccessDenied, Repository, key, now
from .vault import Vault

FEATURES = {"offers", "arts", "integrations", "team", "ai", "scout", "destinations", "distribution", "private_bot", "automations", "calendar", "templates", "imports", "reports"}
LIMITS = {"drafts", "members", "arts_per_day", "ai_requests_day", "ai_tokens_day", "storage_mb", "scout_profiles", "scout_requests_day", "destinations", "distribution_requests_day", "channel_connections", "private_contacts", "private_requests_day", "private_events_day", "automations", "automation_runs_day", "calendar_reminders_day", "templates"}
LIMITS.update({'imports','import_rows'})
FEATURES.update({'notifications','support'})
FEATURES.update({'migration','onboarding'})
FEATURES.update({'scout_automatic','custom_messages','reports_advanced'})
LIMITS.add('support_tickets_day')
LIMITS.add('migration_items')
LIMITS.add('arts_per_month')


def effective_plan_limits(plan):
    limits = dict(plan.get("limits", {}))
    if plan.get("seed") == "definitive-v1" and plan.get("version") == 1:
        # Published sandbox defaults are not a commercial Garimpo allowance.
        limits.pop("scout_requests_day", None)
    return limits


def totp_counter(secret, code, after=-1):
    """Allow one clock step of skew, while never accepting a consumed code."""
    current = int(time.time()) // 30
    for counter in (current, current - 1, current + 1):
        if counter > after and secrets.compare_digest(code, pyotp.TOTP(secret).at(counter * 30)):
            return counter
    raise AccessDenied


class Platform(Repository):
    def __init__(self, profile):
        super().__init__(profile)
        self.profile = profile
        self.vault = Vault()
        self.control = self.db.collection("platform")
        self.owner_ref = self.control.document("owner")

    def actor_active(self,uid):
        """Background work/webhooks have no browser session to validate Auth for them."""
        from .identity import create_identity,AuthenticationError,AuthUnavailable
        identity=create_identity(self.profile)
        try:
            account=identity.account(uid)
            if account.get('disabled') or not account.get('emailVerified'):raise AccessDenied
        except (AuthenticationError,AuthUnavailable):raise AccessDenied from None
        finally:identity.close()

    def audit(self, actor, action, target, reason=""):
        self.db.collection("platformAudit").document().create({
            "actor": actor, "action": action, "target": target, "reason": reason, "at": now(),
        })

    def bootstrap(self, email):
        token = secrets.token_urlsafe(32)
        ref = self.control.document("bootstrap")

        @firestore.transactional
        def issue(tx):
            if self.owner_ref.get(transaction=tx).exists:
                raise AccessDenied
            recipient=self.control.document('bootstrapRecipient').get(transaction=tx).to_dict()
            if recipient and recipient['emailHash']!=key(email.strip().lower()):raise AccessDenied
            tx.set(ref, {"emailHash": key(email.strip().lower()), "tokenHash": key(token),
                         "expiresAt": now() + timedelta(minutes=15)})

        issue(self.db.transaction())
        return token

    def check_claim(self, session, token, tx=None):
        if self.owner_ref.get(transaction=tx).exists:
            raise AccessDenied
        data = self.control.document("bootstrap").get(transaction=tx).to_dict()
        if not data or data["expiresAt"] <= now():
            raise AccessDenied
        if not secrets.compare_digest(data["tokenHash"], key(token)):
            raise AccessDenied
        if not secrets.compare_digest(data["emailHash"], key(session["email"].lower())):
            raise AccessDenied

    def enroll(self, session, token):
        self.check_claim(session, token)
        secret = pyotp.random_base32()
        self.db.collection("mfaEnrollment").document(session["uid"]).set({
            "secret": self.vault.encrypt("mfa:" + session["uid"], secret),
            "expiresAt": now() + timedelta(minutes=10),
        })
        return {"secret": secret, "uri": pyotp.TOTP(secret).provisioning_uri(session["email"], issuer_name="Filiauto teste")}

    def complete_enrollment(self, session, token, code, session_token):
        ref = self.db.collection("mfaEnrollment").document(session["uid"])

        @firestore.transactional
        def claim(tx):
            self.check_claim(session, token, tx)
            draft = ref.get(transaction=tx).to_dict()
            if not draft or draft["expiresAt"] <= now():
                raise AccessDenied
            secret = self.vault.decrypt("mfa:" + session["uid"], draft["secret"])
            counter = totp_counter(secret, code)
            tx.create(self.owner_ref, {
                "uid": session["uid"], "secret": draft["secret"],
                "lastCounter": counter, "createdAt": now(),
            })
            tx.delete(ref)
            tx.delete(self.control.document("bootstrap"))
            tx.update(self.session_ref(session_token), {"mfaUntil": now() + timedelta(minutes=15)})

        claim(self.db.transaction())
        self.audit(session["uid"], "owner.bootstrap", "platform")

    def is_owner(self, uid):
        data = self.owner_ref.get().to_dict() or {}
        return data.get("uid") == uid

    def verify_mfa(self, session, token, code):
        ref = self.session_ref(token)

        @firestore.transactional
        def verify(tx):
            data = self.owner_ref.get(transaction=tx).to_dict() or {}
            if data.get("uid") != session["uid"]:
                raise AccessDenied
            secret = self.vault.decrypt("mfa:" + session["uid"], data["secret"])
            counter = totp_counter(secret, code, data.get("lastCounter", -1))
            tx.update(self.owner_ref, {"lastCounter": counter})
            tx.update(ref, {"mfaUntil": now() + timedelta(minutes=15)})

        verify(self.db.transaction())

    def require_admin(self, session):
        if not self.is_owner(session["uid"]) or session.get("mfaUntil", now()) <= now():
            raise AccessDenied

    def features(self, tenant_id, tx=None):
        tenant = self.db.collection("tenants").document(tenant_id).get(transaction=tx).to_dict() or {}
        plan = {}
        if tenant.get("planId"):
            plan = self.db.collection("plans").document(tenant["planId"]).get(transaction=tx).to_dict() or {}
        billing_allowed=True
        if tenant.get('billingManaged'):
            from .billing import effective
            subscription=self.db.collection('tenants').document(tenant_id).collection('billing').document('subscription').get(transaction=tx).to_dict() or {}
            billing_allowed,plan=effective(subscription,now())
            if not billing_allowed:
                from .product_policy import free_plan
                fallback=free_plan(self,tenant,subscription,tx)
                if fallback:billing_allowed=True;plan=fallback
        override=tenant.get('billingOverride') or {}
        if override.get('until') and override['until']>now():billing_allowed=override['status']=='active'
        features = {name: True for name in FEATURES}
        features.update(plan.get("features", {}))
        overrides_active = not tenant.get("overrideEndsAt") or tenant["overrideEndsAt"] > now()
        if overrides_active:
            features.update(tenant.get("features", {}))
        limits = {**effective_plan_limits(plan), **(tenant.get("limits", {}) if overrides_active else {})}
        if not billing_allowed or (not tenant.get('billingManaged') and tenant.get("trialEndsAt") and tenant["trialEndsAt"] <= now() and not (override.get('until') and override['until']>now() and override['status']=='active')):
            features = {name: False for name in FEATURES}
            # Regularization support is not a paid operational entitlement.
            features['support']=True
        return {"features": features, "limits": limits, "trial_ends_at": tenant.get("trialEndsAt")}

    def require(self, uid, tenant_id, feature=None, write=False, owner=False, tx=None):
        scope = self.tenant_context(uid, tenant_id, tx)
        if owner and scope.role != "owner":
            raise AccessDenied
        if write and scope.role not in {"owner", "operator"}:
            raise AccessDenied
        if feature and not self.features(tenant_id, tx)["features"].get(feature, False):
            raise AccessDenied
        return scope

    def validate_policy(self, data):
        if set(data.features) - FEATURES or set(data.limits) - LIMITS or any(v < 1 or v > 100000 for v in data.limits.values()):
            raise ValueError("Confira funcionalidades e limites.")

    def clients(self):
        return [{"id": row.id, **row.to_dict()} for row in self.db.collection("tenants").limit(200).stream()]

    def update_client(self, actor, tenant_id, data):
        self.validate_policy(data)
        tenant = self.db.collection("tenants").document(tenant_id)
        values = {"status": data.status, "features": data.features, "limits": data.limits,
                  "planId": data.plan_id}
        for field, days in (("trialEndsAt", data.trial_days), ("overrideEndsAt", data.override_days)):
            if days is not None:
                values[field] = now() + timedelta(days=days) if days else None
        @firestore.transactional
        def update(tx):
            current = tenant.get(transaction=tx).to_dict()
            if not current:
                raise AccessDenied
            subref=tenant.collection('billing').document('subscription')
            subscription=subref.get(transaction=tx).to_dict() if current.get('billingManaged') else None
            if data.plan_id:
                plan = self.db.collection("plans").document(data.plan_id).get(transaction=tx).to_dict()
                if not plan or (not plan.get("active") and current.get("planId") != data.plan_id):
                    raise ValueError("Selecione um plano disponível.")
            tx.update(tenant, values)
            if subscription and data.trial_days is not None and not subscription.get('period_end'):
                subscription.update({'trial_end':now()+timedelta(days=data.trial_days) if data.trial_days else None,
                    'trial_used':True,'status':'trialing' if data.trial_days else 'expired','revision':subscription.get('revision',0)+1})
                tx.set(subref,subscription)
                from .billing import Billing
                Billing(self).schedule(tx,tenant_id,subscription)
            tx.create(self.db.collection("platformAudit").document(), {
                "actor": actor, "action": "client.update", "target": tenant_id,
                "reason": data.reason, "at": now(),
            })
        update(self.db.transaction())

    def expire_transient(self):
        # Bounded sweeps keep the economical emulator volumes from accumulating expired secrets.
        for name in ("sessions", "rateLimits", "invites", "mfaEnrollment"):
            rows = self.db.collection(name).where(filter=firestore.FieldFilter("expiresAt", "<=", now())).limit(100).stream()
            batch = self.db.batch()
            count = 0
            for row in rows:
                batch.delete(row.reference)
                count += 1
            if count:
                batch.commit()
        # Discovery cache is reconstructible and never retained as product history.
        batch=self.db.batch();count=0
        for collection in ('scoutCache','scoutNicheHints','privateInbound','privateConversations'):
            for row in self.db.collection_group(collection).where(filter=firestore.FieldFilter('expiresAt','<=',now())).limit(30).stream():
                if row.to_dict().get('leaseUntil',now())>now():continue
                batch.delete(row.reference);count+=1
        if count:batch.commit()

    def save_plan(self, actor, plan_id, data):
        self.validate_policy(data)
        ref = self.db.collection("plans").document(plan_id)

        @firestore.transactional
        def save(tx):
            old = ref.get(transaction=tx).to_dict() or {}
            version = old.get("version", 0) + 1
            value = {**data.model_dump(), "version": version, "updatedAt": now()}
            tx.set(ref, value)
            tx.create(ref.collection("versions").document(str(version)), value)

        save(self.db.transaction())
        from .commercial import invalidate_catalogue
        invalidate_catalogue()
        self.audit(actor, "plan.save", plan_id)

    def create_client(self, actor, data):
        token = secrets.token_urlsafe(32)
        tenant_id = secrets.token_hex(32)
        batch = self.db.batch()
        batch.create(self.db.collection("tenants").document(tenant_id), {
            "displayName": data.name, "status": "active", "schemaVersion": 1, "createdAt": now(),
        })
        batch.create(self.db.collection("invites").document(key(token)), {
            "tenantId": tenant_id, "emailHash": key(data.email.lower()), "role": "owner",
            "expiresAt": now() + timedelta(days=3), "createdBy": actor, "issuedByPlatform": True,
        })
        batch.commit()
        self.audit(actor, "client.invited", tenant_id)
        return token

    def revoke(self, uid):
        for row in self.db.collection("sessions").where(filter=firestore.FieldFilter("uid", "==", uid)).stream():
            row.reference.delete()

    def members(self, uid, tenant_id):
        self.require(uid, tenant_id, owner=True)
        tenant = self.db.collection("tenants").document(tenant_id)
        return [{"uid": row.id, **row.to_dict()} for row in tenant.collection("members").stream()]

    def invite(self, uid, tenant_id, data):
        self.require(uid, tenant_id, "team", owner=True)
        token = secrets.token_urlsafe(32)
        self.db.collection("invites").document(key(token)).create({
            "tenantId": tenant_id, "emailHash": key(data.email.lower()), "role": data.role,
            "expiresAt": now() + timedelta(days=3), "createdBy": uid,
        })
        return token

    def accept_invite(self, session, token):
        ref = self.db.collection("invites").document(key(token))

        @firestore.transactional
        def accept(tx):
            invitation = ref.get(transaction=tx).to_dict()
            if not invitation or invitation["expiresAt"] <= now() or invitation["emailHash"] != key(session["email"].lower()):
                raise AccessDenied
            tenant_id = invitation["tenantId"]
            tenant = self.db.collection("tenants").document(tenant_id)
            if invitation.get("issuedByPlatform"):
                owner = self.owner_ref.get(transaction=tx).to_dict() or {}
                state = tenant.get(transaction=tx).to_dict() or {}
                if owner.get("uid") != invitation["createdBy"] or state.get("status") != "active":
                    raise AccessDenied
            else:
                self.require(invitation["createdBy"], tenant_id, "team", owner=True, tx=tx)
            limit = self.features(tenant_id, tx)["limits"].get("members", 100)
            members = list(tenant.collection("members").stream(transaction=tx))
            if invitation.get("issuedByPlatform") and any(row.to_dict().get("role") == "owner" for row in members):
                raise AccessDenied
            member = tenant.collection("members").document(session["uid"])
            if any(row.id == session["uid"] and row.to_dict().get("role") == "owner" for row in members):
                raise AccessDenied
            if sum(row.to_dict().get("active") is True and row.id != session["uid"] for row in members) >= limit:
                raise ValueError("Limite de membros atingido.")
            tx.set(member, {"role": invitation["role"], "active": True, "email": session["email"]})
            tx.set(self.db.collection("users").document(session["uid"]).collection("memberships").document(tenant_id),
                   {"tenantId": tenant_id})
            tx.delete(ref)

        accept(self.db.transaction())

    def change_role(self, uid, tenant_id, member_id, data):
        members = self.db.collection("tenants").document(tenant_id).collection("members")
        ref = members.document(member_id)
        @firestore.transactional
        def change(tx):
            self.require(uid, tenant_id, "team" if data.active else None, owner=True, tx=tx)
            member = ref.get(transaction=tx).to_dict()
            if not member or member["role"] == "owner":
                raise AccessDenied
            limit = self.features(tenant_id, tx)["limits"].get("members", 100)
            active = sum(row.to_dict().get("active") is True and row.id != member_id for row in members.stream(transaction=tx))
            if data.active and active >= limit:
                raise ValueError("Limite de membros ativos atingido.")
            tx.update(ref, data.model_dump())
            tx.create(self.db.collection("platformAudit").document(), {
                "actor": uid, "action": "member.update", "target": tenant_id + "/" + member_id, "at": now(),
            })
        change(self.db.transaction())
