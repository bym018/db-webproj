from datetime import datetime
from typing import Generic, Literal, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class Result(BaseModel, Generic[T]):
    code: int
    message: str
    data: T


class User(BaseModel):
    id: int
    username: str
    role: Literal["ADMIN","USER"]
    balance: str
    created_at: datetime


class Session(BaseModel):
    access_token: str
    user: User


class Station(BaseModel):
    id: int
    name: str
    address: str
    region: str


class Pile(BaseModel):
    id: int
    station_id: int
    pile_code: str
    power_kw: str
    status: Literal["IDLE","RESERVED","CHARGING","FAULT"]


class Stats(BaseModel):
    station_id: int
    station_name: str
    total_piles: int
    idle_count: int
    reserved_count: int
    charging_count: int
    fault_count: int
    total_kwh: str
    total_revenue: str


class Reservation(BaseModel):
    id: int
    user_id: int
    pile_id: int
    reserved_at: datetime
    expires_at: datetime
    status: Literal["ACTIVE","CANCELLED","EXPIRED","FULFILLED"]


class Order(BaseModel):
    id: int
    user_id: int
    pile_id: int
    reservation_id: int | None
    start_time: datetime
    end_time: datetime | None
    total_kwh: str
    total_amount: str
    status: Literal["CHARGING","COMPLETED"]


class FaultReport(BaseModel):
    id: int
    pile_id: int
    reporter_id: int
    description: str
    status: Literal["OPEN","RESOLVED"]
    created_at: datetime
    resolved_at: datetime | None


class NamedReservation(Reservation):
    pile_code: str


class NamedOrder(Order):
    pile_code: str


class NamedFault(FaultReport):
    pile_code: str


class Detail(BaseModel):
    id: int
    order_id: int
    period_type: str
    segment_start: datetime
    segment_end: datetime
    kwh: str
    unit_price: str
    service_fee: str
    subtotal: str


class Rate(BaseModel):
    id: int
    period_type: Literal["PEAK","FLAT","VALLEY"]
    start_minute: int
    end_minute: int
    elec_price: str
    service_fee: str


class Health(BaseModel):
    status: str
    stations: int
