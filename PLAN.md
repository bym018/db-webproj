# 新能源充电桩预约与分时电价计费平台（VoltGrid）— 项目计划书与 AI 工程规范

> **文档定位**：本文档采用“人机双读（Human-Readable + Agent-Executable）”规范编写。既作为课程设计/项目交付的正式计划书，也作为仓库根目录的最高架构契约（可软链为 `CLAUDE.md` / `AGENTS.md`），所有参与开发的 AI Coding Agent 必须严格遵守。

---

## 1. 项目概览与硬约束

| 维度 | 规格定义 | 说明 |
| :--- | :--- | :--- |
| **项目名称** | **VoltGrid**（新能源充电桩预约与分时电价计费平台） | 覆盖状态监控、预约占位、峰谷平分时计费、订单结算、故障报修五大核心业务闭环 |
| **架构模式** | **严格三层 Web 架构**（表现层 / 业务逻辑层 / 数据访问层） | 前后端分离；后端禁止跨层调用，DAL 独立封装原生 SQL |
| **数据库系统** | **openGauss**（Docker 容器化部署） | 必须体现关系型 DBMS 特性：事务 ACID、行级锁、触发器、统计视图、CHECK 约束 |
| **交付形态** | **全栈 Docker Compose 一键封装** | 通过 `docker compose up -d --build` 拉起 `db`、`backend`、`frontend` 三容器 |
| **开发环境** | Ubuntu 24.04 LTS + Docker + Python 3.11+ + Node.js 20+ | 无需 Redis / MQ，使用后端内存定时任务 + openGauss 锁机制压扁复杂度 |
| **工期与模式** | 48 小时（2 天），多 AI Agent 协同 Vibe Coding | 契约先行，文件所有权隔离，测试驱动 |

---

## 2. 系统三层架构与容器化编排

### 2.1 软件三层架构选型
* **表现层 (Presentation Layer)**：React 18 + Vite + TypeScript + Tailwind CSS（双角色视图：车主端 + 运营监控端；采用 3 秒短轮询刷新桩位实时状态）。
* **业务逻辑层 (Business Logic Layer, BLL)**：Python FastAPI（负责路由分发、JWT 鉴权、状态机校验、跨时段分时计费引擎、后台定时任务：预约超时自动释放 + 充电桩功率模拟）。
* **数据访问层 (Data Access Layer, DAL)**：`psycopg2-binary` 连接池 + 纯参数化原生 SQL（**严禁使用 ORM 自动建表/迁移**，规避 openGauss 方言兼容性隐患）。
* **数据存储层 (DBMS)**：openGauss 单机版容器。

### 2.2 全栈 Docker 三容器编排
所有服务运行在同一个 Docker Bridge 网络 `voltgrid-net` 下：

| 服务名 | 基础镜像 / 构建方式 | 端口映射 | 核心职责 |
| :--- | :--- | :--- | :--- |
| **`db`** | `enmotech/opengauss`（或官方 `opengauss/opengauss`） | 仅内部 `5432`（开发期可映射宿主机调试） | openGauss 实例；配置健康检查就绪后才放行后端启动 |
| **`backend`** | `python:3.11-slim` | 仅内部 `8000` | FastAPI + `psycopg2-binary`；通过环境变量 `DB_HOST=db` 连库，严禁写死 `localhost` |
| **`frontend`** | 多阶段构建：`node:20-alpine` 编译 $\rightarrow$ `nginx:alpine` 托管 | 宿主机 `8080:80` | 托管 React 静态产物 + **Nginx 反向代理 `/api/` 到 `http://backend:8000/api/`** |

> **关键工程决策**：由 `frontend` 的 Nginx 统一代理 `/api/` 请求。前端代码中统一请求相对路径 `/api/...`，彻底消除跨域（CORS）问题与部署 IP 漂移问题。

