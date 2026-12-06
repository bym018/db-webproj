from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from hashlib import pbkdf2_hmac
from hmac import compare_digest
import logging
import os
import secrets
from zoneinfo import ZoneInfo

import jwt
from psycopg2.errors import UniqueViolation

from ..config import RESERVATION_SECONDS, TIME_SCALE
from ..dao import store
from .billing import calculate_bill, validate_rules

log = logging.getLogger(__name__)
local_zone = ZoneInfo("Asia/Shanghai")


class BusinessError(Exception):
    def __init__(self, message, status=409):
        self.message = message
        self.status = status


def now():
    return datetime.now(local_zone).replace(tzinfo=None,microsecond=0)


def required(row):
    if row is None:
        raise BusinessError("记录不存在",404)
    return row


def owned(row,uid):
    if required(row)["user_id"] != uid:
        raise BusinessError("无权操作他人记录",403)
    return row


def password_digest(password,salt,rounds):
    return pbkdf2_hmac("sha256",password.encode(),salt.encode(),rounds).hex()


def register(name,password):
    salt = secrets.token_hex(16)
    digest = password_digest(password,salt,260000)
    try:
        with store.transaction() as repo:
            return repo.register(name,"pbkdf2_sha256$260000$"+salt+"$"+digest)
    except UniqueViolation as exc:
        raise BusinessError("用户名已存在") from exc


def login(name,password):
    with store.transaction() as repo:
        user = repo.login(name)
    if user:
        scheme, rounds, salt, digest = user.pop("password_hash").split("$")
        if scheme == "pbkdf2_sha256" and compare_digest(password_digest(password,salt,int(rounds)),digest):
            token = jwt.encode({"sub":str(user["id"]),"exp":datetime.now(timezone.utc)+timedelta(hours=12)},os.environ["JWT_SECRET"],algorithm="HS256")
            return {"access_token":token,"user":user}
    raise BusinessError("用户名或密码错误",401)


def authenticate(token):
    try:
        uid = int(jwt.decode(token,os.environ["JWT_SECRET"],algorithms=["HS256"],options={"require":["exp","sub"]})["sub"])
    except (ValueError, jwt.InvalidTokenError):
        raise BusinessError("请重新登录",401)
    with store.transaction() as repo:
        return required(repo.user(uid))


def read(name,*args):
    with store.transaction() as repo:
        return repo.read(name,*args)


def lock(repo,pid):
    pile = required(repo.lock_pile(pid))
    if pile["status"]=="RESERVED":
        res = repo.active_reservation(pid)
        if res and res["expires_at"]<=now():
            repo.reservation_status(res["id"],"EXPIRED")
            repo.pile_status(pid,"IDLE")
            pile["status"]="IDLE"
    return pile


def reserve(uid,pid):
    with store.transaction() as repo:
        if lock(repo,pid)["status"]!="IDLE":
            raise BusinessError("该桩当前不可预约")
        repo.lock_user(uid)
        start = now()
        if repo.user_reservation(uid, start):
            raise BusinessError("请先取消或使用当前预约")
        end = start + timedelta(seconds=RESERVATION_SECONDS)
        repo.pile_status(pid,"RESERVED")
        return repo.new_reservation(uid,pid,start,end)


def cancel(uid,rid):
    with store.transaction() as repo:
        row=owned(repo.reservation(rid),uid)
        lock(repo,row["pile_id"])
        if repo.reservation(rid)["status"]!="ACTIVE":
            raise BusinessError("预约已结束")
        repo.pile_status(row["pile_id"],"IDLE")
        return repo.reservation_status(rid,"CANCELLED")


def start(uid,pid,rid):
    with store.transaction() as repo:
        pile=lock(repo,pid)
        if repo.lock_user(uid)["balance"]<=0 or repo.user_charging(uid):
            raise BusinessError("请确认余额充足并先结束当前充电订单")
        if pile["status"]=="RESERVED":
            res = required(repo.active_reservation(pid))
            if res["user_id"] != uid:
                raise BusinessError("该桩已被他人预约")
            if rid is not None and res["id"]!=rid:
                raise BusinessError("预约单与桩位不匹配")
            rid=res["id"]
            repo.reservation_status(rid,"FULFILLED")
        elif pile["status"]!="IDLE" or rid is not None:
            raise BusinessError("当前状态无法开始充电")
        repo.pile_status(pid,"CHARGING")
        return repo.new_order(uid,pid,rid,now())


