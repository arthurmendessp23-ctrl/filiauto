"""Same-origin Filiauto API and application shell."""
from contextlib import asynccontextmanager
from dataclasses import asdict
from .repository import now
import os
from math import ceil
from pathlib import Path
import re
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from google.api_core.exceptions import GoogleAPICallError, RetryError
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from .config import load_origin, load_profile
from .identity import AuthenticationError, AuthUnavailable, Identity, VerificationRequired
from .repository import AccessDenied, RateLimited, Repository, SESSION_SECONDS
from .platform import Platform
from .operations import Operations
from .routes import install
from .shopee import RequestWait


COOKIE = "filiauto_session"
BUILD = Path(__file__).resolve().parents[1] / "web" / "dist"
API = "/api/v1"
Email = Annotated[str, StringConstraints(
    strip_whitespace=True, min_length=3, max_length=254,
    pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$",
)]


class EmailInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: Email


class Credentials(EmailInput):
    password: str = Field(min_length=1, max_length=128)


class Registration(Credentials):
    password: str = Field(min_length=10, max_length=128)
    plan_id: str | None = Field(default=None,pattern=r'^[a-f0-9]{32}$')
    interval: Annotated[str, StringConstraints(pattern='^(monthly|annual)$')] = 'monthly'
    display_name: str = Field(min_length=2,max_length=80)
    password_confirmation: str = Field(min_length=1,max_length=128)
    terms_accepted: bool


class WorkspaceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]