### 2.3 仓库目录结构契约
```text
voltgrid/
├── PLAN.md                     # 本计划书（全局唯一事实源）
├── docker-compose.yml          # 统一编排 db + backend + frontend
├── .env.example                # 统一管理 DB 密码、端口、TIME_SCALE 等环境变量
├── database/
│   ├── init.sql                # 建表、约束、触发器、视图、索引
│   └── seed.sql                # 初始站点、桩位、峰谷平电价规则、测试账号
├── backend/
│   ├── Dockerfile              # Python 3.11-slim + requirements.txt
│   ├── requirements.txt
│   ├── app/
│   │   ├── main.py             # FastAPI 入口 + 后台定时任务调度
│   │   ├── config.py           # 环境变量、连接池与幂等初始化脚本
│   │   ├── api/                # [表现层适配] 仅做参数校验与 HTTP 响应
│   │   ├── services/           # [业务逻辑层 BLL] 状态机、分时计费引擎、模拟器
│   │   └── dao/                # [数据访问层 DAL] 唯一允许出现 SQL 语句的目录
│   └── tests/                  # 计费单元测试 & 并发抢桩压测脚本
└── frontend/
    ├── Dockerfile              # Node 20 build -> Nginx alpine
    ├── nginx.conf              # SPA 路由回退 (try_files) + /api 反向代理
    └── src/                    # [表现层 UI] Vite + React + Tailwind
```

### 2.4 给 AI 的不可违背红线（Guardrails）
1. **严格分层**：`api/` 只能调用 `services/`，`services/` 只能调用 `dao/`，SQL 语句只能出现在 `dao/` 和 `database/` 中。
2. **零浮点金额**：全链路电价、电量、费用、余额在数据库中必须使用 `NUMERIC`，在 Python 中必须使用 `decimal.Decimal`，严禁 `float` 参与金额计算。
3. **防 SQL 注入**：所有 `dao/` 查询必须使用 `psycopg2` 参数化占位符（`%s`），禁止 f-string 拼接 SQL。
4. **容器初始化自动化**：严禁依赖人工 `docker exec` 改配置或导 SQL。`backend` 启动入口需具备幂等的初始化检测（连库重试 + 若表不存在则自动执行 `init.sql` 和 `seed.sql`）；`docker-compose.yml` 中 `db` 必须配置 `healthcheck`，`backend` 声明 `depends_on: db: condition: service_healthy`。
5. **演示时间加速**：系统需内置 `TIME_SCALE` 配置或模拟结算接口（允许传入自定义起止时间），确保 10 秒内可完整演示跨时段/跨零点计费与预约超时释放。
6. **电价时段禁用 `TIME` 类型**：`tariff_rules` 的时段边界一律用“当日分钟数”整型（`INT`，0–1440）存储，`24:00` 存为 `1440`。原因：Python `datetime.time` 与 Pydantic `time` 均不支持 `24:00`，`psycopg2` 读取 `TIME '24:00:00'` 会报错或被解析为 `00:00`，导致跨时段切分失效。后端全链路（`api/`、`services/`、`dao/`）只传递整数分钟，`HH:MM` 的展示与输入转换仅在前端完成。

---

## 3. 核心业务规则与状态机

### 3.1 实体状态机定义
* **充电桩 (`piles.status`)**：
  * `IDLE` $\rightarrow$ `RESERVED`（预约成功） / `CHARGING`（直接扫码充电） / `FAULT`（提交报修）
  * `RESERVED` $\rightarrow$ `CHARGING`（预约核销开始充电） / `IDLE`（主动取消或超时释放） / `FAULT`（报修）
  * `CHARGING` $\rightarrow$ `IDLE`（正常结算结束） / `FAULT`（充电中突发故障并强制结算）
  * `FAULT` $\rightarrow$ `IDLE`（管理员处理并关闭工单）
* **预约单 (`reservations.status`)**：`ACTIVE` $\rightarrow$ `FULFILLED` | `EXPIRED` | `CANCELLED`
* **充电订单 (`charging_orders.status`)**：`CHARGING` $\rightarrow$ `COMPLETED`
* **报修工单 (`fault_reports.status`)**：`OPEN` $\rightarrow$ `RESOLVED`