def elapsed_seconds(start,end):
    elapsed=end-start
    return elapsed.days*86400+elapsed.seconds


def energy(power,seconds):
    return (power*Decimal(seconds)/3600).quantize(Decimal(".001"),rounding=ROUND_HALF_UP)


def settle(repo,pile,order,end=None,begin=None):
    begin = begin or order["start_time"]
    seconds = elapsed_seconds(begin,end) if end else max(1,elapsed_seconds(begin,now())*TIME_SCALE)
    if seconds<=0 or (end and seconds>7*86400):
        raise BusinessError("模拟时长须在一秒至七天之间",422)
    rules=repo.read("tariffs")
    balance=repo.lock_user(order["user_id"])["balance"]

    def bill(duration):
        kwh=energy(pile["power_kw"],duration)
        stop=begin+timedelta(seconds=duration)
        amount,details=calculate_bill(begin,stop,kwh,rules)
        return stop,kwh,amount,details

    stop,kwh,amount,details=bill(seconds)
    if amount>balance:
        if end:
            raise BusinessError("模拟账单超出余额，请缩短演示时间")
        # The meter cuts power at the last full second covered by prepaid credit.
        low,high=0,seconds
        while low+1<high:
            mid=(low+high)//2
            if bill(mid)[2]<=balance:
                low=mid
            else:
                high=mid
        if low:
            stop,kwh,amount,details=bill(low)
        else:
            stop,kwh,amount,details=begin,Decimal(0),Decimal(0),[]
    if repo.pay(order["user_id"],amount) is None:
        raise BusinessError("余额不足")
    repo.pile_status(pile["id"],"IDLE")
    return repo.complete_order(order["id"],begin,stop,kwh,amount,details)


def stop(uid,oid,end=None,begin=None):
    with store.transaction() as repo:
        row=owned(repo.order(oid),uid)
        pile=lock(repo,row["pile_id"])
        order=repo.order(oid)
        if order["status"]!="CHARGING":
            raise BusinessError("订单已结算")
        return settle(repo,pile,order,end,begin)


def details(uid,oid):
    with store.transaction() as repo:
        owned(repo.order(oid),uid)
        return repo.read("details",oid)


def report(uid,pid,description):
    with store.transaction() as repo:
        pile=lock(repo,pid)
        if pile["status"]=="CHARGING":
            settle(repo,pile,repo.active_order(pid))
        elif pile["status"]=="RESERVED":
            repo.reservation_status(repo.active_reservation(pid)["id"],"CANCELLED")
        return repo.report(pid,uid,description,now())


def resolve(fid):
    with store.transaction() as repo:
        row=required(repo.fault(fid))
        lock(repo,row["pile_id"])
        if repo.fault(fid)["status"]!="OPEN":
            raise BusinessError("工单已处理")
        return repo.resolve(fid,now())


def update_tariffs(rules):
    try:
        rules=validate_rules(rules)
    except ValueError as exc:
        raise BusinessError(str(exc),422) from exc
    with store.transaction() as repo:
        repo.replace_tariffs(rules)
        return repo.read("tariffs")


def tick():
    for candidate in read("expired",now()):
        with store.transaction() as repo:
            lock(repo,candidate["pile_id"])
    for candidate in read("charging"):
        with store.transaction() as repo:
            pile=lock(repo,candidate["pile_id"])
            order=repo.active_order(pile["id"])
            if order:
                seconds=max(0,elapsed_seconds(order["start_time"],now())*TIME_SCALE)
                kwh=energy(pile["power_kw"],seconds)
                if seconds:
                    estimate,_=calculate_bill(order["start_time"],order["start_time"]+timedelta(seconds=seconds),kwh,repo.read("tariffs"))
                    if estimate>=repo.user(order["user_id"])["balance"]:
                        settle(repo,pile,order)
                        continue
                repo.meter(order["id"],kwh)


def initialize():
    if not os.getenv("JWT_SECRET"):
        raise RuntimeError("JWT_SECRET is required")
    store.initialize()


def shutdown():
    store.pool.closeall()
