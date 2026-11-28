"""Authenticated application and platform HTTP commands."""
from dataclasses import asdict
import secrets

from fastapi import Depends, HTTPException, Request, Query
from fastapi.responses import FileResponse

from . import models
from .repository import AccessDenied, key, now
from .operations import identifier


def install(app, current_session):
    def platform():
        return app.state.repository

    def operations():
        return app.state.operations

    def admin(session=Depends(current_session)):
        platform().require_admin(session)
        return session

    @app.get("/api/v1/platform/status")
    def platform_status(session=Depends(current_session)):
        repo = platform()
        owner = repo.is_owner(session["uid"])
        bootstrap = repo.control.document("bootstrap").get().to_dict() or {}
        eligible = (bootstrap.get("expiresAt", now()) > now()
                    and bootstrap.get("emailHash") == key(session["email"].lower()))
        return {"owner": owner, "mfa_required": owner and session.get("mfaUntil", now()) <= now(),
                "bootstrap_available": eligible and not repo.owner_ref.get().exists}

    @app.post("/api/v1/platform/enroll")
    def enroll(data: models.Claim, request: Request, session=Depends(current_session)):
        platform().limit_auth(session["uid"], "owner.enroll")
        return platform().enroll(session, data.token)

    @app.post("/api/v1/platform/claim")
    def claim(data: models.ConfirmClaim, request: Request, session=Depends(current_session)):
        platform().limit_auth(session["uid"], "owner.claim")
        platform().complete_enrollment(session, data.token, data.code, request.cookies.get("filiauto_session"))
        return {"status": "mfa_enrolled"}

    @app.post("/api/v1/platform/mfa")
    def mfa(data: models.MfaCode, request: Request, session=Depends(current_session)):
        platform().limit_auth(session["uid"], "owner.mfa")
        platform().verify_mfa(session, request.cookies.get("filiauto_session"), data.code)
        return {"status": "verified"}

    @app.get("/api/v1/platform/clients")
    def clients(session=Depends(admin)):
        return platform().clients()

    @app.post("/api/v1/platform/clients")
    def new_client(data: models.NewClient, session=Depends(admin)):
        token = platform().create_client(session["uid"], data)
        return {"url": "/?invite=" + token}

    @app.patch("/api/v1/platform/clients/{tid}")
    def change_client(tid: str, data: models.ClientChange, session=Depends(admin)):
        platform().update_client(session["uid"], tid, data)
        return {"status": "updated"}

    @app.post("/api/v1/platform/clients/{tid}/revoke")
    def revoke_tenant(tid: str, data: models.Reason, session=Depends(admin)):
        tenant = platform().db.collection("tenants").document(tid)
        if not tenant.get().exists:
            raise AccessDenied
        for member in tenant.collection("members").stream():
            platform().revoke(member.id)
        platform().audit(session["uid"], "client.sessions.revoked", tid, data.reason)
        return {"status": "revoked"}

    @app.get("/api/v1/platform/plans")
    def plans(session=Depends(admin)):
        from .platform import effective_plan_limits
        plans = []
        for row in platform().db.collection("plans").limit(100).stream():
            data = row.to_dict()
            plans.append({"id": row.id, **data, "limits": effective_plan_limits(data)})
        return plans

    @app.post("/api/v1/platform/plans")
    def create_plan(data: models.Plan, session=Depends(admin)):
        plan_id = secrets.token_hex(16)
        platform().save_plan(session["uid"], plan_id, data)
        return {"id": plan_id}

    @app.put("/api/v1/platform/plans/{plan_id}")
    def edit_plan(plan_id: str, data: models.Plan, session=Depends(admin)):
        platform().save_plan(session["uid"], identifier(plan_id), data)
        return {"id": plan_id}

    @app.get("/api/v1/platform/audit")
    def audit(session=Depends(admin)):
        return [row.to_dict() for row in platform().db.collection("platformAudit").order_by("at", direction="DESCENDING").limit(50).stream()]

    @app.get("/api/v1/workspaces/{tid}/policy")
    def policy(tid: str, session=Depends(current_session)):
        platform().require(session["uid"], tid)
        return platform().features(tid)

    @app.get("/api/v1/workspaces/{tid}/members")
    def members(tid: str, session=Depends(current_session)):
        return platform().members(session["uid"], tid)

    @app.patch("/api/v1/workspaces/{tid}/members/{uid}")
    def role(tid: str, uid: str, data: models.RoleChange, session=Depends(current_session)):
        platform().change_role(session["uid"], tid, uid, data)
        return {"status": "updated"}

    @app.post("/api/v1/workspaces/{tid}/members/{uid}/revoke")
    def revoke_member(tid: str, uid: str, session=Depends(current_session)):
        platform().require(session["uid"], tid, owner=True)
        member_ref = platform().db.collection("tenants").document(tid).collection("members").document(uid)
        member = member_ref.get()
        if not member.exists:
            raise AccessDenied
        if member.to_dict().get("role") == "owner":
            raise AccessDenied
        member_ref.update({"active": False})
        platform().audit(session["uid"], "member.access.revoked", tid + "/" + uid)
        return {"status": "access_revoked"}

    @app.post("/api/v1/workspaces/{tid}/invites")
    def invite(tid: str, data: models.Invite, session=Depends(current_session)):
        token = platform().invite(session["uid"], tid, data)
        return {"url": "/?invite=" + token}

    @app.post("/api/v1/invites/accept")
    def accept(data: models.Claim, session=Depends(current_session)):
        platform().accept_invite(session, data.token)
        return {"status": "accepted"}

    @app.post("/api/v1/auth/revoke")
    def revoke_sessions(session=Depends(current_session)):
        platform().revoke(session["uid"])
        return {"status": "revoked"}

    @app.get("/api/v1/workspaces/{tid}/integrations")
    def integrations(tid: str, session=Depends(current_session)):
        return operations().integrations(session["uid"], tid)

    @app.put("/api/v1/workspaces/{tid}/integrations")
    def save_integration(tid: str, data: models.Integration, session=Depends(current_session)):
        operations().save_integration(session["uid"], tid, data)
        return {"status": "saved"}

    @app.delete("/api/v1/workspaces/{tid}/integrations/{provider}")
    def remove_integration(tid: str, provider: str, session=Depends(current_session)):
        operations().delete_integration(session["uid"], tid, provider)
        return {"status": "removed"}

    @app.post("/api/v1/workspaces/{tid}/lookup")
    def lookup(tid: str, data: models.ProductLookup, session=Depends(current_session)):
        return operations().lookup(session["uid"], tid, data.url)

    @app.post("/api/v1/workspaces/{tid}/media")
    async def upload(tid: str, request: Request, session=Depends(current_session)):
        data = await request.body()
        return {"id": operations().upload(session["uid"], tid, data)}

    @app.get("/api/v1/workspaces/{tid}/media/{media_id}")
    def media(tid: str, media_id: str, session=Depends(current_session)):
        path = operations().file(session["uid"], tid, media_id)
        return FileResponse(path, media_type="image/png")

    @app.get("/api/v1/workspaces/{tid}/offers")
    def offers(tid: str, size:int=Query(100,ge=1,le=100),session=Depends(current_session)):
        return operations().list_drafts(session["uid"], tid,size)

    @app.post("/api/v1/workspaces/{tid}/offers")
    def draft(tid: str, data: models.Draft, session=Depends(current_session)):
        return operations().save_draft(session["uid"], tid, data)

    @app.put("/api/v1/workspaces/{tid}/offers/{draft_id}")
    def update_draft(tid: str, draft_id: str, data: models.Draft, session=Depends(current_session)):
        return operations().save_draft(session["uid"], tid, data, draft_id)

    @app.put("/api/v1/workspaces/{tid}/offers/{draft_id}/favorite")
    def favorite(tid: str, draft_id: str, data: dict[str, bool], session=Depends(current_session)):
        if set(data) != {"enabled"}:
            raise ValueError("Escolha o estado do favorito.")
        operations().favorite(session["uid"], tid, draft_id, data["enabled"])
        return {"status": "saved"}

    @app.post("/api/v1/workspaces/{tid}/offers/{draft_id}/art")
    def generate_art(tid: str, draft_id: str, data: models.ArtRequest, session=Depends(current_session)):
        return {"id": operations().queue_art(session["uid"], tid, draft_id, data)}

    @app.get("/api/v1/workspaces/{tid}/jobs/{job_id}")
    def job(tid: str, job_id: str, session=Depends(current_session)):
        platform().require(session["uid"], tid, "arts")
        job = platform().db.collection("jobs").document(identifier(job_id)).get().to_dict()
        if not job or job["tenantId"] != tid or job["actor"] != session["uid"]:
            raise AccessDenied
        return {key: job[key] for key in ("state", "error", "mediaId") if key in job}

    @app.post("/api/v1/workspaces/{tid}/jobs/{job_id}/cancel")
    def cancel_job(tid: str, job_id: str, session=Depends(current_session)):
        return {"state": operations().cancel_art(session["uid"], tid, job_id)}

    @app.get("/api/v1/workspaces/{tid}/history")
    def history(tid: str, session=Depends(current_session)):
        platform().require(session["uid"], tid)
        return [row.to_dict() for row in platform().db.collection("tenants").document(tid).collection("audit")
                .order_by("at", direction="DESCENDING").limit(50).stream()]
