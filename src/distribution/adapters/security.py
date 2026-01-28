import secrets
from datetime import datetime, timedelta, timezone

import bcrypt
from jose import JWTError, jwt


class InvalidCredentials(Exception):
    pass


class BcryptHasher:
    def hash(self, raw: str) -> str:
        return bcrypt.hashpw(raw.encode(), bcrypt.gensalt()).decode()

    def verify(self, raw: str, hashed: str) -> bool:
        return bcrypt.checkpw(raw.encode(), hashed.encode())


class ApiKeyGenerator:
    def generate(self) -> str:
        return secrets.token_urlsafe(32)


class JWTIssuer:
    def __init__(self, secret: str, algorithm: str, expiry_minutes: int):
        self._secret = secret
        self._algorithm = algorithm
        self._expiry_minutes = expiry_minutes

    def issue(self, subject: str) -> str:
        exp = datetime.now(timezone.utc) + timedelta(minutes=self._expiry_minutes)
        return jwt.encode({"sub": subject, "exp": exp}, self._secret, algorithm=self._algorithm)

    def decode(self, token: str) -> str:
        try:
            payload = jwt.decode(token, self._secret, algorithms=[self._algorithm])
            return payload["sub"]
        except JWTError:
            raise InvalidCredentials("Invalid or expired token")


# ── Fakes for unit tests ──────────────────────────────────────────────────────


class FakeHasher:
    def hash(self, raw: str) -> str:
        return f"hashed:{raw}"

    def verify(self, raw: str, hashed: str) -> bool:
        return hashed == f"hashed:{raw}"


class FakeApiKeyGenerator:
    def __init__(self):
        self._counter = 0

    def generate(self) -> str:
        self._counter += 1
        return f"test-api-key-{self._counter}"


class FakeTokenIssuer:
    def issue(self, subject: str) -> str:
        return f"token:{subject}"

    def decode(self, token: str) -> str:
        if not token.startswith("token:"):
            raise InvalidCredentials("Invalid token")
        return token[len("token:"):]
