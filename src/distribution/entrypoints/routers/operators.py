from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, EmailStr

from distribution.domain import commands
from distribution.service_layer import handlers
from distribution.entrypoints.dependencies import get_bus, require_admin, require_jwt

router = APIRouter(prefix="/operators", tags=["operators"])


class RegisterRequest(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: str = "staff"


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class LoginResponse(BaseModel):
    token: str


@router.post("", status_code=status.HTTP_201_CREATED)
async def register_operator(body: RegisterRequest, bus=Depends(get_bus), admin=Depends(require_admin)):
    try:
        results = await bus.handle(commands.RegisterOperator(body.name, body.email, body.password, body.role))
    except handlers.DuplicateEmail:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    op = results[0]
    return {"id": str(op.id), "name": op.name, "email": op.email, "role": op.role}


@router.post("/login", response_model=LoginResponse)
async def login(body: LoginRequest, bus=Depends(get_bus)):
    try:
        results = await bus.handle(commands.AuthenticateOperator(body.email, body.password))
    except handlers.InvalidCredentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    return LoginResponse(token=results[0])


@router.get("/me")
async def get_profile(operator=Depends(require_jwt)):
    return {"id": str(operator.id), "name": operator.name, "email": operator.email, "role": operator.role}
