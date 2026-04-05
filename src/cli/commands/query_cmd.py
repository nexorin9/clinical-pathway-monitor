"""
CLI query 命令
实现：Task #17
"""
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import click

# 添加项目根目录到 Python 路径
import sys
project_root = Path(__file__).parent.parent.parent.parent
sys.path.insert(0, str(project_root))

from src.models.pathway import PathwayStatus


def get_project_root() -> Path:
    """获取项目根目录"""
    cli_path = Path(__file__).resolve()
    # src/cli/commands/query_cmd.py -> 项目根目录
    project_root = cli_path.parent.parent.parent.parent
    return project_root


def get_database_path(project_root: Path) -> Path:
    """获取数据库路径"""
    return project_root / "data" / "pathways.db"


def query_patient_from_db(db_path: Path, patient_id: str) -> Optional[Dict[str, Any]]:
    """
    从数据库查询指定病人的路径状态

    Args:
        db_path: 数据库路径
        patient_id: 病人ID

    Returns:
        病人路径状态字典，未找到返回 None
    """
    if not db_path.exists():
        return None

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # 查询病人信息
    cursor.execute(
        """
        SELECT patient_id, patient_name, pathway_id, current_step_index, status,
               dept_code, dept_name, diagnosis, enrolled_at, step_started_at, instance_json
        FROM patients
        WHERE patient_id = ?
        """,
        (patient_id,)
    )
    row = cursor.fetchone()

    if not row:
        conn.close()
        return None

    patient = dict(row)

    # 查询该病人的偏离事件
    cursor.execute(
        """
        SELECT event_id, pathway_id, step_id, deviation_type, deviation_degree,
               spc_score, detected_at, description, suggested_action, alert_level
        FROM deviation_events
        WHERE patient_id = ?
        ORDER BY detected_at DESC
        """,
        (patient_id,)
    )
    deviation_events = [dict(row) for row in cursor.fetchall()]

    # 查询路径定义
    pathway_def = None
    if patient.get("pathway_id"):
        cursor.execute(
            "SELECT name, disease_code, version, description, steps_json FROM pathway_definitions WHERE pathway_id = ?",
            (patient["pathway_id"],)
        )
        pathway_row = cursor.fetchone()
        if pathway_row:
            pathway_def = dict(pathway_row)

    conn.close()

    # 解析 instance_json
    if patient.get("instance_json"):
        try:
            patient["instance_data"] = json.loads(patient["instance_json"])
        except (json.JSONDecodeError, TypeError):
            patient["instance_data"] = None

    # 解析 steps_json
    if pathway_def and pathway_def.get("steps_json"):
        try:
            pathway_def["steps"] = json.loads(pathway_def["steps_json"])
        except (json.JSONDecodeError, TypeError):
            pathway_def["steps"] = []

    patient["deviation_events"] = deviation_events
    patient["pathway_definition"] = pathway_def

    return patient


