"""Authenticated encryption with a per-environment key stored outside the database."""
import base64
import os
from tempfile import NamedTemporaryFile

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from .config import data_directory


class Vault:
    def __init__(self):
        directory = data_directory()
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / "encryption.key"
        if not path.exists():
            with NamedTemporaryFile(dir=directory, delete=False) as output:
                temporary = output.name
                os.chmod(temporary, 0o600)
                output.write(AESGCM.generate_key(bit_length=256))
            try:
                os.link(temporary, path)
            except FileExistsError:
                pass
            finally:
                os.unlink(temporary)
        self.aes = AESGCM(path.read_bytes())

    def encrypt(self, purpose, value):
        nonce = os.urandom(12)
        return base64.b64encode(nonce + self.aes.encrypt(nonce, value.encode(), purpose.encode())).decode()

    def decrypt(self, purpose, value):
        payload = base64.b64decode(value)
        return self.aes.decrypt(payload[:12], payload[12:], purpose.encode()).decode()
