from pydantic import BaseModel


class InvitationCreate(BaseModel):
    email: str
    role: str = "member"


class MemberPatch(BaseModel):
    role: str


class AcceptInvite(BaseModel):
    token: str
    name: str
    password: str
