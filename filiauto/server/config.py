"""Explicit, separate local and container sandbox profiles."""
from dataclasses import dataclass, replace
import os
import re
from pathlib import Path
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Profile:
    name: str
    project: str
    auth_port: int
    firestore_port: int
    web_port: int
    host: str = "127.0.0.1"

    @property
    def firestore_host(self):
        return f"{self.host}:{self.firestore_port}"

    @property
    def auth_host(self):
        return f"{self.host}:{self.auth_port}"

    @property
    def auth_base(self):
        return f"http://{self.auth_host}/identitytoolkit.googleapis.com/v1"


PROFILES = {
    "development": Profile("development", "demo-filiauto-development", 19099, 18089, 8769),
    "staging": Profile("staging", "demo-filiauto-staging", 29099, 28089, 8770),
}


def load_profile():
    name = os.getenv("FILIAUTO_ENV", "development")
    if name=='production':
        from .production import require_homologation,ProductionSpec
        require_homologation()
        return ProductionSpec.environment()
    if name not in PROFILES:
        raise RuntimeError("Produção requer provisionamento e autorização próprios. Use development ou staging.")
    selected = PROFILES[name]
    if os.getenv("FILIAUTO_CONTAINER") == "1":
        selected = replace(selected, host="emulators", auth_port=19099, firestore_port=18089)
    for key, expected in {
        "GOOGLE_CLOUD_PROJECT": selected.project,
        "GCLOUD_PROJECT": selected.project,
        "FIRESTORE_EMULATOR_HOST": selected.firestore_host,
        "FIREBASE_AUTH_EMULATOR_HOST": selected.auth_host,
    }.items():
        if key in os.environ and os.environ[key] != expected:
            raise RuntimeError(f"{key} não corresponde ao perfil Filiauto.")
    return selected


def load_origin(profile):
    if profile.name=='production':
        from .production import require_homologation
        require_homologation();profile.validate();return profile.origin
    origin = os.getenv("FILIAUTO_ORIGIN", f"http://127.0.0.1:{profile.web_port}")
    parsed = urlsplit(origin)
    if not re.fullmatch(r"https?://127\.0\.0\.1:\d{1,5}", origin) or not parsed.port:
        raise RuntimeError("FILIAUTO_ORIGIN deve usar HTTP(S) em 127.0.0.1 com porta explícita.")
    return origin


def data_directory():
    return Path(os.getenv("FILIAUTO_DATA", str(Path(__file__).resolve().parents[1] / ".firebase" / "app")))
