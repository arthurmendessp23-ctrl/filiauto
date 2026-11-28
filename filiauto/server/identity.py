"""Authentication through the Firebase Authentication emulator."""
import httpx


class AuthenticationError(Exception):
    pass


class VerificationRequired(AuthenticationError):
    pass


class AuthUnavailable(Exception):
    pass


class Identity:
    def __init__(self, profile):
        self.client = httpx.Client(base_url=profile.auth_base, timeout=5, trust_env=False)
    def close(self):self.client.close()

    def call(self, action, payload):
        try:
            response = self.client.post(f"/accounts:{action}", params={"key": "emulator"}, json=payload)
        except httpx.RequestError as error:
            raise AuthUnavailable from error
        if response.status_code >= 500:
            raise AuthUnavailable
        if response.is_error:
            raise AuthenticationError
        return response.json()

    def register(self, email, password):
        account = self.call("signUp", {"email": email, "password": password, "returnSecureToken": True})
        self.call("sendOobCode", {"requestType": "VERIFY_EMAIL", "idToken": account["idToken"]})
        return account

    def send_verification(self, email, password):
        token = self.password_token(email, password)
        account = self.lookup(token)
        if not account.get("emailVerified"):
            self.call("sendOobCode", {"requestType": "VERIFY_EMAIL", "idToken": token})

    def recover(self, email):
        try:
            self.call("sendOobCode", {"requestType": "PASSWORD_RESET", "email": email})
        except AuthenticationError:
            # The public response is identical for known and unknown addresses.
            pass

    def password_token(self, email, password):
        value = self.call("signInWithPassword", {"email": email, "password": password, "returnSecureToken": True})
        if "idToken" not in value:
            raise AuthenticationError
        return value["idToken"]

    def lookup(self, token):
        users = self.call("lookup", {"idToken": token}).get("users", [])
        if len(users) != 1:
            raise AuthenticationError
        return users[0]

    def sign_in(self, email, password):
        account = self.lookup(self.password_token(email, password))
        if not account.get("emailVerified") or account.get("disabled"):
            raise VerificationRequired
        return account

    def account(self, uid):
        try:
            response = self.client.post("/accounts:lookup", params={"key": "emulator"},
                headers={"Authorization": "Bearer owner"}, json={"localId": [uid]})
            response.raise_for_status()
            users = response.json().get("users", [])
            if len(users) != 1:
                raise AuthenticationError
            return users[0]
        except httpx.HTTPError as error:
            raise AuthUnavailable from error

def create_identity(profile):
    if profile.name=='production':
        from .production import FirebaseIdentity,require_homologation
        require_homologation()
        import os
        return FirebaseIdentity(profile,os.environ['FILIAUTO_FIREBASE_WEB_API_KEY'])
    return Identity(profile)
