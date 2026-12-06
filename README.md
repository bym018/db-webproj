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