def create_app():
    profile = load_profile()
    origin = load_origin(profile)

    @asynccontextmanager
    async def lifespan(app):
        if profile.name!='production':os.environ.setdefault("FIRESTORE_EMULATOR_HOST", profile.firestore_host)
        repository = Platform(profile)
        from .sandbox_seed import seed
        if profile.name in {'development','staging'}:seed(repository)
        if profile.name in {'development','staging'}:
            from .product_policy import seed as seed_product
            seed_product(repository)
        from .identity import create_identity
        identity = create_identity(profile)
        app.state.repository = repository
        app.state.identity = identity
        app.state.operations = Operations(repository)
        try:
            yield
        finally:
            identity.close()
            repository.db.close()

    app = FastAPI(title="Filiauto", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)

    @app.middleware("http")
    async def browser_boundary(request, call_next):
        if request.headers.get("host") != urlsplit(origin).netloc:
            return JSONResponse({"detail": "Endereço local inválido."}, status_code=400)
        signed_simulation = request.method=='POST' and re.fullmatch(r'/api/v1/webhooks/simulation/[a-f0-9]{32}',request.url.path)
        signed_payment = request.method=='POST' and request.url.path=='/api/v1/webhooks/payments/simulation'
        if request.method not in {"GET", "HEAD", "OPTIONS"} and request.headers.get("origin") != origin and not (signed_simulation or signed_payment):
            return JSONResponse({"detail": "Abra o painel neste mesmo endereço."}, status_code=403)
        if request.method in {"POST", "PATCH", "PUT"}:
            length = request.headers.get("content-length", "")
            large_csv=bool(re.fullmatch(r'/api/v1/workspaces/[a-f0-9]{64}/(?:imports/upload|migration/preview)',request.url.path))
            limit = 5*1024*1024 if large_csv else (5_000_000 if request.url.path.endswith("/media") else 16384)
            if not re.fullmatch(r"\d{1,8}", length) or int(length) > limit:
                return JSONResponse({"detail": "Conteúdo acima do limite permitido."}, status_code=413)
            if len(await request.body()) > limit:
                return JSONResponse({"detail": "Conteúdo acima do limite permitido."}, status_code=413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; object-src 'none'; base-uri 'none'; "
            "frame-ancestors 'none'; form-action 'self'"
        )
        if not request.url.path.startswith("/assets/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_failed(_request, _error):
        return JSONResponse({"detail": "Confira os campos informados."}, status_code=422)

    @app.exception_handler(GoogleAPICallError)
    @app.exception_handler(RetryError)
    @app.exception_handler(AuthUnavailable)
    async def emulator_unavailable(_request, _error):
        return JSONResponse({"detail": "Inicie os emuladores deste ambiente e tente novamente."}, status_code=503)

    @app.exception_handler(AccessDenied)
    async def scope_denied(_request, _error):
        return JSONResponse({"detail": "Área indisponível para esta conta."}, status_code=404)

    @app.exception_handler(ValueError)
    async def bad_input(_request, error):
        return JSONResponse({"detail": str(error)}, status_code=400)

    @app.exception_handler(RequestWait)
    async def shopee_wait(_request, error):
        seconds=max(1,ceil((error.retry_at-now()).total_seconds()))
        return JSONResponse({"detail":str(error),"code":error.code,"retry_at":error.retry_at.isoformat(),
                             "evidence":error.evidence},status_code=429,headers={"Retry-After":str(seconds)})

    @app.exception_handler(RateLimited)
    async def too_many_requests(_request, _error):
        return JSONResponse({"detail": "Muitas tentativas. Aguarde um minuto."},
                            status_code=429, headers={"Retry-After": "60"})

    @app.exception_handler(AuthenticationError)
    async def auth_failed(_request, error):
        if isinstance(error, VerificationRequired):
            return JSONResponse({"detail": "Confirme o e-mail antes de entrar."}, status_code=403)
        return JSONResponse({"detail": "Confira o e-mail e a senha ou recupere o acesso."}, status_code=401)

    def current_session(request: Request):
        try:
            session = app.state.repository.session(request.cookies.get(COOKIE))
            account = app.state.identity.account(session["uid"])
            version = str(account.get("passwordUpdatedAt", account.get("validSince", "")))
            if account.get("disabled") or not account.get("emailVerified") or session.get("authVersion") != version:
                raise AccessDenied
            return session
        except AccessDenied:
            raise HTTPException(401, "Entre para acessar sua operação.") from None

    @app.get(f"{API}/health")
    def health():
        return {"status": "running", "environment": profile.name, "sandbox": True}
    @app.get('/robots.txt',include_in_schema=False)
    def robots():return Response('User-agent: *\nDisallow: /\n',media_type='text/plain')

    def auth_limit(request: Request):
        app.state.repository.limit_auth(request.client.host, request.url.path)

    @app.post(f"{API}/auth/register", status_code=201, dependencies=[Depends(auth_limit)])
    def register(data: Registration):
        if not data.terms_accepted or data.password!=data.password_confirmation:raise ValueError('Confirme a senha e o aceite dos termos e privacidade do sandbox.')
        from .commercial import Commercial
        choice=Commercial(app.state.repository).selection(data.plan_id,data.interval)
        account=app.state.identity.register(data.email, data.password)
        app.state.repository.provision(account,acquisition=choice,profile={'displayName':data.display_name.strip(),'legalAcceptance':{'version':'sandbox-v2-preliminary','acceptedAt':now()}})
        return {"status": "verification_sent"}

    @app.post(f"{API}/auth/verify", status_code=202, dependencies=[Depends(auth_limit)])
    def verify(data: Credentials):
        app.state.identity.send_verification(data.email, data.password)
        return {"status": "verification_requested"}

    @app.post(f"{API}/auth/recover", status_code=202, dependencies=[Depends(auth_limit)])
    def recover(data: EmailInput):
        app.state.identity.recover(data.email)
        return {"status": "recovery_requested"}

    @app.post(f"{API}/auth/login", dependencies=[Depends(auth_limit)])
    def login(data: Credentials, request: Request, response: Response):
        account = app.state.identity.sign_in(data.email, data.password)
        repository = app.state.repository
        repository.provision(account,acquisition={'plan_id':None,'interval':'monthly','version':None})
        try:
            repository.close_session(request.cookies.get(COOKIE))
        except AccessDenied:
            pass
        token = repository.open_session(account)
        response.set_cookie(
            COOKIE, token, max_age=SESSION_SECONDS, httponly=True,
            secure=origin.startswith("https://"), samesite="strict",
        )
        return {"email": account["email"]}

    @app.post(f"{API}/auth/logout")
    def logout(request: Request, response: Response):
        try:
            app.state.repository.close_session(request.cookies.get(COOKIE))
        except AccessDenied:
            pass
        response.delete_cookie(COOKIE, httponly=True, samesite="strict", secure=origin.startswith("https://"))
        return {"status": "signed_out"}

    @app.get(f"{API}/me")
    def me(session=Depends(current_session)):
        return {
            "email": session["email"],
            "workspaces": [asdict(context) for context in app.state.repository.list_tenants(session["uid"])],
        }

    @app.get(f"{API}/workspaces/{{tenant_id}}")
    def workspace(tenant_id: str, session=Depends(current_session)):
        return asdict(app.state.repository.tenant_context(session["uid"], tenant_id))

    @app.patch(f"{API}/workspaces/{{tenant_id}}")
    def rename(tenant_id: str, data: WorkspaceInput, session=Depends(current_session)):
        app.state.repository.rename(session["uid"], tenant_id, data.display_name)
        return asdict(app.state.repository.tenant_context(session["uid"], tenant_id))

    install(app, current_session)
    from .studio import install as install_studio
    install_studio(app,current_session)
    from .operational_logs import install as install_operational_logs
    install_operational_logs(app,current_session)
    from .account import install as install_account
    install_account(app,current_session)
    from .groups import install as install_groups
    install_groups(app,current_session)
    from .pending_offers import install as install_pending
    install_pending(app,current_session)
    from .link_ingestion import install as install_links
    install_links(app,current_session)
    from .presentation import install as install_presentation
    install_presentation(app, current_session)
    from .scout import install as install_scout
    install_scout(app,current_session)
    from .destinations import install as install_destinations
    install_destinations(app,current_session)
    from .distribution import install as install_distribution
    install_distribution(app,current_session)
    from .private_bot import install as install_private_bot
    install_private_bot(app,current_session)
    from .whatsapp_cloud import install as install_cloud
    install_cloud(app,current_session)
    from .web_whatsapp import install as install_web_whatsapp
    install_web_whatsapp(app,current_session)
    from .demo_operating import install as install_demo
    install_demo(app)
    from .automations import install as install_automations
    install_automations(app,current_session)
    from .calendar import install as install_calendar
    install_calendar(app,current_session)
    from .templates import install as install_templates
    install_templates(app,current_session)
    from .message_preferences import install as install_message_preferences
    install_message_preferences(app,current_session)
    from .welcome import install as install_welcome
    install_welcome(app,current_session)
    from .imports import install as install_imports
    install_imports(app,current_session)
    from .results import install as install_results
    install_results(app,current_session)
    from .notifications import install as install_notifications
    install_notifications(app,current_session)
    from .support import install as install_support
    install_support(app,current_session)
    from .billing import install as install_billing
    install_billing(app,current_session)
    from .migration import install as install_migration
    install_migration(app,current_session)
    from .onboarding import install as install_onboarding
    install_onboarding(app,current_session)
    from .cockpit import install as install_cockpit
    install_cockpit(app,current_session)
    from .commercial import install as install_commercial
    install_commercial(app,current_session)
    from .overview import install as install_overview
    install_overview(app,current_session)
    from .offer_lab import install as install_offer_lab
    install_offer_lab(app,current_session)
    from .ai_center import install as install_ai_center
    install_ai_center(app,current_session)
    app.mount("/assets", StaticFiles(directory=BUILD / "assets", check_dir=False), name="assets")

    @app.get("/", include_in_schema=False)
    @app.get("/demo", include_in_schema=False)
    @app.get('/entrar',include_in_schema=False)
    @app.get('/cadastro',include_in_schema=False)
    @app.get('/planos',include_in_schema=False)
    @app.get('/conta/{path:path}',include_in_schema=False)
    @app.get('/app',include_in_schema=False)
    @app.get('/admin',include_in_schema=False)
    @app.get('/privacidade',include_in_schema=False)
    @app.get('/termos',include_in_schema=False)
    @app.get('/manutencao',include_in_schema=False)
    def index():
        if not (BUILD / "index.html").is_file():
            raise HTTPException(503, "Compile filiauto/web com npm run build.")
        return FileResponse(BUILD / "index.html")

    return app
