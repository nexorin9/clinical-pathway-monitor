# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0-alpha] - 2024-01-01

### Added

- **路径状态机引擎**：将临床路径建模为状态机，实时跟踪病人入组、步骤流转、事件注入
- **SPC 统计过程控制**：X-bar chart、I-MR 图、CUSUM 累积和控制图，输出 0-100 偏离分数
- **多级预警推送**：基于偏离类型和分数自动判定 INFO/WARNING/CRITICAL/URGENT 四级预警
- **HIS 数据适配层**：
  - 支持 MySQL / PostgreSQL 双引擎
  - 提供统一抽象接口 `HisDataAdapter`
  - 连接池管理与健康检查
  - 增量轮询调度器
- **ETL 管线**：
  - 基于 event_id 的滑动窗口去重
  - 时间窗口乱序对齐
  - PathwayInstanceManager 内存缓存管理
- **模拟数据生成器**：5 种预定义场景（正常/延迟/跳步骤/漏做/混合偏离）
- **CLI 工具**：
  - `init` 命令：初始化数据库与路径定义
  - `monitor` 命令：实时监控预警（含彩色输出）
  - `query` 命令：查询病人路径状态
  - `report` 命令：导出 JSON/CSV/HTML/PDF 报告
- **Web API（FastAPI）**：
  - 路径定义 CRUD
  - 病人管理（含路径详情、偏离历史）
  - 预警历史查询（多维度筛选、分页）
  - WebSocket 实时预警推送
  - 科室统计与全局概览
- **Web UI**：
  - 预警仪表盘（统计卡片 + Chart.js 图表 + WebSocket 实时更新）
  - 病人路径甘特图（Canvas 渲染）
  - 预警历史查询页面（筛选 + 分页 + CSV 导出）
- **Docker 支持**：docker-compose 完整环境 + MySQL mock HIS
- **测试框架**：443 个测试用例，覆盖率 >80%
- **CI/CD**：GitHub Actions 双平台 CI

### Predefined Clinical Pathways

- 急性阑尾炎临床路径（5 步）
- 顺产临床路径（3 步）
- 冠状动脉介入手术路径（4 步）

### Deviation Types

- `SKIP_STEP` - 跳步骤
- `DELAYED` - 延迟
- `MISSING_ACTION` - 漏做
- `EXTRA_ACTION` - 多做
- `WRONG_SEQUENCE` - 顺序错误
