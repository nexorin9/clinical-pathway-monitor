"""
CLI init 命令
实现：Task #15
初始化临床路径监控系统：加载路径定义、初始化 SQLite 数据库、验证安装环境
"""
import os
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

import click
import yaml


class InitError(Exception):
    """初始化异常"""
    pass


def get_project_root() -> Path:
    """获取项目根目录"""
    # 从 cli.py 的位置推断项目根目录
    cli_path = Path(__file__).resolve()
    # src/cli/commands/init_cmd.py -> 项目根目录
    project_root = cli_path.parent.parent.parent.parent
    return project_root


def ensure_data_directory(project_root: Path) -> Path:
    """确保 data 目录存在，返回 data 目录路径"""
    data_dir = project_root / "data"
    data_dir.mkdir(exist_ok=True)
    return data_dir


def get_database_path(project_root: Path) -> Path:
    """获取数据库路径"""
    return project_root / "data" / "pathways.db"


def get_pathways_config_dir(project_root: Path) -> Path:
    """获取路径配置目录"""
    return project_root / "configs" / "pathways"


def get_rules_config_path(project_root: Path) -> Path:
    """获取规则配置路径"""
    return project_root / "configs" / "rules" / "deviation_rules.yaml"


def verify_installation(project_root: Path) -> Dict[str, Any]:
    """
    验证安装环境

    Returns:
        验证结果字典，包含各检查项状态

    Raises:
        InitError: 验证失败时抛出
    """
    results = {
        "data_dir": False,
        "configs_dir": False,
        "rules_config": False,
        "pathways_dir": False,
        "pathways_found": False,
        "rules_found": False,
    }

    # 检查 data 目录（init 会创建，所以只检查父目录是否可写）
    data_dir = project_root / "data"
    if data_dir.exists():
        results["data_dir"] = True
    elif data_dir.parent.exists() and os.access(data_dir.parent, os.W_OK):
        # data 目录不存在但父目录可写，init 可以创建它
        results["data_dir"] = True
    else:
        raise InitError(f"数据目录无法创建: {data_dir}")

    # 检查 configs 目录
    configs_dir = project_root / "configs"
    if configs_dir.exists() and configs_dir.is_dir():
        results["configs_dir"] = True
    else:
        raise InitError(f"配置目录不存在: {configs_dir}")

    # 检查规则配置文件
    rules_config = get_rules_config_path(project_root)
    if rules_config.exists():
        results["rules_config"] = True
        results["rules_found"] = True
    else:
        raise InitError(f"规则配置文件不存在: {rules_config}")

    # 检查路径配置目录
    pathways_dir = get_pathways_config_dir(project_root)
    if pathways_dir.exists() and pathways_dir.is_dir():
        results["pathways_dir"] = True
        # 检查是否有 YAML 文件
        yaml_files = list(pathways_dir.glob("*.yaml")) + list(pathways_dir.glob("*.yml"))
        if yaml_files:
            results["pathways_found"] = True
    else:
        # 路径配置目录不存在，创建一个空的
        pathways_dir.mkdir(parents=True, exist_ok=True)
        results["pathways_dir"] = True
        click.echo(f"  警告: 路径配置目录为空，将创建示例路径定义")

    return results


