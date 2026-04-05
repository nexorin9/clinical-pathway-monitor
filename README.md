# 临床路径偏离实时预警系统

将临床路径建模为状态机，对在院病人每一次医嘱/检查事件实时判断是否偏离，用 SPC（统计过程控制）量化偏离程度，触发分级预警，把质控从事后查核变为事中干预。

## 核心功能

- **路径状态机引擎**：将临床路径建模为状态机，实时跟踪病人入组、步骤流转、事件注入
- **SPC 统计过程控制**：X-bar chart、I-MR、CUSUM 等多种 SPC 方法量化偏离程度
- **多级预警推送**：基于偏离类型和分数自动判定 INFO/WARNING/CRITICAL/URGENT 四级预警
- **HIS 数据适配层**：支持 MySQL / PostgreSQL 双引擎，提供统一抽象接口
- **CLI 工具**：init / monitor / query / report 四个命令，覆盖初始化、实时监控、状态查询、报告导出
- **Web API + Web UI**：REST API 查询路径/预警，WebSocket 实时推送，甘特图可视化

## 系统架构

```mermaid
flowchart LR
    subgraph 数据源
        HIS[(HIS 数据库)]
        MOCK[(模拟数据)]
    end

    subgraph 核心引擎
        ADAPTER[适配器层]
        ETL[ETL 管线]
        SM[路径状态机]
        SPC[SPC 引擎]
        ALERT[预警引擎]
    end

    subgraph 接口层
        CLI[CLI 工具]
        API[Web API]
        UI[Web UI]
    end

    HIS --> ADAPTER
    MOCK --> ADAPTER
    ADAPTER --> ETL
    ETL --> SM
    SM --> SPC
    SPC --> ALERT
    ALERT --> CLI
    ALERT --> API
    API --> UI

    style HIS fill:#e1f5fe
    style MOCK fill:#fff3e0
    style ADAPTER fill:#e8f5e9
    style ETL fill:#e8f5e9
    style SM fill:#fff8e1
    style SPC fill:#fff8e1
    style ALERT fill:#fce4ec
    style CLI fill:#f3e5f5
    style API fill:#f3e5f5
    style UI fill:#f3e5f5
```

**数据流向说明**：

1. **HIS 数据库** 通过适配器层（MySQL/PostgreSQL）接入，事件经 ETL 管线（去重、乱序对齐）处理
2. **路径状态机** 跟踪每个在院病人的当前步骤，根据事件判断步骤流转
3. **SPC 引擎** 基于统计过程控制方法（X-bar/I-MR/CUSUM）量化偏离程度
4. **预警引擎** 综合偏离类型、分数、路径阶段计算预警级别，触发对应路由的预警通知
5. **CLI / API / UI** 三个接口层提供统一的数据查询和可视化能力

## 安装

### 方式一：pip 安装

```bash
pip install -r requirements.txt
```

### 方式二：Docker 运行

使用 Docker Compose 启动完整环境（包含应用 + MySQL mock HIS）：

```bash
# 方式一：使用默认 .env.docker 配置
docker-compose up --build

# 方式二：指定环境变量文件
docker-compose --env-file .env.docker up --build

# 后台运行
docker-compose up --build -d

# 查看日志
docker-compose logs -f app

# 停止服务
docker-compose down
```

**Docker 环境说明**：

| 服务 | 端口 | 说明 |
|------|------|------|
| `app` | 8000 | 临床路径监控系统 Web API |
| `mock_his` | 3306 | MySQL 8.0 模拟 HIS 数据库 |

**首次启动会自动**：
1. 初始化 MySQL mock HIS 数据库
2. 执行 `python -m src.cli init --force` 初始化应用配置
3. 启动 Web API 服务

**访问地址**：
- Web API：http://localhost:8000/api/docs
- Web UI：http://localhost:8000/（预警仪表盘）
- Web UI：http://localhost:8000/pathway_view.html（病人路径甘特图）
- Web UI：http://localhost:8000/alerts.html（预警历史查询）

## 配置

1. 复制 `.env.example` 为 `.env`，填入 HIS 数据库连接信息
2. 配置 `configs/pathways/` 下的路径定义 YAML
3. 配置 `configs/rules/deviation_rules.yaml` 中的偏离规则

