from pydantic import BaseModel, Field


class LoginCredentialsRequest(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)
    remember_me: bool = False


class RegisterCredentialsRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    nombre: str = Field(..., min_length=2, max_length=100)
    password: str = Field(..., min_length=6, max_length=128)
    remember_me: bool = True


class AryveCredentialsRequest(BaseModel):
    aryve_user: str = Field(..., min_length=2, max_length=120)
    aryve_password: str = Field(..., min_length=1, max_length=128)


class SessionResponse(BaseModel):
    uid: str
    username: str
    nombre: str
    rol: str
    access_token: str
    aryve_user: str = ""
    has_aryve_credentials: bool = False
