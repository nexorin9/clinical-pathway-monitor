# 贡献指南

感谢您对临床路径偏离实时预警系统的关注！欢迎提交 Issue 和 Pull Request。

## 开发环境设置

### 1. 克隆代码

```bash
git clone <repository-url>
cd clinical-pathway-monitor
```

### 2. 创建虚拟环境

```bash
python -m venv venv
source venv/bin/activate  # Linux/macOS
# 或
.\venv\Scripts\activate   # Windows
```

### 3. 安装依赖

```bash
pip install -r requirements.txt
```

### 4. 运行测试

```bash
# 运行所有测试
pytest

# 运行测试并查看覆盖率
pytest --cov=src --cov-report=term-missing

# 只运行单元测试
pytest -m "unit"
```

## 代码风格

本项目使用以下代码规范：

- **Python**：遵循 PEP 8，使用 `flake8` 检查
- **最大行长**：120 字符
- **缩进**：4 空格

### flake8 检查

```bash
flake8 src tests --count --max-line-length=120 --statistics
```

### 格式化建议

```bash
# 安装格式化工具（可选）
pip install black isort

# 自动格式化代码
black src tests
isort src tests
```

## 分支管理

- `main`：稳定发布分支
- `develop`：开发分支
- Feature 分支：`feature/<功能名>`
- Bugfix 分支：`fix/<问题描述>`

## 提交规范

### Commit Message 格式

```
<type>: <subject>

<body>
```

**Type 类型**：

- `feat`：新功能
- `fix`：Bug 修复
- `docs`：文档更新
- `style`：代码格式（不影响功能）
- `refactor`：重构
- `test`：测试相关
- `chore`：构建/工具变更

**示例**：

```
feat: 添加冠状动脉介入手术路径定义

- 新增导管室准备、造影、介入治疗、术后监护四个步骤
- 添加相应的偏离规则配置
```

## 测试要求

### 覆盖率要求

- **整体覆盖率**：`≥80%`
- **核心模块**（state_machine、spc_engine、rules）：`≥90%`

### 测试分类

| 标记 | 说明 |
|------|------|
| `unit` | 单元测试 |
| `integration` | 集成测试 |
| `e2e` | 端到端测试 |
| `slow` | 慢速测试 |
| `db` | 需要数据库的测试 |
| `mock` | 使用模拟数据的测试 |

### 测试数据工厂

使用 `tests/factories.py` 中的工厂类创建测试数据：

```python
from tests.factories import PathwayFactory, PatientFactory, EventFactory, DeviationFactory

# 创建测试路径
pathway = PathwayFactory.build(name="测试路径")

# 创建测试病人
patient = PatientFactory.build(pathway_id=pathway.pathway_id, current_step_index=1)

# 创建测试事件
event = EventFactory.build(event_type=EventType.LAB_COMPLETED, step_id="S1")
```

## Pull Request 流程

1. **Fork 仓库**到您的账户
2. **创建 Feature 分支**：`git checkout -b feature/your-feature-name`
3. **编写代码和测试**
4. **确保所有测试通过**：`pytest`
5. **确保覆盖率达标**：`pytest --cov=src --cov-report=term-missing`
6. **提交代码**：`git commit -m "feat: 添加新功能"`
7. **推送到您的 Fork**：`git push origin feature/your-feature-name`
8. **创建 Pull Request**，描述变更内容

### PR 描述模板

```markdown
## 变更描述

简要说明本次变更的内容和目的。

## 变更类型

- [ ] 新功能 (feat)
- [ ] Bug 修复 (fix)
- [ ] 文档更新 (docs)
- [ ] 代码重构 (refactor)
- [ ] 测试相关 (test)
- [ ] 其他变更 (chore)

## 测试验证

- [ ] 本地测试通过
- [ ] 覆盖率未下降
- [ ] 新增测试用例

## 相关 Issue

Fixes #(issue-number)
```

## 添加新的临床路径

1. 在 `configs/pathways/` 创建新的 YAML 文件
2. 参考现有路径定义格式
3. 执行 `python -m src.cli init --force` 导入
4. 添加对应的单元测试

## 添加新的偏离规则

1. 编辑 `configs/rules/deviation_rules.yaml`
2. 添加新规则配置
3. 在 `tests/test_rules.py` 添加对应测试

## 报告问题

请在 GitHub Issues 中报告：

- Bug 描述（含复现步骤）
- 环境信息（Python 版本、操作系统）
- 相关日志和截图

## 许可证

贡献的代码将采用与项目相同的 MIT 许可证。
