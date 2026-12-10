from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str
    password: str = Field(..., max_length=72)


class UserOut(BaseModel):
    id: str
    email: str
    tenant_id: str
    role: str

    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut


class CreateUserRequest(BaseModel):
    email: str
    password: str = Field(..., min_length=8, max_length=72)
    role: str = Field("member", pattern="^(admin|member)$")