### 路径定义 YAML 格式说明

临床路径定义文件位于 `configs/pathways/` 目录，采用 YAML 格式。每个路径文件对应一种疾病/手术的临床路径标准流程。

**基本结构**：

```yaml
pathway_id: acute_appendicitis       # 路径唯一标识（英文缩写）
name: 急性阑尾炎临床路径              # 路径中文名称
disease_code: K35.9                  # ICD-10 疾病编码
version: '1.0'                        # 路径版本号
description: 适用于急性阑尾炎诊断...   # 路径描述
steps:                                # 路径步骤列表
  - step_id: S1                      # 步骤唯一标识
    name: 入院诊断与评估              # 步骤名称
    expected_duration_hours: 4        # 预期持续时间（小时）
    required_actions:                 # 必需操作（若有遗漏则触发偏离）
      - 病史采集
      - 体格检查
      - 血常规
      - 尿常规
      - 腹部立位平片
    optional_actions:                 # 可选操作
      - 腹部CT
    max_delay_hours: 6               # 最大允许延迟（小时），超出则触发延迟偏离
```

**字段说明**：

| 字段 | 必填 | 说明 |
|------|------|------|
| `pathway_id` | 是 | 路径唯一标识，建议使用英文缩写 |
| `name` | 是 | 路径中文名称 |
| `disease_code` | 是 | ICD-10 疾病编码 |
| `version` | 是 | 版本号，格式为字符串如 '1.0' |
| `description` | 否 | 路径适用场景描述 |
| `steps` | 是 | 步骤列表，至少包含 1 个步骤 |
| `steps[].step_id` | 是 | 步骤唯一标识，建议与路径 ID 配合如 S1/S2 |
| `steps[].name` | 是 | 步骤名称 |
| `steps[].expected_duration_hours` | 是 | 预期持续时间（小时） |
| `steps[].required_actions` | 是 | 必需操作列表，遗漏则触发 MISSING_ACTION 偏离 |
| `steps[].optional_actions` | 否 | 可选操作列表 |
| `steps[].max_delay_hours` | 是 | 最大允许延迟，超出则触发 DELAYED 偏离 |

**预置路径示例**：

- `configs/pathways/acute_appendicitis.yaml` — 急性阑尾炎腹腔镜手术路径（5 步：入院诊断→抗感染→术前检查→手术→术后恢复）
- `configs/pathways/natural_delivery.yaml` — 顺产临床路径（3 步：临产观察→会阴侧切与接生→产后观察）
- `configs/pathways/coronary_intervention.yaml` — 冠状动脉介入手术路径（4 步：导管室准备→造影→介入治疗→术后监护）

**模拟数据场景**：

`configs/mock/mock_scenarios.yaml` 定义了 5 种模拟场景，用于无真实 HIS 环境时的演示和测试：
- `normal_execution` — 正常路径执行，无偏离
- `delayed_execution` — 步骤延迟偏离
- `skipped_step` — 跳步骤偏离
- `missing_action` — 漏做必需操作偏离
- `mixed_deviation` — 混合偏离

## 使用

### 初始化

```bash
python -m src.cli init --force
```

### 启动实时监控

```bash
python -m src.cli monitor --interval 30
```

### 查询在院病人路径状态

```bash
python -m src.cli query --list
python -m src.cli query --patient-id P12345
```

### 生成预警报告

```bash
python -m src.cli report --format html --output report.html
python -m src.cli report --format pdf --from 2024-01-01 --to 2024-01-31
```

### 启动 Web API

```bash
uvicorn web_api.main:app --host 0.0.0.0 --port 8000
```

## CLI 完整使用示例

### 全局帮助

```bash
$ python -m src.cli --help
 Usage: cli.py [OPTIONS] COMMAND [ARGS]...

 临床路径偏离实时预警系统

 Options:
 --config PATH     配置文件路径
 --mock            使用模拟数据而非真实 HIS
 --verbose         详细输出
 --log-level TEXT  日志级别 (DEBUG/INFO/WARNING/ERROR)
 --version         显示版本号
 --help            显示帮助信息

 Commands:
  init     初始化系统（创建数据库、导入路径定义）
  monitor  启动实时监控模式
  query    查询病人路径状态
  report   生成预警报告
```