def create_database(db_path: Path) -> None:
    """
    创建 SQLite 数据库表结构

    Tables:
        - pathway_definitions: 临床路径定义
        - deviation_rules: 偏离规则配置
        - patients: 病人表（快照）
        - deviation_events: 偏离事件表（历史）
        - system_config: 系统配置表
    """
    # 确保父目录存在
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # 路径定义表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS pathway_definitions (
            pathway_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            disease_code TEXT,
            version TEXT DEFAULT '1.0',
            description TEXT,
            steps_json TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 偏离规则表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS deviation_rules (
            rule_id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            deviation_type TEXT NOT NULL,
            trigger_conditions_json TEXT NOT NULL,
            default_level TEXT,
            default_dept_codes_json TEXT,
            enabled INTEGER DEFAULT 1,
            description TEXT,
            version TEXT DEFAULT '1.0',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 病人快照表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS patients (
            patient_id TEXT PRIMARY KEY,
            patient_name TEXT,
            pathway_id TEXT,
            current_step_index INTEGER DEFAULT 0,
            status TEXT,
            dept_code TEXT,
            dept_name TEXT,
            diagnosis TEXT,
            enrolled_at TIMESTAMP,
            step_started_at TIMESTAMP,
            instance_json TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (pathway_id) REFERENCES pathway_definitions(pathway_id)
        )
    """)

    # 偏离事件历史表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS deviation_events (
            event_id TEXT PRIMARY KEY,
            patient_id TEXT,
            pathway_id TEXT,
            step_id TEXT,
            deviation_type TEXT,
            deviation_degree TEXT,
            spc_score REAL,
            detected_at TIMESTAMP,
            description TEXT,
            suggested_action TEXT,
            alert_level TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (patient_id) REFERENCES patients(patient_id),
            FOREIGN KEY (pathway_id) REFERENCES pathway_definitions(pathway_id)
        )
    """)

    # 系统配置表
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS system_config (
            key TEXT PRIMARY KEY,
            value TEXT,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # 创建索引
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_deviation_events_patient ON deviation_events(patient_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_deviation_events_detected ON deviation_events(detected_at)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_patients_pathway ON patients(pathway_id)")
    cursor.execute("CREATE INDEX IF NOT EXISTS idx_patients_status ON patients(status)")

    conn.commit()
    conn.close()


def load_pathway_definitions(pathways_dir: Path) -> List[Dict[str, Any]]:
    """
    加载路径定义 YAML 文件

    Returns:
        路径定义列表
    """
    pathways = []

    if not pathways_dir.exists():
        pathways_dir.mkdir(parents=True, exist_ok=True)
        return pathways

    yaml_files = list(pathways_dir.glob("*.yaml")) + list(pathways_dir.glob("*.yml"))

    for yaml_file in sorted(yaml_files):
        try:
            with open(yaml_file, 'r', encoding='utf-8') as f:
                data = yaml.safe_load(f)
                if data:
                    # 支持单路径定义或多路径定义
                    if "pathway_id" in data:
                        # 单个路径定义
                        pathways.append(data)
                    elif "pathways" in data:
                        # 多个路径定义
                        pathways.extend(data["pathways"])
        except Exception as e:
            click.echo(f"  警告: 加载路径定义失败 {yaml_file.name}: {e}", err=True)

    return pathways


def load_deviation_rules(rules_path: Path) -> List[Dict[str, Any]]:
    """
    加载偏离规则 YAML 文件

    Returns:
        规则列表
    """
    if not rules_path.exists():
        return []

    with open(rules_path, 'r', encoding='utf-8') as f:
        data = yaml.safe_load(f)

    return data.get("rules", []) if data else []


def import_pathways_to_db(db_path: Path, pathways: List[Dict[str, Any]]) -> int:
    """
    将路径定义导入数据库

    Returns:
        导入的路径数量
    """
    if not pathways:
        return 0

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    imported = 0
    for pathway in pathways:
        pathway_id = pathway.get("pathway_id")
        if not pathway_id:
            continue

        name = pathway.get("name", "")
        disease_code = pathway.get("disease_code", "")
        version = pathway.get("version", "1.0")
        description = pathway.get("description", "")
        steps = pathway.get("steps", [])

        # 将 steps 序列化为 JSON
        import json
        steps_json = json.dumps(steps, ensure_ascii=False)

        try:
            cursor.execute("""
                INSERT OR REPLACE INTO pathway_definitions
                (pathway_id, name, disease_code, version, description, steps_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, (pathway_id, name, disease_code, version, description, steps_json))
            imported += 1
        except sqlite3.Error as e:
            click.echo(f"  警告: 导入路径定义失败 {pathway_id}: {e}", err=True)

    conn.commit()
    conn.close()
    return imported


def import_rules_to_db(db_path: Path, rules: List[Dict[str, Any]]) -> int:
    """
    将偏离规则导入数据库

    Returns:
        导入的规则数量
    """
    if not rules:
        return 0

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    imported = 0
    for rule in rules:
        rule_id = rule.get("rule_id")
        if not rule_id:
            continue

        name = rule.get("name", "")
        deviation_type = rule.get("deviation_type", "")
        trigger_conditions = rule.get("trigger_conditions", [])
        default_level = rule.get("default_level", "")
        default_dept_codes = rule.get("default_dept_codes", [])
        enabled = 1 if rule.get("enabled", True) else 0
        description = rule.get("description", "")
        version = rule.get("version", "1.0")

        # 序列化为 JSON
        import json
        trigger_json = json.dumps(trigger_conditions, ensure_ascii=False)
        dept_codes_json = json.dumps(default_dept_codes, ensure_ascii=False)

        try:
            cursor.execute("""
                INSERT OR REPLACE INTO deviation_rules
                (rule_id, name, deviation_type, trigger_conditions_json, default_level,
                 default_dept_codes_json, enabled, description, version, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, (rule_id, name, deviation_type, trigger_json, default_level,
                  dept_codes_json, enabled, description, version))
            imported += 1
        except sqlite3.Error as e:
            click.echo(f"  警告: 导入规则失败 {rule_id}: {e}", err=True)

    conn.commit()
    conn.close()
    return imported


def create_sample_pathways(pathways_dir: Path) -> None:
    """创建示例路径定义文件（如果目录为空）"""
    yaml_files = list(pathways_dir.glob("*.yaml")) + list(pathways_dir.glob("*.yml"))
    if yaml_files:
        return  # 已有路径定义，不创建示例

    # 创建急性阑尾炎路径
    acute_appendicitis = {
        "pathway_id": "acute_appendicitis",
        "name": "急性阑尾炎临床路径",
        "disease_code": "K35.9",
        "version": "1.0",
        "description": "适用于急性阑尾炎诊断患者的腹腔镜手术治疗",
        "steps": [
            {
                "step_id": "S1",
                "name": "入院诊断与评估",
                "expected_duration_hours": 4,
                "required_actions": ["病史采集", "体格检查", "血常规", "尿常规", "腹部立位平片"],
                "optional_actions": ["腹部CT"],
                "max_delay_hours": 6
            },
            {
                "step_id": "S2",
                "name": "抗感染治疗",
                "expected_duration_hours": 6,
                "required_actions": ["抗生素治疗", "补液支持"],
                "optional_actions": ["疼痛评估"],
                "max_delay_hours": 8
            },
            {
                "step_id": "S3",
                "name": "术前检查",
                "expected_duration_hours": 4,
                "required_actions": ["凝血功能", "血型鉴定", "交叉配血", "心电图"],
                "optional_actions": ["腹部彩超"],
                "max_delay_hours": 6
            },
            {
                "step_id": "S4",
                "name": "腹腔镜阑尾切除术",
                "expected_duration_hours": 2,
                "required_actions": ["手术操作", "麻醉"],
                "optional_actions": [],
                "max_delay_hours": 3
            },
            {
                "step_id": "S5",
                "name": "术后恢复与出院评估",
                "expected_duration_hours": 48,
                "required_actions": ["术后抗感染治疗", "切口观察", "下地活动", "出院指导"],
                "optional_actions": ["术后复查血常规"],
                "max_delay_hours": 72
            }
        ]
    }

    # 创建顺产路径
    natural_delivery = {
        "pathway_id": "natural_delivery",
        "name": "顺产临床路径",
        "disease_code": "O80.0",
        "version": "1.0",
        "description": "适用于足月单胎头位顺产的产妇",
        "steps": [
            {
                "step_id": "L1",
                "name": "临产观察",
                "expected_duration_hours": 8,
                "required_actions": ["胎心监护", "宫缩观察", "阴道检查"],
                "optional_actions": ["人工破膜"],
                "max_delay_hours": 12
            },
            {
                "step_id": "L2",
                "name": "会阴侧切与接生",
                "expected_duration_hours": 1,
                "required_actions": ["会阴侧切", "新生儿处理"],
                "optional_actions": [],
                "max_delay_hours": 2
            },
            {
                "step_id": "L3",
                "name": "产后观察",
                "expected_duration_hours": 2,
                "required_actions": ["产后2小时观察", "阴道出血观察"],
                "optional_actions": ["按摩子宫"],
                "max_delay_hours": 4
            }
        ]
    }

    # 创建冠状动脉介入手术路径
    coronary_intervention = {
        "pathway_id": "coronary_intervention",
        "name": "冠状动脉介入手术路径",
        "disease_code": "I21.4",
        "version": "1.0",
        "description": "适用于急性心肌梗死患者的急诊PCI手术",
        "steps": [
            {
                "step_id": "C1",
                "name": "导管室准备",
                "expected_duration_hours": 1,
                "required_actions": ["术前谈话", "备皮", "建立静脉通道"],
                "optional_actions": [],
                "max_delay_hours": 2
            },
            {
                "step_id": "C2",
                "name": "冠状动脉造影",
                "expected_duration_hours": 1,
                "required_actions": ["造影操作", "狭窄评估"],
                "optional_actions": [],
                "max_delay_hours": 2
            },
            {
                "step_id": "C3",
                "name": "介入治疗",
                "expected_duration_hours": 2,
                "required_actions": ["球囊扩张", "支架植入"],
                "optional_actions": ["旋磨术"],
                "max_delay_hours": 3
            },
            {
                "step_id": "C4",
                "name": "术后监护",
                "expected_duration_hours": 24,
                "required_actions": ["心电监护", "穿刺部位观察", "术后抗凝"],
                "optional_actions": ["床旁胸片"],
                "max_delay_hours": 36
            }
        ]
    }

    # 写入文件
    for pathway_data in [acute_appendicitis, natural_delivery, coronary_intervention]:
        filename = f"{pathway_data['pathway_id']}.yaml"
        filepath = pathways_dir / filename
        with open(filepath, 'w', encoding='utf-8') as f:
            yaml.dump(pathway_data, f, allow_unicode=True, default_flow_style=False, sort_keys=False)


def do_init(force: bool = False, mock: bool = False) -> Dict[str, Any]:
    """
    执行初始化

    Args:
        force: 是否强制覆盖已有数据
        mock: 是否使用模拟数据模式

    Returns:
        初始化结果字典

    Raises:
        InitError: 初始化失败时抛出
    """
    project_root = get_project_root()

    click.echo("=" * 50)
    click.echo("临床路径监控系统 - 初始化")
    click.echo("=" * 50)

    # 1. 验证安装环境
    click.echo("\n[1/5] 验证安装环境...")
    try:
        verify_installation(project_root)
        click.echo("  ✓ 安装环境验证通过")
    except InitError as e:
        click.echo(f"  ✗ 验证失败: {e}", err=True)
        raise

    # 2. 确保 data 目录存在
    click.echo("\n[2/5] 创建数据目录...")
    data_dir = ensure_data_directory(project_root)
    db_path = get_database_path(project_root)
    click.echo(f"  ✓ 数据目录: {data_dir}")
    click.echo(f"  ✓ 数据库路径: {db_path}")

    # 3. 创建/更新数据库
    click.echo("\n[3/5] 初始化数据库...")
    if db_path.exists() and not force:
        click.echo(f"  数据库已存在 ({db_path})，使用 --force 覆盖")
    else:
        create_database(db_path)
        click.echo("  ✓ 数据库表结构创建完成")

    # 4. 加载路径定义
    click.echo("\n[4/5] 加载路径定义...")
    pathways_dir = get_pathways_config_dir(project_root)

    # 如果路径配置目录为空，创建示例路径
    if not list(pathways_dir.glob("*.yaml")) and not list(pathways_dir.glob("*.yml")):
        click.echo("  路径配置目录为空，创建示例路径定义...")
        create_sample_pathways(pathways_dir)

    pathways = load_pathway_definitions(pathways_dir)
    click.echo(f"  ✓ 找到 {len(pathways)} 个路径定义")

    # 5. 导入数据到数据库
    click.echo("\n[5/5] 导入数据到数据库...")

    # 导入路径定义
    imported_pathways = import_pathways_to_db(db_path, pathways)
    click.echo(f"  ✓ 已导入 {imported_pathways} 个路径定义")

    # 导入规则
    rules_path = get_rules_config_path(project_root)
    rules = load_deviation_rules(rules_path)
    imported_rules = import_rules_to_db(db_path, rules)
    click.echo(f"  ✓ 已导入 {imported_rules} 条偏离规则")

    # 统计信息
    click.echo("\n" + "=" * 50)
    click.echo("初始化完成!")
    click.echo("=" * 50)
    click.echo(f"  数据库: {db_path}")
    click.echo(f"  路径定义: {imported_pathways} 个")
    click.echo(f"  偏离规则: {imported_rules} 条")

    return {
        "database": str(db_path),
        "pathways_imported": imported_pathways,
        "rules_imported": imported_rules,
        "pathways_dir": str(pathways_dir),
        "rules_config": str(rules_path),
    }


# Click 命令实现
@click.command("init")
@click.option("--force", is_flag=True, help="强制覆盖已有数据库")
@click.pass_context
def init(ctx, force):
    """
    初始化临床路径监控系统

    加载路径定义 YAML 文件，初始化 SQLite 数据库，验证安装环境。
    执行完成后，系统将准备好处理临床路径数据。

    示例:
        python cli.py init
        python cli.py init --force
    """
    mock_mode = ctx.obj.get("mock", False)

    try:
        result = do_init(force=force, mock=mock_mode)
        click.echo("\n初始化成功完成!")
    except InitError as e:
        click.echo(f"\n初始化失败: {e}", err=True)
        raise click.Abort()
    except Exception as e:
        click.echo(f"\n初始化异常: {e}", err=True)
        raise click.Abort()