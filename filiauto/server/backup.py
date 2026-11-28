"""Local sandbox backup/restore, including encrypted secrets, media and encryption key."""
import argparse
from datetime import datetime, timezone
import json
from io import BytesIO
from pathlib import Path
import re
import shutil
import tarfile
from tempfile import TemporaryDirectory

import httpx

from .config import load_profile


def validate_manifest(manifest, profile):
    if manifest != {"version": 1, "project": profile.project, "environment": profile.name}:
        raise RuntimeError("O backup não pertence a este ambiente Filiauto ou tem formato incompatível.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["backup", "restore"])
    parser.add_argument("name")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", args.name):
        parser.error("Use letras, números, hífen ou sublinhado no nome.")
    profile = load_profile()
    root = Path("/backups")
    root.mkdir(exist_ok=True)
    archive = root / (args.name + ".tar.gz")
    if args.command == "backup":
        if archive.exists():
            raise RuntimeError("Escolha um nome de backup novo.")
        response = httpx.post("http://emulators:14400/_admin/export",
            json={"path": "/state/backup-source"}, timeout=90, trust_env=False)
        response.raise_for_status()
        metadata = Path("/state/backup-source/firebase-export-metadata.json")
        if not metadata.exists():
            raise RuntimeError("Export do banco incompleto.")
        if not Path("/data/app/encryption.key").exists():
            raise RuntimeError("A chave do ambiente está ausente.")
        temporary = archive.with_suffix(".partial")
        with tarfile.open(temporary, "w:gz") as target:
            value = json.dumps({"version": 1, "project": profile.project, "environment": profile.name}).encode()
            info = tarfile.TarInfo("manifest.json")
            info.size, info.mode = len(value), 0o600
            target.addfile(info, BytesIO(value))
            target.add("/state/backup-source", arcname="snapshot")
            target.add("/data/app", arcname="app")
        temporary.chmod(0o600)
        temporary.replace(archive)
        print("Backup criado. Trate o arquivo como sensível, pois inclui a chave de recuperação.")
    else:
        try:
            httpx.get("http://emulators:14400", timeout=1, trust_env=False)
        except httpx.RequestError:
            pass
        else:
            raise RuntimeError("Pare os serviços do Filiauto antes da restauração.")
        with TemporaryDirectory(dir=root, prefix="restore-") as directory:
            staging = Path(directory)
            with tarfile.open(archive, "r:gz") as source:
                for member in source.getmembers():
                    if member.name.split("/")[0] not in {"snapshot", "app", "manifest.json"} or member.issym() or member.islnk():
                        raise RuntimeError("Arquivo de backup inválido.")
                    if member.name.startswith("/") or ".." in Path(member.name).parts:
                        raise RuntimeError("Caminho inválido no backup.")
                source.extractall(staging, filter="data")
            validate_manifest(json.loads((staging / "manifest.json").read_text()), profile)
            metadata = json.loads((staging / "snapshot/firebase-export-metadata.json").read_text())
            if "auth" not in metadata or "firestore" not in metadata or not (staging / "app/encryption.key").exists():
                raise RuntimeError("Backup incompleto.")
            stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
            for name, target in (("snapshot", Path("/state/snapshot")), ("app", Path("/data/app"))):
                if target.exists():
                    target.rename(target.with_name(target.name + ".before-restore-" + stamp))
                shutil.copytree(staging / name, target)
            print("Backup restaurado. O estado anterior permanece guardado nos volumes.")


if __name__ == "__main__":
    main()