### 3.2 峰谷平跨时段计费算法规范
* 电价表 `tariff_rules` 完整覆盖 `00:00` 至 `24:00`（即分钟数 `0` 至 `1440`，无空洞、无重叠；区间为左闭右开 `[start_minute, end_minute)`）。默认演示规则（括号内为 `start_minute–end_minute`）：
  * **谷段 (`VALLEY`)**：`00:00–08:00`（`0–480`），电价 `0.40` 元/kWh + 服务费 `0.20` 元/kWh
  * **平段 (`FLAT`)**：`08:00–10:00`（`480–600`）、`15:00–18:00`（`900–1080`）、`22:00–24:00`（`1320–1440`），电价 `0.80` 元/kWh + 服务费 `0.30` 元/kWh
  * **峰段 (`PEAK`)**：`10:00–15:00`（`600–900`）、`18:00–22:00`（`1080–1320`），电价 `1.20` 元/kWh + 服务费 `0.40` 元/kWh
* **覆盖性校验**：`PUT /api/admin/tariffs` 在 BLL 层将全部规则按 `start_minute` 排序后校验：首条 `start_minute = 0`，末条 `end_minute = 1440`，相邻规则首尾相接（`prev.end_minute == next.start_minute`），校验失败返回业务错误码，不落库。
* **切分与计费逻辑**：给定充电区间 $[t_{\text{start}}, t_{\text{end}})$ 与总电量 $E_{\text{total}}$：
  1. 若跨越自然日（如 `22:30` 至次日 `01:30`），先按 `00:00` 拆分为多日区间。
  2. 对每一日区间，将其换算为当日秒偏移 `[s, e)`（`0 ≤ s < e ≤ 86400`），与每条规则的 `[start_minute × 60, end_minute × 60)` 求整数交集，计算各段时长占比 $\frac{\Delta t_i}{\Delta t_{\text{total}}}$（时长单位为秒，占比用 `Decimal` 计算）。
  3. 计算每段电量 $E_i$ 与费用：
     $$C_i = E_i \times (\text{elec\_price}_i + \text{service\_fee}_i)$$
     保留两位小数，并在最后一段做尾差对齐，确保订单总金额严格等于各明细小计之和。
  4. 写入 `order_billing_details` 供前端展示分时段账单。

---

## 4. openGauss 数据库设计

### 4.1 驱动认证兼容性处理（Ubuntu 24.04 + Docker）
openGauss 默认采用 `sha256` 认证，而标准 `psycopg2-binary` 默认使用 `md5` 握手。容器启动脚本需确保：
1. 密码满足复杂度要求（至少 8 位，含大小写字母、数字、特殊字符）。
2. 在 `$PGDATA/postgresql.conf` 中设置 `password_encryption_type = 1`（同时兼容 md5 与 sha256），并在 `$PGDATA/pg_hba.conf` 中允许容器内网网段使用 `md5` 认证。
3. 在修改配置**之后**创建业务用户或重置业务用户密码，确保 `psycopg2` 可稳定直连。

### 4.2 核心表结构契约（8 张表）

| 表名 | 核心字段 | 约束与索引要点 |
| :--- | :--- | :--- |
| `users` | `id`, `username`, `password_hash`, `role`, `balance NUMERIC(10,2)`, `created_at` | `username` UNIQUE；`role CHECK IN ('USER','ADMIN')`；`balance >= 0` |
| `stations` | `id`, `name`, `address`, `region` | 主键自增 |
| `piles` | `id`, `station_id`, `pile_code`, `power_kw NUMERIC(6,2)`, `status` | 外键关联 `stations`；`status CHECK IN ('IDLE','RESERVED','CHARGING','FAULT')` |
| `tariff_rules` | `id`, `period_type`, `start_minute INT`, `end_minute INT`, `elec_price NUMERIC(6,4)`, `service_fee NUMERIC(6,4)` | `period_type CHECK IN ('PEAK','FLAT','VALLEY')`；`CHECK (start_minute >= 0 AND end_minute <= 1440 AND start_minute < end_minute)`；分钟数为当日 0 点起的偏移，`24:00` = `1440`（不使用 `TIME` 类型，见 2.4 红线 6） |
| `reservations` | `id`, `user_id`, `pile_id`, `reserved_at`, `expires_at`, `status` | 联合索引 `(status, expires_at)` 加速超时扫描 |
| `charging_orders` | `id`, `user_id`, `pile_id`, `reservation_id`, `start_time`, `end_time`, `total_kwh NUMERIC(10,3)`, `total_amount NUMERIC(10,2)`, `status` | `reservation_id` 可空（直接扫码充电时为 NULL） |
| `order_billing_details` | `id`, `order_id`, `period_type`, `segment_start`, `segment_end`, `kwh NUMERIC(10,3)`, `unit_price NUMERIC(6,4)`, `service_fee NUMERIC(6,4)`, `subtotal NUMERIC(10,2)` | 外键关联 `charging_orders` ON DELETE CASCADE |
| `fault_reports` | `id`, `pile_id`, `reporter_id`, `description`, `status`, `created_at`, `resolved_at` | `status CHECK IN ('OPEN','RESOLVED')` |

