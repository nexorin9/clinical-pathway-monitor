# Clinical Pathway Deviation Real-time Alert System

Model clinical pathways as state machines, real-time judgment of deviations for each order/examination event of inpatients, quantify deviation degree using SPC (Statistical Process Control), trigger graded alerts, and transform quality control from post-hoc review to real-time intervention.

## Core Features

- **Pathway State Machine Engine**: Model clinical pathways as state machines, real-time tracking of patient enrollment, step transitions, and event injection
- **SPC Statistical Process Control**: X-bar chart, I-MR, CUSUM and other SPC methods to quantify deviation degree
- **Multi-level Alert Push**: Automatic determination of INFO/WARNING/CRITICAL/URGENT four-level alerts based on deviation type and score
- **HIS Data Adapter Layer**: Supports MySQL / PostgreSQL dual engines with unified abstraction interface
- **CLI Tools**: init / monitor / query / report four commands, covering initialization, real-time monitoring, status query, report export
- **Web API + Web UI**: REST API for pathway/alert queries, WebSocket real-time push, Gantt chart visualization

## System Architecture

```mermaid
flowchart LR
    subgraph DataSources
        HIS[(HIS Database)]
        MOCK[(Mock Data)]
    end

    subgraph CoreEngine
        ADAPTER[Adapter Layer]
        ETL[ETL Pipeline]
        SM[Pathway State Machine]
        SPC[SPC Engine]
        ALERT[Alert Engine]
    end

    subgraph InterfaceLayer
        CLI[CLI Tools]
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

**Data Flow Description**:

1. **HIS Database** connects via adapter layer (MySQL/PostgreSQL), events processed by ETL pipeline (deduplication, out-of-order alignment)
2. **Pathway State Machine** tracks current step of each inpatient, determines step transitions based on events
3. **SPC Engine** quantifies deviation degree based on statistical process control methods (X-bar/I-MR/CUSUM)
4. **Alert Engine** calculates alert level based on deviation type, score, and pathway stage, triggers corresponding route for alert notification
5. **CLI / API / UI** three interface layers provide unified data query and visualization capabilities

## Installation

### Method 1: pip Install

```bash
pip install -r requirements.txt
```

### Method 2: Docker Run

Use Docker Compose to start the complete environment (including app + MySQL mock HIS):

```bash
# Method 1: Use default .env.docker configuration
docker-compose up --build

# Method 2: Specify env file
docker-compose --env-file .env.docker up --build

# Run in background
docker-compose up --build -d

# View logs
docker-compose logs -f app

# Stop services
docker-compose down
```

**Docker Environment Description**:

| Service | Port | Description |
|---------|------|-------------|
| `app` | 8000 | Clinical Pathway Monitoring System Web API |
| `mock_his` | 3306 | MySQL 8.0 Mock HIS Database |

**First startup will automatically**:

1. Initialize MySQL mock HIS database
2. Execute `python -m src.cli init --force` to initialize application configuration
3. Start Web API service

**Access URLs**:

- Web API: http://localhost:8000/api/docs
- Web UI: http://localhost:8000/ (Alert Dashboard)
- Web UI: http://localhost:8000/pathway_view.html (Patient Pathway Gantt Chart)
- Web UI: http://localhost:8000/alerts.html (Alert History Query)

## Configuration

1. Copy `.env.example` to `.env`, fill in HIS database connection information
2. Configure pathway definition YAML under `configs/pathways/`
3. Configure deviation rules in `configs/rules/deviation_rules.yaml`

### Pathway Definition YAML Format

Clinical pathway definition files are located in `configs/pathways/` directory, using YAML format. Each pathway file corresponds to a clinical pathway standard process for one disease/surgery.

**Basic Structure**:

```yaml
pathway_id: acute_appendicitis       # Pathway unique identifier (English abbreviation)
name: Acute Appendicitis Clinical Pathway  # Pathway Chinese name
disease_code: K35.9                  # ICD-10 disease code
version: '1.0'                        # Pathway version number
description: Applicable to acute appendicitis diagnosis...  # Pathway description
steps:                                # Pathway step list
  - step_id: S1                      # Step unique identifier
    name: Admission Diagnosis and Evaluation  # Step name
    expected_duration_hours: 4        # Expected duration (hours)
    required_actions:                 # Required actions (deviation triggered if missed)
      - Medical history collection
      - Physical examination
      - Blood routine test
      - Urine routine test
      - Abdominal X-ray
    optional_actions:                 # Optional actions
      - Abdominal CT
    max_delay_hours: 6               # Maximum allowed delay (hours), deviation triggered if exceeded
