from typing import Literal

from pydantic import BaseModel


class InvitationCreate(BaseModel):
    email: str
    role: Literal["member", "admin"] = "member"


class MemberPatch(BaseModel):
    role: Literal["member", "admin", "owner"]


class AcceptInvite(BaseModel):
    token: str
    name: str
    password: str
