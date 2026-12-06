from contextlib import contextmanager
from threading import BoundedSemaphore
from time import sleep

import psycopg2
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool

from ..config import DB, DATABASE_DIR

pool = None
slots = BoundedSemaphore(16)


def initialize():
    global pool
    for attempt in range(30):
        try:
            pool = ThreadedConnectionPool(8, 16, **DB)
            break
        except psycopg2.OperationalError:
            if attempt == 29:
                raise
            sleep(2)
    with transaction() as repo:
        repo.cur.execute("SELECT 1 FROM information_schema.tables WHERE table_schema=current_schema AND table_name='users'")
        if repo.cur.fetchone() is None:
            for name in ("init.sql", "seed.sql"):
                repo.cur.execute((DATABASE_DIR / name).read_text())


@contextmanager
def transaction():
    with slots:
        conn = pool.getconn()
        discard = False
        try:
            with conn, conn.cursor(cursor_factory=RealDictCursor) as cur:
                yield Repository(cur)
        except (psycopg2.OperationalError, psycopg2.InterfaceError):
            discard = True
            raise
        finally:
            pool.putconn(conn, close=discard)


class Repository:
    def __init__(self, cur):
        self.cur = cur

    def one(self, sql, params=()):
        self.cur.execute(sql, params)
        return self.cur.fetchone()

    def many(self, sql, params=()):
        self.cur.execute(sql, params)
        return self.cur.fetchall()

    def user(self, uid):
        return self.one("SELECT id,username,balance,role,created_at FROM users WHERE id=%s", (uid,))

    def login(self, name):
        return self.one("SELECT * FROM users WHERE username=%s", (name,))

    def register(self, name, password):
        return self.one("INSERT INTO users(username,password_hash,role,balance) VALUES (%s,%s,'USER',1000) RETURNING id,username,role,balance,created_at", (name,password))

    def lock_pile(self, pid):
        return self.one("SELECT * FROM piles WHERE id=%s FOR UPDATE", (pid,))

    def pile_status(self, pid, status):
        self.cur.execute("UPDATE piles SET status=%s WHERE id=%s", (status,pid))

    def reservation(self, rid):
        return self.one("SELECT * FROM reservations WHERE id=%s", (rid,))

    def active_reservation(self, pid):
        return self.one("SELECT * FROM reservations WHERE pile_id=%s AND status='ACTIVE'", (pid,))

    def user_reservation(self, uid, at):
        return self.one("SELECT id FROM reservations WHERE user_id=%s AND status='ACTIVE' AND expires_at>%s LIMIT 1", (uid, at))

    def new_reservation(self, uid, pid, now, end):
        return self.one("INSERT INTO reservations(user_id,pile_id,reserved_at,expires_at,status) VALUES(%s,%s,%s,%s,'ACTIVE') RETURNING *",(uid,pid,now,end))

    def reservation_status(self, rid, status):
        return self.one("UPDATE reservations SET status=%s WHERE id=%s RETURNING *",(status,rid))

    def order(self, oid):
        return self.one("SELECT * FROM charging_orders WHERE id=%s", (oid,))

    def active_order(self, pid):
        return self.one("SELECT * FROM charging_orders WHERE pile_id=%s AND status='CHARGING'", (pid,))

    def new_order(self, uid,pid,rid,now):
        return self.one("INSERT INTO charging_orders(user_id,pile_id,reservation_id,start_time,total_kwh,total_amount,status) VALUES(%s,%s,%s,%s,0,0,'CHARGING') RETURNING *",(uid,pid,rid,now))

    def pay(self, uid, amount):
        return self.one("UPDATE users SET balance=balance-%s WHERE id=%s AND balance>=%s RETURNING balance",(amount,uid,amount))

    def complete_order(self, oid,start,end,energy,amount,details):
        self.cur.executemany("INSERT INTO order_billing_details(order_id,period_type,segment_start,segment_end,kwh,unit_price,service_fee,subtotal) VALUES(%(order_id)s,%(period_type)s,%(segment_start)s,%(segment_end)s,%(kwh)s,%(unit_price)s,%(service_fee)s,%(subtotal)s)",[dict(d,order_id=oid) for d in details])
        return self.one("UPDATE charging_orders SET status='COMPLETED',start_time=%s,end_time=%s,total_kwh=%s,total_amount=%s WHERE id=%s RETURNING *",(start,end,energy,amount,oid))

    def fault(self, fid):
        return self.one("SELECT * FROM fault_reports WHERE id=%s",(fid,))

    def report(self, pid,uid,description,now):
        return self.one("INSERT INTO fault_reports(pile_id,reporter_id,description,status,created_at) VALUES(%s,%s,%s,'OPEN',%s) RETURNING *",(pid,uid,description,now))

    def resolve(self,fid,now):
        return self.one("UPDATE fault_reports SET status='RESOLVED',resolved_at=%s WHERE id=%s RETURNING *",(now,fid))

    def replace_tariffs(self,rules):
        self.cur.execute("LOCK TABLE tariff_rules IN EXCLUSIVE MODE")
        self.cur.execute("DELETE FROM tariff_rules")
        self.cur.executemany("INSERT INTO tariff_rules(period_type,start_minute,end_minute,elec_price,service_fee) VALUES(%(period_type)s,%(start_minute)s,%(end_minute)s,%(elec_price)s,%(service_fee)s)",rules)

    def read(self, name, *args):
        queries = {
            "stations":"SELECT * FROM stations ORDER BY id",
            "piles":"SELECT * FROM piles WHERE station_id=%s ORDER BY id",
            "dashboard":"SELECT * FROM v_station_dashboard ORDER BY station_id",
            "tariffs":"SELECT * FROM tariff_rules ORDER BY start_minute",
            "orders":"SELECT o.*,p.pile_code FROM charging_orders o JOIN piles p ON p.id=o.pile_id WHERE user_id=%s ORDER BY o.id DESC",
            "reservations":"SELECT r.*,p.pile_code FROM reservations r JOIN piles p ON p.id=r.pile_id WHERE user_id=%s ORDER BY r.id DESC",
            "faults":"SELECT f.*,p.pile_code FROM fault_reports f JOIN piles p ON p.id=f.pile_id ORDER BY f.id DESC",
            "details":"SELECT * FROM order_billing_details WHERE order_id=%s ORDER BY segment_start",
            "expired":"SELECT pile_id FROM reservations WHERE status='ACTIVE' AND expires_at<=%s ORDER BY pile_id",
            "charging":"SELECT pile_id FROM charging_orders WHERE status='CHARGING' ORDER BY pile_id",
        }
        return self.many(queries[name],args)

    def meter(self,oid,kwh):
        self.cur.execute("UPDATE charging_orders SET total_kwh=%s WHERE id=%s AND status='CHARGING'",(kwh,oid))

    def lock_user(self,uid):
        return self.one("SELECT balance FROM users WHERE id=%s FOR UPDATE",(uid,))

    def user_charging(self,uid):
        return self.one("SELECT id FROM charging_orders WHERE user_id=%s AND status='CHARGING'",(uid,))