```

**Field Description**:

| Field | Required | Description |
|-------|----------|-------------|
| `pathway_id` | Yes | Pathway unique identifier, English abbreviation recommended |
| `name` | Yes | Pathway Chinese name |
| `disease_code` | Yes | ICD-10 disease code |
| `version` | Yes | Version number, string format like '1.0' |
| `description` | No | Pathway applicable scenario description |
| `steps` | Yes | Step list, at least 1 step |
| `steps[].step_id` | Yes | Step unique identifier, recommended with pathway ID like S1/S2 |
| `steps[].name` | Yes | Step name |
| `steps[].expected_duration_hours` | Yes | Expected duration (hours) |
| `steps[].required_actions` | Yes | Required action list, MISSING_ACTION deviation triggered if missed |
| `steps[].optional_actions` | No | Optional action list |
| `steps[].max_delay_hours` | Yes | Maximum allowed delay, DELAYED deviation triggered if exceeded |

**Preset Pathway Examples**:

- `configs/pathways/acute_appendicitis.yaml` — Acute Appendicitis Laparoscopic Surgery Pathway (5 steps: admission diagnosis → anti-infection → preoperative examination → surgery → postoperative recovery)
- `configs/pathways/natural_delivery.yaml` — Natural Delivery Clinical Pathway (3 steps: labor observation → episiotomy and delivery → postpartum observation)
- `configs/pathways/coronary_intervention.yaml` — Coronary Intervention Surgery Pathway (4 steps: catheterization room preparation → angiography → interventional treatment → postoperative monitoring)

**Mock Data Scenarios**:

`configs/mock/mock_scenarios.yaml` defines 5 mock scenarios for demonstration and testing without real HIS environment:

- `normal_execution` — Normal pathway execution, no deviation
- `delayed_execution` — Step delay deviation
- `skipped_step` — Skipped step deviation
- `missing_action` — Missing required action deviation
- `mixed_deviation` — Mixed deviation

## Usage

### Initialization

```bash
python -m src.cli init --force
```

### Start Real-time Monitoring

```bash
python -m src.cli monitor --interval 30
```

### Query Inpatient Pathway Status

```bash
python -m src.cli query --list
python -m src.cli query --patient-id P12345
```

### Generate Alert Report

```bash
python -m src.cli report --format html --output report.html
python -m src.cli report --format pdf --from 2024-01-01 --to 2024-01-31
```

### Start Web API

```bash
uvicorn web_api.main:app --host 0.0.0.0 --port 8000
```

## CLI Complete Usage Examples

### Global Help

```bash
$ python -m src.cli --help
 Usage: cli.py [OPTIONS] COMMAND [ARGS]...

 Clinical Pathway Deviation Real-time Alert System

 Options:
 --config PATH     Config file path
 --mock            Use mock data instead of real HIS
 --verbose         Verbose output
 --log-level TEXT  Log level (DEBUG/INFO/WARNING/ERROR)
 --version         Show version number
 --help            Show help information

 Commands:
  init     Initialize system (create database, import pathway definitions)
  monitor  Start real-time monitoring mode
  query    Query patient pathway status
  report   Generate alert report
```

### init Command

```bash
$ python -m src.cli init --help
 Usage: cli.py init [OPTIONS]

 Initialize system (create database, import pathway definitions)

 Options:
 --force    Force overwrite existing data
 --help     Show help information
```

### monitor Command

```bash
$ python -m src.cli monitor --help
 Usage: cli.py monitor [OPTIONS]

 Start real-time monitoring mode

 Options:
 --interval INTEGER   Polling interval (seconds), default 30
 --dry-run           Use mock data only
 --help              Show help information
```

### query Command

```bash
$ python -m src.cli query --help
 Usage: cli.py query [OPTIONS]

 Query patient pathway status

 Options:
 --patient-id TEXT   Patient ID
 --list              List all inpatients
 --dept TEXT         Department filter
 --help              Show help information
```

### report Command

```bash
$ python -m src.cli report --help
 Usage: cli.py report [OPTIONS]

 Generate alert report

 Options:
 --output PATH       Output file path
 --format TEXT       Report format (json/csv/html/pdf)
 --from-date TEXT    Start date (YYYY-MM-DD)
 --to-date TEXT      End date (YYYY-MM-DD)
 --dept TEXT         Department filter
 --level TEXT        Alert level filter (INFO/WARNING/CRITICAL/URGENT)
 --help              Show help information