### 4.3 openGauss 高级特性落点（核心得分点）
* **行级悲观锁防超卖**：预约和启停充电的 DAO 事务中，必须执行 `SELECT status FROM piles WHERE id = %s FOR UPDATE;`，在事务提交前阻塞并发请求。
* **数据库触发器（Trigger）**：
  * `trg_fault_insert`：`fault_reports` 插入新记录后，自动更新 `piles.status = 'FAULT'`。
  * `trg_fault_resolve`：`fault_reports.status` 更新为 `'RESOLVED'` 且该桩无其他 `OPEN` 工单时，自动恢复 `piles.status = 'IDLE'`。
* **统计视图（View）**：`v_station_dashboard` 聚合各站点的总桩数、空闲/预约/充电/故障桩数、累计充电量与累计营收，供运营端大盘一键查询。

---

## 5. REST API 接口契约

统一响应结构：`{ "code": 0, "message": "ok", "data": ... }`（错误时 `code != 0` 并返回业务提示）。

| 模块 | Method & Path | 核心作用 |
| :--- | :--- | :--- |
| **认证** | `POST /api/auth/login`、`POST /api/auth/register`、`GET /api/users/me` | 登录签发 Token、获取用户余额与角色 |
| **站点与监控** | `GET /api/stations`、`GET /api/stations/{id}/piles`、`GET /api/admin/dashboard` | 查站点列表、桩位实时状态、运营统计视图 |
| **预约占位** | `POST /api/reservations`、`POST /api/reservations/{id}/cancel`、`GET /api/reservations/my` | 锁桩预约（默认 15 分钟，演示可配 60 秒）、取消预约 |
| **充电与结算** | `POST /api/orders/start`、`POST /api/orders/{id}/stop`、`GET /api/orders/my`、`GET /api/orders/{id}/details` | 启动充电（支持预约核销）、停止并触发分时计费扣款、查看分时段账单 |
| **分时电价** | `GET /api/tariffs`、`PUT /api/admin/tariffs` | 查询当前峰谷平电价、管理员更新时段配置。时段字段统一为 `start_minute` / `end_minute`（整数，0–1440）；前端展示时自行转换为 `HH:MM`（`1440` 显示为 `24:00`），提交时转回分钟数 |
| **故障报修** | `POST /api/faults`、`GET /api/admin/faults`、`POST /api/admin/faults/{id}/resolve` | 车主报修（触发桩位变故障）、管理员闭环修复 |
| **演示辅助** | `POST /api/orders/{id}/simulate-stop` | 传入自定义 `mock_end_time` 触发跨时段/跨零点结算演示 |

---

## 6. 多 AI Agent 协同调度方案

按**文件所有权（File Ownership）**严格切分，避免覆盖冲突与接口漂移：