### init 命令

```bash
$ python -m src.cli init --help
 Usage: cli.py init [OPTIONS]

 初始化系统（创建数据库、导入路径定义）

 Options:
 --force    强制覆盖已有数据
 --help     显示帮助信息
```

### monitor 命令

```bash
$ python -m src.cli monitor --help
 Usage: cli.py monitor [OPTIONS]

 启动实时监控模式

 Options:
 --interval INTEGER   轮询间隔（秒），默认 30
 --dry-run           仅使用模拟数据
 --help              显示帮助信息
```

### query 命令

```bash
$ python -m src.cli query --help
 Usage: cli.py query [OPTIONS]

 查询病人路径状态

 Options:
 --patient-id TEXT   病人ID
 --list              列出所有在院病人
 --dept TEXT         科室筛选
 --help              显示帮助信息
```

### report 命令

```bash
$ python -m src.cli report --help
 Usage: cli.py report [OPTIONS]

 生成预警报告

 Options:
 --output PATH       输出文件路径
 --format TEXT       报告格式 (json/csv/html/pdf)
 --from-date TEXT    开始日期 (YYYY-MM-DD)
 --to-date TEXT      结束日期 (YYYY-MM-DD)
 --dept TEXT         科室筛选
 --level TEXT        预警级别筛选 (INFO/WARNING/CRITICAL/URGENT)
 --help              显示帮助信息
```

## CLI 全局参数

| 参数 | 说明 |
|------|------|
| `--config` | 配置文件路径 |
| `--mock` | 使用模拟数据而非真实 HIS |
| `--verbose` | 详细输出 |
| `--log-level` | 日志级别 (DEBUG/INFO/WARNING/ERROR) |

## 技术栈

- Python 3.11
- FastAPI + uvicorn
- Flask（部分模块）
- PostgreSQL / MySQL
- ReportLab（PDF 导出）
- Chart.js（Web 可视化）

## API 文档

启动服务后访问 http://localhost:8000/api/docs 查看完整的交互式 API 文档（Swagger UI）。

### 路径管理

| 方法 | 端点 | 说明 |
|------|------|------|
| GET | `/api/pathways` | 获取所有路径定义列表 |
| GET | `/api/pathways/{pathway_id}` | 获取指定路径定义详情（含步骤） |
| POST | `/api/pathways` | 创建或更新路径定义 |
| DELETE | `/api/pathways/{pathway_id}` | 删除路径定义 |
| POST | `/api/pathways/import` | 从 YAML 文件批量导入路径定义 |

**响应示例**（GET /api/pathways/acute_appendicitis）：

```json
{
  "pathway_id": "acute_appendicitis",
  "name": "急性阑尾炎临床路径",
  "disease_code": "K35.9",
  "version": "1.0",
  "description": "适用于急性阑尾炎诊断...",
  "steps": [
    {
      "step_id": "S1",
      "name": "入院诊断与评估",
      "expected_duration_hours": 4,
      "required_actions": ["病史采集", "体格检查", "血常规"],
      "max_delay_hours": 6
    }
  ],
  "created_at": "2024-01-01T00:00:00",
  "updated_at": "2024-01-01T00:00:00"
}
```

### 病人管理

| 方法 | 端点 | 说明 |
|------|------|------|
| GET | `/api/patients` | 列出所有在院病人（支持分页、科室/状态筛选） |
| GET | `/api/patients/{patient_id}/pathway` | 查询指定病人在院路径详情 |
| GET | `/api/patients/{patient_id}/deviations` | 查询指定病人的偏离事件历史 |

**响应示例**（GET /api/patients）：

```json
{
  "total": 42,
  "limit": 100,
  "offset": 0,
  "patients": [
    {
      "patient_id": "P12345",
      "patient_name": "张三",
      "pathway_id": "acute_appendicitis",
      "current_step_index": 2,
      "status": "in_progress",
      "dept_code": "D001",
      "dept_name": "普外科",
      "diagnosis": "急性阑尾炎",
      "enrolled_at": "2024-01-15T08:00:00",
      "step_started_at": "2024-01-15T14:00:00"
    }
  ]
}
```

### 预警历史