def list_patients_from_db(db_path: Path, dept: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    从数据库列出所有在院病人

    Args:
        db_path: 数据库路径
        dept: 科室筛选（可选）

    Returns:
        病人列表
    """
    if not db_path.exists():
        return []

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # 查询病人列表
    if dept:
        cursor.execute(
            """
            SELECT patient_id, patient_name, pathway_id, current_step_index, status,
                   dept_code, dept_name, diagnosis, enrolled_at, step_started_at
            FROM patients
            WHERE dept_code = ? OR dept_name LIKE ?
            ORDER BY enrolled_at DESC
            """,
            (dept, f"%{dept}%")
        )
    else:
        cursor.execute(
            """
            SELECT patient_id, patient_name, pathway_id, current_step_index, status,
                   dept_code, dept_name, diagnosis, enrolled_at, step_started_at
            FROM patients
            ORDER BY enrolled_at DESC
            """
        )

    patients = [dict(row) for row in cursor.fetchall()]

    # 为每个病人查询偏离事件数量
    for patient in patients:
        cursor.execute(
            "SELECT COUNT(*) as count FROM deviation_events WHERE patient_id = ?",
            (patient["patient_id"],)
        )
        count_row = cursor.fetchone()
        patient["deviation_count"] = count_row["count"] if count_row else 0

        # 查询路径名称
        if patient.get("pathway_id"):
            cursor.execute(
                "SELECT name FROM pathway_definitions WHERE pathway_id = ?",
                (patient["pathway_id"],)
            )
            name_row = cursor.fetchone()
            patient["pathway_name"] = name_row["name"] if name_row else patient["pathway_id"]

    conn.close()
    return patients


def print_pathway_status(patient: Dict[str, Any]) -> None:
    """
    格式化输出病人路径状态

    Args:
        patient: 病人路径状态字典
    """
    click.echo("\n" + "=" * 60)
    click.echo(f"病人ID: {patient['patient_id']}")
    click.echo(f"姓名: {patient.get('patient_name', 'N/A')}")
    click.echo("-" * 60)

    # 路径信息
    pathway_def = patient.get("pathway_definition")
    if pathway_def:
        click.echo(f"路径名称: {pathway_def.get('name', 'N/A')}")
        click.echo(f"疾病编码: {pathway_def.get('disease_code', 'N/A')}")
    else:
        click.echo(f"路径ID: {patient.get('pathway_id', 'N/A')}")

    # 当前状态
    status = patient.get("status", "N/A")
    status_display = {
        "enrolled": "已入组",
        "in_progress": "执行中",
        "completed": "已完成",
        "suspended": "已暂停",
        "discharged": "已出院"
    }.get(status, status)
    click.echo(f"状态: {status_display}")

    # 科室信息
    click.echo(f"科室: {patient.get('dept_name', 'N/A')} ({patient.get('dept_code', 'N/A')})")
    click.echo(f"诊断: {patient.get('diagnosis', 'N/A')}")

    # 时间信息
    enrolled_at = patient.get("enrolled_at", "N/A")
    if enrolled_at and enrolled_at != "N/A":
        try:
            dt = datetime.fromisoformat(enrolled_at) if isinstance(enrolled_at, str) else enrolled_at
            enrolled_at = dt.strftime("%Y-%m-%d %H:%M")
        except (ValueError, TypeError):
            pass
    click.echo(f"入组时间: {enrolled_at}")

    step_started_at = patient.get("step_started_at", "N/A")
    if step_started_at and step_started_at != "N/A":
        try:
            dt = datetime.fromisoformat(step_started_at) if isinstance(step_started_at, str) else step_started_at
            step_started_at = dt.strftime("%Y-%m-%d %H:%M")
        except (ValueError, TypeError):
            pass
    click.echo(f"当前步骤开始时间: {step_started_at}")

    # 当前步骤
    current_step_index = patient.get("current_step_index", 0)
    if pathway_def and pathway_def.get("steps"):
        steps = pathway_def["steps"]
        if 0 <= current_step_index < len(steps):
            current_step = steps[current_step_index]
            click.echo(f"当前步骤: [{current_step.get('step_id', '?')}] {current_step.get('name', 'N/A')}")
            click.echo(f"  预期时长: {current_step.get('expected_duration_hours', 0)} 小时")
            click.echo(f"  最大延迟: {current_step.get('max_delay_hours', 0)} 小时")
        else:
            click.echo(f"当前步骤索引: {current_step_index}")
    else:
        click.echo(f"当前步骤索引: {current_step_index}")

    # 偏离事件统计
    deviation_events = patient.get("deviation_events", [])
    if deviation_events:
        click.echo(f"\n偏离事件: {len(deviation_events)} 条")
        click.echo("-" * 60)

        # 按级别分组统计
        level_counts = {}
        for dev in deviation_events:
            level = dev.get("alert_level", "INFO")
            level_counts[level] = level_counts.get(level, 0) + 1

        click.echo("预警级别分布:")
        for level, count in sorted(level_counts.items(), key=lambda x: ["URGENT", "CRITICAL", "WARNING", "INFO"].index(x[0]) if x[0] in ["URGENT", "CRITICAL", "WARNING", "INFO"] else 99):
            click.echo(f"  {level}: {count}")

        # 显示最近3条偏离事件
        click.echo("\n最近偏离事件:")
        for i, dev in enumerate(deviation_events[:3], 1):
            detected_at = dev.get("detected_at", "N/A")
            if detected_at and detected_at != "N/A":
                try:
                    dt = datetime.fromisoformat(detected_at) if isinstance(detected_at, str) else detected_at
                    detected_at = dt.strftime("%m-%d %H:%M")
                except (ValueError, TypeError):
                    pass
            spc_score = dev.get("spc_score", 0)
            click.echo(f"  [{i}] {detected_at} | {dev.get('deviation_type', 'N/A')} | SPC:{spc_score:.1f} | {dev.get('description', '')[:30]}...")
    else:
        click.echo("\n偏离事件: 无")

    click.echo("=" * 60)


def print_patient_list(patients: List[Dict[str, Any]], dept_filter: Optional[str] = None) -> None:
    """
    格式化输出病人列表

    Args:
        patients: 病人列表
        dept_filter: 科室筛选（用于显示）
    """
    if dept_filter:
        click.echo(f"\n科室筛选: {dept_filter}")

    if not patients:
        click.echo("\n未找到在院病人")
        return

    click.echo(f"\n{'病人ID':<12} {'姓名':<10} {'路径':<20} {'科室':<12} {'状态':<8} {'偏离':<4}")
    click.echo("-" * 80)

    status_display = {
        "enrolled": "已入组",
        "in_progress": "执行中",
        "completed": "已完成",
        "suspended": "已暂停",
        "discharged": "已出院"
    }

    for p in patients:
        patient_id = p.get("patient_id", "N/A")[:11]
        patient_name = p.get("patient_name", "N/A")[:9]
        pathway_name = p.get("pathway_name", p.get("pathway_id", "N/A"))[:19]
        dept_name = p.get("dept_name", "N/A")[:11]
        status = status_display.get(p.get("status", ""), p.get("status", "N/A"))[:7]
        deviation_count = p.get("deviation_count", 0)

        click.echo(f"{patient_id:<12} {patient_name:<10} {pathway_name:<20} {dept_name:<12} {status:<8} {deviation_count:<4}")

    click.echo("-" * 80)
    click.echo(f"共 {len(patients)} 名病人在院")


def do_query_patient(patient_id: str, mock_mode: bool = False) -> bool:
    """
    查询指定病人的路径状态

    Args:
        patient_id: 病人ID
        mock_mode: 是否使用模拟数据

    Returns:
        是否成功找到病人
    """
    if mock_mode:
        # 使用模拟数据
        from src.adapters.mock_data_generator import MockPatientGenerator
        generator = MockPatientGenerator(random_seed=42)
        mock_patients = generator.generate_patients(
            pathway_id="acute_appendicitis",
            count=1,
        )
        if mock_patients:
            p = mock_patients[0]
            patient = {
                "patient_id": p.patient_id,
                "patient_name": p.patient_name,
                "pathway_id": p.pathway_id,
                "pathway_definition": {
                    "name": "急性阑尾炎临床路径",
                    "disease_code": "K35.9",
                    "steps": [
                        {"step_id": "S1", "name": "入院诊断", "expected_duration_hours": 4, "max_delay_hours": 6},
                        {"step_id": "S2", "name": "抗感染治疗", "expected_duration_hours": 24, "max_delay_hours": 36},
                    ],
                },
                "current_step_index": p.current_step_index,
                "status": p.status.value if hasattr(p.status, 'value') else p.status,
                "dept_code": p.dept_code,
                "dept_name": p.dept_name,
                "diagnosis": p.diagnosis,
                "enrolled_at": p.enrolled_at.isoformat() if p.enrolled_at else None,
                "step_started_at": p.step_started_at.isoformat() if p.step_started_at else None,
                "deviation_events": [],
            }
            print_pathway_status(patient)
            return True
        return False

    project_root = get_project_root()
    db_path = get_database_path(project_root)

    if not db_path.exists():
        click.echo(f"错误: 数据库不存在 ({db_path})", err=True)
        click.echo("请先运行 'python cli.py init' 初始化系统", err=True)
        return False

    patient = query_patient_from_db(db_path, patient_id)

    if not patient:
        click.echo(f"错误: 未找到病人ID: {patient_id}", err=True)
        return False

    print_pathway_status(patient)
    return True


def do_list_patients(dept: Optional[str] = None, mock_mode: bool = False) -> bool:
    """
    列出所有在院病人

    Args:
        dept: 科室筛选
        mock_mode: 是否使用模拟数据

    Returns:
        是否成功
    """
    if mock_mode:
        # 使用模拟数据
        from src.adapters.mock_data_generator import MockPatientGenerator
        generator = MockPatientGenerator(random_seed=42)
        mock_patients = generator.generate_patients(
            pathway_id="acute_appendicitis",
            count=5,
        )
        # 转换为字典格式
        patients = []
        for p in mock_patients:
            patients.append({
                "patient_id": p.patient_id,
                "patient_name": p.patient_name,
                "pathway_id": p.pathway_id,
                "pathway_name": "急性阑尾炎临床路径",
                "current_step_index": p.current_step_index,
                "status": p.status.value if hasattr(p.status, 'value') else p.status,
                "dept_code": p.dept_code,
                "dept_name": p.dept_name,
                "diagnosis": p.diagnosis,
                "enrolled_at": p.enrolled_at.isoformat() if p.enrolled_at else None,
                "step_started_at": p.step_started_at.isoformat() if p.step_started_at else None,
                "deviation_count": 0,
            })
        print_patient_list(patients, dept)
        return True

    project_root = get_project_root()
    db_path = get_database_path(project_root)

    if not db_path.exists():
        click.echo(f"错误: 数据库不存在 ({db_path})", err=True)
        click.echo("请先运行 'python cli.py init' 初始化系统", err=True)
        return False

    patients = list_patients_from_db(db_path, dept)
    print_patient_list(patients, dept)
    return True


# Click 命令实现
@click.command("query")
@click.option("--patient-id", type=str, help="病人ID")
@click.option("--list", "list_patients", is_flag=True, help="列出所有在院病人")
@click.option("--dept", type=str, help="科室筛选")
@click.pass_context
def query(ctx, patient_id, list_patients, dept):
    """
    查询在院病人路径状态

    --patient-id 查询指定病人路径状态
    --list 列出所有在院病人
    --dept 按科室筛选（需配合 --list 使用）

    示例:
        python cli.py query --list
        python cli.py query --list --dept 内科
        python cli.py query --patient-id P001
    """
    mock_mode = ctx.obj.get("mock", False)
    config_path = ctx.obj.get("config")
    verbose = ctx.obj.get("verbose", False)
    log_level = ctx.obj.get("log_level", "INFO")

    # 打印上下文信息（用于测试验证）
    click.echo("query 命令")
    if mock_mode:
        click.echo(f"[debug] mock={mock_mode}")
    if config_path:
        click.echo(f"[debug] config={config_path}")
    if verbose:
        click.echo(f"[debug] verbose={verbose}")
    click.echo(f"[debug] log_level={log_level}")

    # 验证参数
    if not patient_id and not list_patients:
        click.echo("错误: 请指定 --patient-id 或 --list", err=True)
        click.echo("使用 --help 查看帮助", err=True)
        return

    if patient_id and list_patients:
        click.echo("错误: --patient-id 和 --list 不能同时使用", err=True)
        return

    if dept and not list_patients:
        click.echo("警告: --dept 仅在 --list 模式下生效", err=True)

    try:
        if patient_id:
            success = do_query_patient(patient_id, mock_mode=mock_mode)
            if not success:
                raise click.Abort()
        else:
            success = do_list_patients(dept, mock_mode=mock_mode)
            if not success:
                raise click.Abort()
    except click.Abort:
        raise
    except Exception as e:
        click.echo(f"查询异常: {e}", err=True)
        raise click.Abort()