| AI 工具 | 分配角色 | 文件所有权（Owner） | 核心优势 |
| :--- | :--- | :--- | :--- |
| **Claude Code** | **架构主程 & 后端/数据库/Docker 总控** | `docker-compose.yml`、`.env.example`<br>`database/*`、`backend/Dockerfile`<br>`backend/app/*` | 终端上下文整合、Docker + openGauss 现场排错、严格维护三层架构纪律 |
| **GPT Codex** | **核心算法 & 质量测试工程师** | `backend/app/services/billing.py`<br>`backend/tests/*` | 跨零点/尾差对齐/Decimal 精度边界处理，以及多线程并发抢桩压测脚本 |
| **Agy (Gemini 4)** | **前端全栈 & 容器化/文档审计员** | `frontend/*`（含 `Dockerfile` 与 `nginx.conf`）<br>答辩文档与全仓 Review | 长上下文与 UI 审美；读取 `openapi.json` 自动对齐接口，最后通读全仓审计 |

### 协同防冲突规范
1. **契约冻结**：所有 Agent 启动前必须先通读 `PLAN.md`，严禁私自修改表字段与 API 路径。
2. **接口自动对齐**：Claude Code 跑通后端后导出 `http://localhost:8000/openapi.json` 至仓库根目录，Agy 直接基于该文件生成前端 TypeScript 类型与请求层。
3. **开发与交付分离**：开发期可在宿主机直接跑 `uvicorn --reload` 和 `vite`（仅 `db` 跑在 Docker 中）以获最快热重载；Day 2 下午统一切回全 Docker Compose 构建验证。

---

## 7. 48 小时执行排期与最终验收

### Day 1 上午（4h）— 基建与 openGauss 打通
* **负责**：Claude Code
* **任务**：编写 `docker-compose.yml`（先拉起 `db`）与 `.env.example`；解决 `md5/sha256` 认证兼容；编写 `init.sql`、`seed.sql` 及幂等初始化脚本；验证 `psycopg2` 连通性。
* **验收**：Python 脚本连库成功；向 `fault_reports` 插入一条记录后，对应 `piles.status` 自动变为 `FAULT`。

### Day 1 下午（5h）— 后端三层实现 + 计费算法与并发测试
* **负责**：Claude Code（三层主干 + 后台定时任务） + GPT Codex（并行开发 `billing.py` 与 `tests/`）
* **任务**：完成所有 `dao/`、`services/`、`api/` 接口与预约超时释放任务；Codex 完成跨时段/跨零点计费单元测试与 20 线程并发抢同一根桩的压测脚本。
* **验收**：`pytest` 全绿；20 线程并发抢桩结果严格为 **1 成功、19 失败**；导出 `openapi.json`。

### Day 2 上午（5h）— 前端双端界面与 Nginx 封装
* **负责**：Agy (Gemini 4)
* **任务**：基于 `PLAN.md` 与 `openapi.json` 完成：
  * **车主端**：站点/桩位实时状态卡片（绿空闲/黄预约/蓝充电/红故障）、一键预约倒计时、扫码启停充电、分时段账单详情弹窗（含“模拟跨时段结算”演示按钮）、一键报修。
  * **运营端**：顶部统计大盘（读自 `v_station_dashboard`）、电价时段配置表、故障工单处理列表。
  * 编写 `frontend/Dockerfile` 与 `frontend/nginx.conf`。
* **验收**：无 console 报错，前端 3 秒轮询生效，完整 UI 流程可点通。

### Day 2 下午（4h）— 全栈 Docker 焦土测试与答辩收尾
* **负责**：Claude Code（联调修 Bug + `backend/Dockerfile`） + Agy（全仓 Review + 补全课程报告/ER 图）
* **最终验收命令（焦土测试）**：
  ```bash
  docker compose down -v && docker compose up -d --build
  ```
* **答辩演示剧本**：
  1. 等待三容器全部 `healthy`，浏览器访问 `http://localhost:8080`。
  2. 车主 A 预约 1 号桩 $\rightarrow$ 车主 B 抢 1 号桩被拦 $\rightarrow$ 演示超时自动释放。
  3. 车主 A 扫码开始充电 $\rightarrow$ 使用模拟结算跨越平段与谷段（如 `23:00` 到次日 `01:00`） $\rightarrow$ 展示分时段电费+服务费明细与余额扣减。
  4. 车主 A 提交故障报修 $\rightarrow$ 运营端大盘立刻变红（触发器生效） $\rightarrow$ 管理员点击修复 $\rightarrow$ 桩位恢复空闲。