| 方法 | 端点 | 说明 |
|------|------|------|
| GET | `/api/alerts` | 预警历史查询（支持多维度筛选、分页） |
| GET | `/api/alerts/stats` | 获取预警统计信息 |
| WS | `/api/ws/alerts` | WebSocket 实时预警推送 |

**查询参数**（GET /api/alerts）：

| 参数 | 类型 | 说明 |
|------|------|------|
| `level` | string | 预警级别 (INFO/WARNING/CRITICAL/URGENT) |
| `pathway_id` | string | 路径ID |
| `dept_code` | string | 科室编码 |
| `patient_id` | string | 病人ID |
| `deviation_type` | string | 偏离类型 |
| `from_date` | string | 开始日期 (YYYY-MM-DD) |
| `to_date` | string | 结束日期 (YYYY-MM-DD) |
| `page` | int | 页码（默认 1） |
| `page_size` | int | 每页数量（默认 20，最大 100） |

**响应示例**（GET /api/alerts?level=CRITICAL&page=1）：

```json
{
  "total": 15,
  "page": 1,
  "page_size": 20,
  "total_pages": 1,
  "alerts": [
    {
      "event_id": "DEV20240115001",
      "patient_id": "P12345",
      "patient_name": "张三",
      "pathway_id": "acute_appendicitis",
      "pathway_name": "急性阑尾炎临床路径",
      "step_id": "S2",
      "deviation_type": "DELAYED",
      "deviation_type_cn": "延迟",
      "deviation_degree": 0.75,
      "spc_score": 72.5,
      "detected_at": "2024-01-15T18:30:00",
      "description": "抗感染治疗步骤超时 4 小时",
      "suggested_action": "立即评估病情，考虑调整抗生素方案",
      "alert_level": "CRITICAL",
      "alert_level_cn": "严重",
      "dept_code": "D001",
      "dept_name": "普外科"
    }
  ]
}
```

### 统计概览

| 方法 | 端点 | 说明 |
|------|------|------|
| GET | `/api/stats/department` | 各科室当前偏离统计概览 |
| GET | `/api/stats/overview` | 全局预警统计概览 |
| GET | `/api/stats/trends` | 预警趋势统计（支持按天数筛选） |

**响应示例**（GET /api/stats/overview）：

```json
{
  "patients": {
    "total": 156,
    "active": 42,
    "by_status": {
      "enrolled": 38,
      "in_progress": 4,
      "completed": 98,
      "discharged": 16
    }
  },
  "pathways": {
    "total": 3
  },
  "alerts": {
    "today": 12,
    "this_week": 67,
    "today_by_level": {
      "INFO": 5,
      "WARNING": 4,
      "CRITICAL": 2,
      "URGENT": 1
    },
    "today_by_type": {
      "DELAYED": 6,
      "SKIP_STEP": 3,
      "MISSING_ACTION": 3
    },
    "avg_spc_score": 58.3,
    "spc_distribution": {
      "INFO": 5,
      "WARNING": 4,
      "CRITICAL": 2,
      "URGENT": 1
    }
  }
}
```

### 健康检查

| 方法 | 端点 | 说明 |
|------|------|------|
| GET | `/api/health` | 健康检查（返回服务状态） |
| GET | `/api/health/ready` | 就绪检查（依赖是否就绪） |
| GET | `/api/health/live` | 存活检查（服务是否存活） |

### WebSocket 使用方法

JavaScript 客户端连接示例：

```javascript
// 建立 WebSocket 连接
const ws = new WebSocket('ws://localhost:8000/api/ws/alerts');

ws.onopen = () => {
    console.log('WebSocket 连接已建立');
    // 可发送 ping 保持连接
    ws.send('ping');
};

ws.onmessage = (event) => {
    const alert = JSON.parse(event.data);
    console.log('收到新预警:', alert);
    // alert_level_cn: "严重" / "警告" / "提示" / "紧急"
    // deviation_type_cn: "延迟" / "跳步骤" / "漏做" / "多做" / "顺序错误"
};

ws.onclose = () => {
    console.log('WebSocket 连接已关闭');
};
```

## FAQ

### 常见配置问题

**Q: 配置文件路径如何指定？**

```bash
python -m src.cli --config /path/to/config.yaml monitor
```

**Q: 如何切换使用模拟数据而非真实 HIS？**

