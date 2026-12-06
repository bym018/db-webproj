from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from fastapi.encoders import jsonable_encoder
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field, PositiveInt, StringConstraints, field_validator

from ..services import platform as service
from . import schemas

router = APIRouter(prefix="/api")
bearer = HTTPBearer(auto_error=False)
Name = Annotated[str,StringConstraints(strip_whitespace=True,min_length=1,max_length=64)]


class Credentials(BaseModel):
    username: Name
    password: str = Field(min_length=1,max_length=128)


class Registration(Credentials):
    password: str = Field(min_length=6,max_length=128)


class PileRequest(BaseModel):
    pile_id: PositiveInt


class Start(PileRequest):
    reservation_id: PositiveInt | None = None


class Fault(PileRequest):
    description: Annotated[str,StringConstraints(strip_whitespace=True,min_length=1,max_length=500)]


class Simulation(BaseModel):
    mock_end_time: datetime
    mock_start_time: datetime | None = None

    @field_validator("mock_start_time","mock_end_time")
    @classmethod
    def business_time(cls,value):
        if value is not None:
            if value.tzinfo:
                value=value.astimezone(service.local_zone).replace(tzinfo=None)
            return value.replace(microsecond=0)


class Tariff(BaseModel):
    period_type: Literal["PEAK","FLAT","VALLEY"]
    start_minute: int = Field(ge=0,lt=1440,strict=True)
    end_minute: int = Field(gt=0,le=1440,strict=True)
    elec_price: Decimal = Field(ge=0,max_digits=6,decimal_places=4)
    service_fee: Decimal = Field(ge=0,max_digits=6,decimal_places=4)


def current(auth: HTTPAuthorizationCredentials | None=Depends(bearer)):
    if auth is None:
        raise service.BusinessError("请先登录",401)
    return service.authenticate(auth.credentials)


def admin(user=Depends(current)):
    if user["role"]!="ADMIN":
        raise service.BusinessError("需要运营管理员权限",403)
    return user


def ok(data):
    return {"code":0,"message":"ok","data":jsonable_encoder(data,custom_encoder={Decimal:str})}


@router.get("/health", response_model=schemas.Result[schemas.Health])
def health():
    return ok({"status":"ready","stations":len(service.read("stations"))})


@router.post("/auth/register", response_model=schemas.Result[schemas.User])
def register(body: Registration):
    return ok(service.register(body.username,body.password))


@router.post("/auth/login", response_model=schemas.Result[schemas.Session])
def login(body: Credentials):
    return ok(service.login(body.username,body.password))


@router.get("/users/me", response_model=schemas.Result[schemas.User])
def me(user=Depends(current)):
    return ok(user)


@router.get("/stations", response_model=schemas.Result[list[schemas.Station]])
def stations():
    return ok(service.read("stations"))


@router.get("/stations/{id}/piles", response_model=schemas.Result[list[schemas.Pile]])
def piles(id: PositiveInt):
    return ok(service.read("piles",id))


@router.get("/admin/dashboard",dependencies=[Depends(admin)], response_model=schemas.Result[list[schemas.Stats]])
def dashboard():
    return ok(service.read("dashboard"))


@router.get("/tariffs", response_model=schemas.Result[list[schemas.Rate]])
def tariffs():
    return ok(service.read("tariffs"))


@router.put("/admin/tariffs",dependencies=[Depends(admin)], response_model=schemas.Result[list[schemas.Rate]])
def update_tariffs(body: list[Tariff]):
    return ok(service.update_tariffs([r.model_dump() for r in body]))


@router.post("/reservations", response_model=schemas.Result[schemas.Reservation])
def reserve(body: PileRequest,user=Depends(current)):
    return ok(service.reserve(user["id"],body.pile_id))


@router.get("/reservations/my", response_model=schemas.Result[list[schemas.NamedReservation]])
def reservations(user=Depends(current)):
    return ok(service.read("reservations",user["id"]))


@router.post("/reservations/{id}/cancel", response_model=schemas.Result[schemas.Reservation])
def cancel(id: PositiveInt,user=Depends(current)):
    return ok(service.cancel(user["id"],id))


@router.post("/orders/start", response_model=schemas.Result[schemas.Order])
def start(body: Start,user=Depends(current)):
    return ok(service.start(user["id"],body.pile_id,body.reservation_id))


@router.get("/orders/my", response_model=schemas.Result[list[schemas.NamedOrder]])
def orders(user=Depends(current)):
    return ok(service.read("orders",user["id"]))


@router.post("/orders/{id}/stop", response_model=schemas.Result[schemas.Order])
def stop(id: PositiveInt,user=Depends(current)):
    return ok(service.stop(user["id"],id))


@router.post("/orders/{id}/simulate-stop", response_model=schemas.Result[schemas.Order])
def simulate(id: PositiveInt,body: Simulation,user=Depends(current)):
    return ok(service.stop(user["id"],id,body.mock_end_time,body.mock_start_time))


@router.get("/orders/{id}/details", response_model=schemas.Result[list[schemas.Detail]])
def details(id: PositiveInt,user=Depends(current)):
    return ok(service.details(user["id"],id))


@router.post("/faults", response_model=schemas.Result[schemas.FaultReport])
def report(body: Fault,user=Depends(current)):
    return ok(service.report(user["id"],body.pile_id,body.description))


@router.get("/admin/faults",dependencies=[Depends(admin)], response_model=schemas.Result[list[schemas.NamedFault]])
def faults():
    return ok(service.read("faults"))


@router.post("/admin/faults/{id}/resolve",dependencies=[Depends(admin)], response_model=schemas.Result[schemas.FaultReport])
def resolve(id: PositiveInt):
    return ok(service.resolve(id))
