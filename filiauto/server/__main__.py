import uvicorn
import os

from .app import create_app
from .config import load_profile


if __name__ == "__main__":
    profile = load_profile()
    bind = os.getenv("FILIAUTO_BIND", "127.0.0.1")
    if bind not in {"127.0.0.1", "0.0.0.0"}:
        raise RuntimeError("FILIAUTO_BIND deve usar loopback ou a interface do contêiner.")
    uvicorn.run(create_app(), host=bind, port=profile.web_port, proxy_headers=False)
