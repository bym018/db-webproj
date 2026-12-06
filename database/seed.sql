INSERT INTO stations(name,address,region) VALUES ('学院路充电站','学院路 30 号','海淀'),('五道口充电站','成府路 18 号','海淀');
INSERT INTO piles(station_id,pile_code,power_kw) VALUES (1,'XY-01',60),(1,'XY-02',30),(1,'XY-03',7),(2,'WD-01',60),(2,'WD-02',30);
INSERT INTO tariff_rules(period_type,start_minute,end_minute,elec_price,service_fee) VALUES
 ('VALLEY',0,480,.4,.2),('FLAT',480,600,.8,.3),('PEAK',600,900,1.2,.4),('FLAT',900,1080,.8,.3),('PEAK',1080,1320,1.2,.4),('FLAT',1320,1440,.8,.3);
INSERT INTO users(username,password_hash,role,balance) VALUES ('driver','pbkdf2_sha256$260000$0417c08f96d3acc1938a99ad9c102d45$18ae6c6a315a0012bdc710e9f245e4d4dcd660c2e8dacdacf53d1d31623861ee','USER',5000);
INSERT INTO users(username,password_hash,role,balance) VALUES ('driver2','pbkdf2_sha256$260000$951624a2bc44c2c8d946e5b3d8fe8be4$d1e1267fd13e2716e1d10f40117f2de2c453735fcdc88597659cb670abaa80c0','USER',5000);
INSERT INTO users(username,password_hash,role,balance) VALUES ('admin','pbkdf2_sha256$260000$f54b04fa6616c5b86b30e08abbcdf6f6$23f1fc1f21fc2d4770c279947377e0a1fb535e95dc1bc0918130500cfd8dd02c','ADMIN',5000);