```

## CLI Global Parameters

| Parameter | Description |
|-----------|-------------|
| `--config` | Config file path |
| `--mock` | Use mock data instead of real HIS |
| `--verbose` | Verbose output |
| `--log-level` | Log level (DEBUG/INFO/WARNING/ERROR) |

## Tech Stack

- Python 3.11
- FastAPI + uvicorn
- Flask (partial modules)
- PostgreSQL / MySQL
- ReportLab (PDF export)
- Chart.js (Web visualization)

## API Documentation

After starting the service, access http://localhost:8000/api/docs to view the complete interactive API documentation (Swagger UI).

### Pathway Management

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/pathways` | Get all pathway definitions |
| GET | `/api/pathways/{pathway_id}` | Get specified pathway definition details (including steps) |
| POST | `/api/pathways` | Create or update pathway definition |
| DELETE | `/api/pathways/{pathway_id}` | Delete pathway definition |
| POST | `/api/pathways/import` | Batch import pathway definitions from YAML file |

**Response Example** (GET /api/pathways/acute_appendicitis):

```json
{
  "pathway_id": "acute_appendicitis",
  "name": "Acute Appendicitis Clinical Pathway",
  "disease_code": "K35.9",
  "version": "1.0",
  "description": "Applicable to acute appendicitis diagnosis...",
  "steps": [
    {
      "step_id": "S1",
      "name": "Admission Diagnosis and Evaluation",
      "expected_duration_hours": 4,
      "required_actions": ["Medical history collection", "Physical examination", "Blood routine test"],
      "max_delay_hours": 6
    }
  ],
  "created_at": "2024-01-01T00:00:00",
  "updated_at": "2024-01-01T00:00:00"
}
```

### Patient Management

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/patients` | List all inpatients (supports pagination, department/status filter) |
| GET | `/api/patients/{patient_id}/pathway` | Query specified patient inpatient pathway details |
| GET | `/api/patients/{patient_id}/deviations` | Query specified patient deviation event history |

**Response Example** (GET /api/patients):

```json
{
  "total": 42,
  "limit": 100,
  "offset": 0,
  "patients": [
    {
      "patient_id": "P12345",
      "patient_name": "Zhang San",
      "pathway_id": "acute_appendicitis",
      "current_step_index": 2,
      "status": "in_progress",
      "dept_code": "D001",
      "dept_name": "General Surgery",
      "diagnosis": "Acute Appendicitis",
      "enrolled_at": "2024-01-15T08:00:00",
      "step_started_at": "2024-01-15T14:00:00"
    }
  ]
}
```

### Alert History

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/alerts` | Alert history query (supports multi-dimension filter, pagination) |
| GET | `/api/alerts/stats` | Get alert statistics |
| WS | `/api/ws/alerts` | WebSocket real-time alert push |

**Query Parameters** (GET /api/alerts):

| Parameter | Type | Description |
|-----------|------|-------------|
| `level` | string | Alert level (INFO/WARNING/CRITICAL/URGENT) |
| `pathway_id` | string | Pathway ID |
| `dept_code` | string | Department code |
| `patient_id` | string | Patient ID |
| `deviation_type` | string | Deviation type |
| `from_date` | string | Start date (YYYY-MM-DD) |
| `to_date` | string | End date (YYYY-MM-DD) |
| `page` | int | Page number (default 1) |
| `page_size` | int | Page size (default 20, max 100) |

**Response Example** (GET /api/alerts?level=CRITICAL&page=1):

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
      "patient_name": "Zhang San",
      "pathway_id": "acute_appendicitis",
      "pathway_name": "Acute Appendicitis Clinical Pathway",
      "step_id": "S2",
      "deviation_type": "DELAYED",
      "deviation_type_cn": "Delayed",
      "deviation_degree": 0.75,
      "spc_score": 72.5,
      "detected_at": "2024-01-15T18:30:00",
      "description": "Anti-infection treatment step timeout 4 hours",
      "suggested_action": "Immediately evaluate patient condition, consider adjusting antibiotic regimen",
      "alert_level": "CRITICAL",
      "alert_level_cn": "Critical",
      "dept_code": "D001",
      "dept_name": "General Surgery"
    }
  ]
}
```

### Statistics Overview

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/stats/department` | Department-wise current deviation statistics |
| GET | `/api/stats/overview` | Global alert statistics overview |
| GET | `/api/stats/trends` | Alert trend statistics (supports day filter) |

**Response Example** (GET /api/stats/overview):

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

### Health Check

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/health` | Health check (returns service status) |
| GET | `/api/health/ready` | Readiness check (dependencies ready) |
| GET | `/api/health/live` | Liveness check (service alive) |

### WebSocket Usage

JavaScript client connection example:

```javascript
// Establish WebSocket connection
const ws = new WebSocket('ws://localhost:8000/api/ws/alerts');

