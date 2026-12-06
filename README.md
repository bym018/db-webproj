# VoltGrid 充电站预约与计费平台

在本机项目目录执行 `docker compose up -d --build`，用 `docker compose ps` 检查健康状态，浏览器打开 http://localhost:8080。数据库基于本机含 openGauss 6.0.2 的 dbsvr-ready 镜像，项目数据保存在独立的 voltgrid_voltgrid-data 卷。普通停机使用 `docker compose down`。

车主账号为 driver、driver2，运营账号为 admin，演示密码均为 `VoltGrid2026!`。演示配置可从 .env.example 复制为 .env 后修改。

## 数据关系

```mermaid
erDiagram
 stations ||--o{ piles : contains
 users ||--o{ reservations : reserves
 piles ||--o{ reservations : holds
 reservations o|--o| charging_orders : fulfills
 users ||--o{ charging_orders : pays
 piles ||--o{ charging_orders : powers
 charging_orders ||--o{ order_billing_details : itemizes
 users ||--o{ fault_reports : reports
 piles ||--o{ fault_reports : concerns
```

tariff_rules 保存以分钟表示的左闭右开区间。结算时按自然日与费率边界拆单，将各段价格和电量写入明细，以便费率变更后仍能核对历史账单。预约操作在事务内锁住目标桩。故障工单由触发器联动桩状态，运营端读取按站点聚合的统计视图。

## 演示顺序

1. 使用两个浏览器会话分别登录 driver 和 driver2，选择同一空闲桩尝试预约，观察占位和过期释放。
2. 启动充电，选择模拟结算，查看跨日的分段电量、费用及钱包余额变化。
3. 提交故障工单，使用 admin 查看站点故障计数，处理工单后检查桩恢复空闲。
4. 在运营界面调整电价，尝试提交留有空档的区间，检查校验反馈。

接口契约见 openapi.json，设计与验收清单见 PLAN.md。计费测试在 backend 目录执行 `python -m pytest tests/test_billing.py`。运行中的平台可用 `python backend/tests/race.py 1 driver 'VoltGrid2026!'` 验证 20 个并发预约请求。

## 答辩说明

预约采用真实时间，默认 60 秒。RESERVATION_SECONDS 可独立调整为 8 秒演示自动释放，TIME_SCALE 仅加速充电。每个账号同一时间最多持有一个有效预约。数据库使用上海时区，新设置不回填已有时间戳。

模拟结算允许车主为自己的演示订单指定计费区间，并将区间写回订单，因此订单时间可能晚于现实时间。当前报修按已确认故障处理，可触发他人订单结算。正式运营需要核验报修或设备告警后再停桩。计费使用累计精确金额取整后做差分，保障明细合计等于总额，按展示电量重算单段可能差一分钱。

dbsvr-ready 是本机镜像，来源是否为课程统一分发尚未确认。其他机器需先取得同一镜像；可在本机运行 `docker save -o dbsvr-ready.tar dbsvr-ready:latest`，转移后在目标机运行 `docker load -i dbsvr-ready.tar`。
