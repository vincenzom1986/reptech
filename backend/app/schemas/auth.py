from pydantic import BaseModel, EmailStr


class RegisterRequest(BaseModel):
    email: str
    password: str
    org_name: str = ""


class VerifyRequest(BaseModel):
    token: str


class LoginRequest(BaseModel):
    email: str
    password: str
    notice_version: str | None = None   # versione del banner accettata (se l'accettazione è richiesta)


class PasswordResetRequestRequest(BaseModel):
    email: str


class PasswordResetConfirmRequest(BaseModel):
    token: str
    new_password: str


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str
