CREATE TABLE users (
 id serial PRIMARY KEY, username varchar(80) UNIQUE NOT NULL, password_hash text NOT NULL,
 role varchar(8) NOT NULL DEFAULT 'USER' CHECK(role IN ('ADMIN','USER')),
 balance numeric(10,2) NOT NULL DEFAULT 1000 CHECK(balance>=0), created_at timestamp NOT NULL DEFAULT localtimestamp
);
CREATE TABLE stations (id serial PRIMARY KEY, name text NOT NULL, address text NOT NULL, region text NOT NULL);
CREATE TABLE piles (
 id serial PRIMARY KEY, station_id integer NOT NULL REFERENCES stations, pile_code varchar(32) NOT NULL UNIQUE,
 power_kw numeric(6,2) NOT NULL CHECK(power_kw>0), status varchar(10) NOT NULL DEFAULT 'IDLE' CHECK(status IN ('IDLE','RESERVED','CHARGING','FAULT'))
);
CREATE TABLE tariff_rules (
 id serial PRIMARY KEY, period_type varchar(8) NOT NULL CHECK(period_type IN ('PEAK','FLAT','VALLEY')),
 start_minute integer NOT NULL, end_minute integer NOT NULL, CHECK(start_minute>=0 AND end_minute<=1440 AND start_minute<end_minute),
 elec_price numeric(6,4) NOT NULL CHECK(elec_price>=0), service_fee numeric(6,4) NOT NULL CHECK(service_fee>=0)
);
CREATE TABLE reservations (
 id serial PRIMARY KEY, user_id integer NOT NULL REFERENCES users, pile_id integer NOT NULL REFERENCES piles,
 reserved_at timestamp NOT NULL DEFAULT localtimestamp, expires_at timestamp NOT NULL,
 status varchar(12) NOT NULL DEFAULT 'ACTIVE' CHECK(status IN ('ACTIVE','FULFILLED','EXPIRED','CANCELLED'))
);
CREATE INDEX reservations_expiry ON reservations(status,expires_at);
CREATE TABLE charging_orders (
 id serial PRIMARY KEY, user_id integer NOT NULL REFERENCES users, pile_id integer NOT NULL REFERENCES piles,
 reservation_id integer UNIQUE REFERENCES reservations, start_time timestamp NOT NULL, end_time timestamp,
 total_kwh numeric(10,3) NOT NULL DEFAULT 0 CHECK(total_kwh>=0), total_amount numeric(10,2) NOT NULL DEFAULT 0 CHECK(total_amount>=0),
 status varchar(12) NOT NULL DEFAULT 'CHARGING' CHECK(status IN ('CHARGING','COMPLETED'))
);
CREATE TABLE order_billing_details (
 id serial PRIMARY KEY, order_id integer NOT NULL REFERENCES charging_orders ON DELETE CASCADE, period_type varchar(8) NOT NULL,
 segment_start timestamp NOT NULL, segment_end timestamp NOT NULL, kwh numeric(10,3) NOT NULL, unit_price numeric(6,4) NOT NULL,
 service_fee numeric(6,4) NOT NULL, subtotal numeric(10,2) NOT NULL
);
CREATE INDEX billing_order ON order_billing_details(order_id);
CREATE TABLE fault_reports (
 id serial PRIMARY KEY, pile_id integer NOT NULL REFERENCES piles, reporter_id integer NOT NULL REFERENCES users,
 description text NOT NULL, status varchar(10) NOT NULL DEFAULT 'OPEN' CHECK(status IN ('OPEN','RESOLVED')),
 created_at timestamp NOT NULL DEFAULT localtimestamp, resolved_at timestamp
);
CREATE FUNCTION fault_sync() RETURNS trigger AS $$
BEGIN
 IF TG_OP='INSERT' THEN
   UPDATE piles SET status='FAULT' WHERE id=NEW.pile_id;
 ELSIF NEW.status='RESOLVED' AND OLD.status='OPEN' THEN
   IF NOT EXISTS(SELECT 1 FROM fault_reports WHERE pile_id=NEW.pile_id AND status='OPEN') THEN
     UPDATE piles SET status='IDLE' WHERE id=NEW.pile_id;
   END IF;
 END IF;
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER trg_fault_insert AFTER INSERT ON fault_reports FOR EACH ROW EXECUTE PROCEDURE fault_sync();
CREATE TRIGGER trg_fault_resolve AFTER UPDATE ON fault_reports FOR EACH ROW EXECUTE PROCEDURE fault_sync();
CREATE VIEW v_station_dashboard AS
 SELECT s.id AS station_id,s.name AS station_name,count(p.id) AS total_piles,
 sum(CASE WHEN p.status='IDLE' THEN 1 ELSE 0 END) AS idle_count,
 sum(CASE WHEN p.status='RESERVED' THEN 1 ELSE 0 END) AS reserved_count,
 sum(CASE WHEN p.status='CHARGING' THEN 1 ELSE 0 END) AS charging_count,
 sum(CASE WHEN p.status='FAULT' THEN 1 ELSE 0 END) AS fault_count,
 coalesce(sum(o.energy),0) AS total_kwh,coalesce(sum(o.revenue),0) AS total_revenue
 FROM stations s LEFT JOIN piles p ON p.station_id=s.id LEFT JOIN
 (SELECT pile_id,sum(total_kwh) AS energy,sum(total_amount) AS revenue FROM charging_orders WHERE status='COMPLETED' GROUP BY pile_id) o ON o.pile_id=p.id
 GROUP BY s.id,s.name;