```bash
python -m src.cli --mock monitor
```

**Q: Docker 环境下数据库连接失败？**

确保 `.env.docker` 中的 `HIS_DB_HOST` 与 docker-compose.yml 中的服务名一致（`mock_his`）。

### 数据权限问题

**Q: 数据库连接提示权限不足？**

检查 `.env` 中的数据库用户名/密码是否正确，或确认该用户是否有对应数据库的访问权限。

**Q: 如何限制预警通知的接收范围？**

编辑 `configs/alerts/routing_rules.yaml` 中的科室-角色映射，调整 `alert_recipients` 列表。

### 路径定义格式问题

**Q: 路径 YAML 缺少必需字段时报错？**

系统启动时会校验路径定义的必填字段。必填字段包括：`pathway_id`、`name`、`disease_code`、`version`、`steps`。请检查 YAML 格式是否正确。

**Q: 如何为自定义疾病创建新的路径定义？**

1. 参考 `configs/pathways/acute_appendicitis.yaml` 格式
2. 在 `configs/pathways/` 目录下创建新的 YAML 文件
3. 执行 `python -m src.cli init --force` 重新导入

### SPC 参数调整

**Q: SPC 控制限计算不准确？**

确保有足够的历史数据（建议至少 20 个数据点），或在 `configs/rules/deviation_rules.yaml` 中调整 SPC 参数。

**Q: 如何降低/提高预警敏感度？**

调整 `configs/rules/deviation_rules.yaml` 中对应偏离规则的 `score_thresholds` 阈值。

## 测试

### 运行所有测试

```bash
pytest
```

### 运行测试并生成覆盖率报告

```bash
# 终端覆盖率输出
pytest --cov=src --cov-report=term-missing

# HTML 覆盖率报告（生成 htmlcov/ 目录）
pytest --cov=src --cov-report=html

# XML 覆盖率报告（生成 coverage.xml，可配合 Codecov 使用）
pytest --cov=src --cov-report=xml
```

### 运行特定测试

```bash
# 只运行单元测试（跳过慢速测试）
pytest -m "unit"

# 只运行某个测试文件
pytest tests/test_config.py

# 运行某个测试类
pytest tests/test_config.py::TestDatabaseConfig

# 运行某个测试函数
pytest tests/test_config.py::TestDatabaseConfig::test_default_values
```

### 测试标记说明

| 标记 | 说明 |
|------|------|
| `unit` | 单元测试 |
| `integration` | 集成测试 |
| `e2e` | 端到端测试 |
| `slow` | 慢速测试（可配合 `-m "not slow"` 跳过） |
| `db` | 需要数据库的测试 |
| `mock` | 使用模拟数据的测试 |

### 测试数据工厂

项目提供 `tests/factories.py` 测试数据工厂，方便编写测试用例：

```python
from tests.factories import PathwayFactory, PatientFactory, EventFactory, DeviationFactory

# 创建测试路径
pathway = PathwayFactory.build(name="测试路径")

# 创建测试病人
patient = PatientFactory.build(pathway_id=pathway.pathway_id, current_step_index=1)

# 创建测试事件
event = EventFactory.build(event_type=EventType.LAB_COMPLETED, step_id="S1")

# 创建偏离事件
deviation = DeviationFactory.build_delayed(patient_id="P12345", spc_score=65.0)
```

### flake8 代码检查

```bash
pip install flake8
flake8 src tests --count --max-line-length=120 --statistics
```

## 项目结构

```
clinical-pathway-monitor/
├── src/
│   ├── adapters/      # HIS 数据适配层
│   ├── alerts/        # 预警引擎
│   ├── cli/           # CLI 命令
│   ├── engine/        # 状态机 + SPC 引擎
│   ├── models/        # 数据模型
│   ├── sync/          # ETL 管线
│   └── export/        # 报告导出
├── web_api/           # FastAPI REST API
├── web_ui/            # Web 可视化界面
├── configs/           # 路径定义 + 规则配置
├── tests/             # 测试套件
│   ├── conftest.py    # pytest fixtures
│   └── factories.py   # 测试数据工厂
└── .github/
    └── workflows/
        └── ci.yml     # GitHub Actions CI 配置
```

## License

MIT

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