ws.onopen = () => {
    console.log('WebSocket connection established');
    // Can send ping to keep connection alive
    ws.send('ping');
};

ws.onmessage = (event) => {
    const alert = JSON.parse(event.data);
    console.log('New alert received:', alert);
    // alert_level_cn: "Critical" / "Warning" / "Info" / "Urgent"
    // deviation_type_cn: "Delayed" / "Skipped Step" / "Missing Action" / "Extra Action" / "Wrong Order"
};

ws.onclose = () => {
    console.log('WebSocket connection closed');
};
```

## FAQ

### Common Configuration Issues

**Q: How to specify config file path?**

```bash
python -m src.cli --config /path/to/config.yaml monitor
```

**Q: How to switch to mock data instead of real HIS?**

```bash
python -m src.cli --mock monitor
```

**Q: Database connection failed in Docker environment?**

Ensure `HIS_DB_HOST` in `.env.docker` matches the service name in docker-compose.yml (`mock_his`).

### Data Permission Issues

**Q: Database connection prompts insufficient permissions?**

Check if database username/password in `.env` is correct, or confirm if that user has access to the corresponding database.

**Q: How to limit alert notification recipients?**

Edit department-role mapping in `configs/alerts/routing_rules.yaml`, adjust `alert_recipients` list.

### Pathway Definition Format Issues

**Q: Error when pathway YAML is missing required fields?**

System validates required fields of pathway definition during startup. Required fields include: `pathway_id`, `name`, `disease_code`, `version`, `steps`. Please check if YAML format is correct.

**Q: How to create new pathway definition for custom disease?**

1. Reference format in `configs/pathways/acute_appendicitis.yaml`
2. Create new YAML file in `configs/pathways/` directory
3. Execute `python -m src.cli init --force` to re-import

### SPC Parameter Adjustment

**Q: SPC control limit calculation is inaccurate?**

Ensure sufficient historical data (at least 20 data points recommended), or adjust SPC parameters in `configs/rules/deviation_rules.yaml`.

**Q: How to lower/increase alert sensitivity?**

Adjust `score_thresholds` of corresponding deviation rules in `configs/rules/deviation_rules.yaml`.

## Testing

### Run All Tests

```bash
pytest
```

### Run Tests with Coverage Report

```bash
# Terminal coverage output
pytest --cov=src --cov-report=term-missing

# HTML coverage report (generates htmlcov/ directory)
pytest --cov=src --cov-report=html

# XML coverage report (generates coverage.xml, can use with Codecov)
pytest --cov=src --cov-report=xml
```

### Run Specific Tests

```bash
# Run unit tests only (skip slow tests)
pytest -m "unit"

# Run specific test file
pytest tests/test_config.py

# Run specific test class
pytest tests/test_config.py::TestDatabaseConfig

# Run specific test function
pytest tests/test_config.py::TestDatabaseConfig::test_default_values
```

### Test Markers Description

| Marker | Description |
|--------|-------------|
| `unit` | Unit tests |
| `integration` | Integration tests |
| `e2e` | End-to-end tests |
| `slow` | Slow tests (can skip with `-m "not slow"`) |
| `db` | Tests requiring database |
| `mock` | Tests using mock data |

### Test Data Factory

Project provides `tests/factories.py` test data factory for convenient test case writing:

```python
from tests.factories import PathwayFactory, PatientFactory, EventFactory, DeviationFactory

# Create test pathway
pathway = PathwayFactory.build(name="Test Pathway")

# Create test patient
patient = PatientFactory.build(pathway_id=pathway.pathway_id, current_step_index=1)

# Create test event
event = EventFactory.build(event_type=EventType.LAB_COMPLETED, step_id="S1")

# Create deviation event
deviation = DeviationFactory.build_delayed(patient_id="P12345", spc_score=65.0)
```

### flake8 Code Check

```bash
pip install flake8
flake8 src tests --count --max-line-length=120 --statistics
```

## Project Structure

```
clinical-pathway-monitor/
├── src/
│   ├── adapters/      # HIS Data Adapter Layer
│   ├── alerts/        # Alert Engine
│   ├── cli/           # CLI Commands
│   ├── engine/        # State Machine + SPC Engine
│   ├── models/        # Data Models
│   ├── sync/          # ETL Pipeline
│   └── export/        # Report Export
├── web_api/           # FastAPI REST API
├── web_ui/            # Web Visualization Interface
├── configs/           # Pathway Definitions + Rule Configuration
├── tests/             # Test Suite
│   ├── conftest.py    # pytest fixtures
│   └── factories.py   # Test Data Factory
└── .github/
    └── workflows/
        └── ci.yml     # GitHub Actions CI Configuration
```

## License

MIT

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
