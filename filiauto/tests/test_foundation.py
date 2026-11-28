"""Integration tests. Only the development emulator is accepted."""
import os
import unittest
from uuid import uuid4
from unittest.mock import patch
from datetime import timedelta

import httpx
from fastapi.testclient import TestClient

from server.app import create_app
from server.config import load_profile, PROFILES
from server.identity import Identity
from server.repository import AccessDenied, RateLimited, Repository, key, now


class FoundationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = load_profile()
        if cls.profile.name != "development":
            raise RuntimeError("Use o perfil development.")
        os.environ["FIRESTORE_EMULATOR_HOST"] = cls.profile.firestore_host
        cls.repo = Repository(cls.profile)
        cls.identity = Identity(cls.profile)
        cls.client = TestClient(create_app(), base_url="http://127.0.0.1:8769")
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls.identity.client.close()
        cls.repo.db.close()

    def setUp(self):
        self.client.cookies.clear()
        self.password = "Senha para teste local"
        self.email = uuid4().hex + "@example.test"
        self.a = self.create_account(self.email)
        self.b = self.create_account(uuid4().hex + "@example.test")
        self.repo.provision(self.a)
        self.repo.provision(self.b)
        self.ta = key(self.a["localId"])
        self.tb = key(self.b["localId"])

    def create_account(self, email, verified=True):
        account = self.identity.call("signUp", {
            "email": email, "password": self.password, "returnSecureToken": True,
        })
        if verified:
            response = httpx.post(
                self.profile.auth_base + "/accounts:update",
                params={"key": "emulator"},
                headers={"Authorization": "Bearer owner"},
                json={"localId": account["localId"], "emailVerified": True},
                trust_env=False,
            )
            response.raise_for_status()
        return self.identity.lookup(account["idToken"])

    def login(self):
        response = self.client.post("/api/v1/auth/login", headers={"Origin": "http://127.0.0.1:8769"},
                                    json={"email": self.email, "password": self.password})
        self.assertEqual(response.status_code, 200, response.text)
        return response

    def test_verified_login_and_revocable_cookie(self):
        response = self.login()
        self.assertIn("HttpOnly", response.headers["set-cookie"])
        self.assertIn("SameSite=strict", response.headers["set-cookie"])
        self.assertEqual(self.client.get("/api/v1/me").json()["workspaces"][0]["tenant_id"], self.ta)
        token = self.client.cookies.get("filiauto_session")
        self.client.post("/api/v1/auth/logout", headers={"Origin": "http://127.0.0.1:8769"}, json={})
        self.client.cookies.set("filiauto_session", token)
        self.assertEqual(self.client.get("/api/v1/me").status_code, 401)

    def test_unverified_identity_cannot_open_session(self):
        email = uuid4().hex + "@example.test"
        self.create_account(email, verified=False)
        response = self.client.post("/api/v1/auth/login", headers={"Origin": "http://127.0.0.1:8769"},
                                    json={"email": email, "password": self.password})
        self.assertEqual(response.status_code, 403)
        self.assertNotIn("filiauto_session", response.cookies)

    def test_cross_tenant_read_write_and_direct_repository_denied(self):
        self.login()
        path = "/api/v1/workspaces/" + self.tb
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.patch(path, headers={"Origin": "http://127.0.0.1:8769"},
                         json={"display_name": "Intrusão"}).status_code, 404)
        with self.assertRaises(AccessDenied):
            self.repo.tenant_context(self.a["localId"], self.tb)
        self.assertEqual(self.repo.tenant_context(self.b["localId"], self.tb).display_name, "Minha operação")

    def test_rename_is_persistent_and_audited(self):
        self.login()
        response = self.client.patch("/api/v1/workspaces/" + self.ta,
            headers={"Origin": "http://127.0.0.1:8769"}, json={"display_name": "Operação teste"})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(self.repo.tenant_context(self.a["localId"], self.ta).display_name, "Operação teste")
        self.assertEqual(len(list(self.repo.db.collection("tenants").document(self.ta).collection("audit").stream())), 1)

    def test_role_revocation_suspension_and_expiring_override(self):
        tenant = self.repo.db.collection("tenants").document(self.ta)
        member = tenant.collection("members").document(self.a["localId"])
        member.update({"role": "reader"})
        with self.assertRaises(AccessDenied):
            self.repo.rename(self.a["localId"], self.ta, "Proibido")
        member.update({"role": "owner"})
        override = tenant.collection("entitlements").document("workspaceRename")
        override.set({"enabled": False, "expiresAt": now() + timedelta(minutes=5)})
        with self.assertRaises(AccessDenied):
            self.repo.rename(self.a["localId"], self.ta, "Proibido")
        override.update({"expiresAt": now() - timedelta(seconds=1)})
        self.repo.rename(self.a["localId"], self.ta, "Permitido")
        tenant.update({"status": "suspended"})
        with self.assertRaises(AccessDenied):
            self.repo.tenant_context(self.a["localId"], self.ta)
        tenant.update({"status": "active"})
        member.update({"active": False})
        with self.assertRaises(AccessDenied):
            self.repo.tenant_context(self.a["localId"], self.ta)

    def test_csrf_host_validation_and_secret_redaction(self):
        self.login()
        self.assertEqual(self.client.patch("/api/v1/workspaces/" + self.ta,
            json={"display_name": "Sem origin"}).status_code, 403)
        self.assertEqual(self.client.get("/api/v1/me", headers={"Host": "evil.test"}).status_code, 400)
        response = self.client.post("/api/v1/auth/login", headers={"Origin": "http://127.0.0.1:8769"},
                                    json={"email": "invalid", "password": self.password, "secret": "do-not-echo"})
        self.assertEqual(response.status_code, 422)
        self.assertNotIn(self.password, response.text)
        self.assertNotIn("do-not-echo", response.text)

    def test_provision_idempotent_and_demo_without_account(self):
        self.repo.provision(self.a)
        self.assertEqual(len(self.repo.list_tenants(self.a["localId"])), 1)
        self.assertEqual(self.client.get("/api/v1/me").status_code, 401)
        self.assertEqual(self.client.get("/demo").status_code, 200)

    def test_production_profile_and_conflicting_emulator_rejected(self):
        with patch.dict(os.environ, {"FILIAUTO_ENV": "production"}):
            with self.assertRaises(RuntimeError):
                create_app()
        with patch.dict(os.environ, {"FIRESTORE_EMULATOR_HOST": "example.com:443"}):
            with self.assertRaises(RuntimeError):
                create_app()

    def test_persistent_auth_rate_limit(self):
        address = uuid4().hex
        for _ in range(20):
            self.repo.limit_auth(address, "login")
        with self.assertRaises(RateLimited):
            self.repo.limit_auth(address, "login")

    def test_registration_verification_and_recovery(self):
        email = uuid4().hex + "@example.test"
        headers = {"Origin": "http://127.0.0.1:8769"}
        response = self.client.post("/api/v1/auth/register", headers=headers,
                                    json={"email": email, "password": self.password, "display_name":"Pessoa de teste", "password_confirmation":self.password, "terms_accepted":True})
        self.assertEqual(response.status_code, 201, response.text)
        codes_url = (
            "http://" + self.profile.auth_host + "/emulator/v1/projects/"
            + self.profile.project + "/oobCodes"
        )
        codes = httpx.get(codes_url, trust_env=False).json()["oobCodes"]
        code = next(row for row in codes if row["email"] == email and row["requestType"] == "VERIFY_EMAIL")
        self.identity.call("update", {"oobCode": code["oobCode"]})
        response = self.client.post("/api/v1/auth/login", headers=headers,
                                    json={"email": email, "password": self.password})
        self.assertEqual(response.status_code, 200, response.text)
        response = self.client.post("/api/v1/auth/recover", headers=headers, json={"email": email})
        self.assertEqual(response.status_code, 202)
        codes = httpx.get(codes_url, trust_env=False).json()["oobCodes"]
        code = next(row for row in codes if row["email"] == email and row["requestType"] == "PASSWORD_RESET")
        self.identity.call("resetPassword", {"oobCode": code["oobCode"], "newPassword": "Nova senha de teste"})
        self.assertTrue(self.identity.sign_in(email, "Nova senha de teste")["emailVerified"])
