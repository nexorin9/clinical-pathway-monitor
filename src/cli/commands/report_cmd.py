"""
CLI report 命令
实现：Task #18
生成预警报告：JSON、CSV、HTML、PDF 格式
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

from src.exporters.json_exporter import export_alerts_json
from src.exporters.csv_exporter import export_alerts_csv
from src.exporters.html_exporter import export_html_report
from src.exporters.pdf_exporter import export_pdf_report


def get_project_root() -> Path:
    """获取项目根目录"""
    cli_path = Path(__file__).resolve()
    # src/cli/commands/report_cmd.py -> 项目根目录
    project_root = cli_path.parent.parent.parent.parent
    return project_root


def get_database_path(project_root: Path) -> Path:
    """获取数据库路径"""
    return project_root / "data" / "pathways.db"


def query_alerts_from_db(
    db_path: Path,
    from_date: Optional[str] = None,
    to_date: Optional[str] = None,
    dept: Optional[str] = None,
    level: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    从数据库查询预警事件

    Args:
        db_path: 数据库路径
        from_date: 开始日期 (YYYY-MM-DD)
        to_date: 结束日期 (YYYY-MM-DD)
        dept: 科室筛选
        level: 预警级别筛选

    Returns:
        预警事件列表
    """
    if not db_path.exists():
        return []

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # 构建查询
    query = """
        SELECT
            de.event_id,
            de.patient_id,
            p.patient_name,
            de.pathway_id,
            pd.name as pathway_name,
            pd.steps_json as pathway_steps_json,
            de.step_id,
            de.deviation_type,
            de.deviation_degree,
            de.spc_score,
            de.detected_at,
            de.description,
            de.suggested_action,
            de.alert_level,
            p.dept_code,
            p.dept_name
        FROM deviation_events de
        LEFT JOIN patients p ON de.patient_id = p.patient_id
        LEFT JOIN pathway_definitions pd ON de.pathway_id = pd.pathway_id
        WHERE 1=1
    """
    params: List[Any] = []

    # 日期筛选
    if from_date:
        query += " AND date(de.detected_at) >= date(?)"
        params.append(from_date)

    if to_date:
        query += " AND date(de.detected_at) <= date(?)"
        params.append(to_date)

    # 科室筛选
    if dept:
        query += " AND (p.dept_code = ? OR p.dept_name LIKE ?)"
        params.extend([dept, f"%{dept}%"])

    # 级别筛选
    if level:
        query += " AND de.alert_level = ?"
        params.append(level.upper())

    query += " ORDER BY de.detected_at DESC"

    cursor.execute(query, params)
    rows = cursor.fetchall()

    alerts = []
    for row in rows:
        alert = dict(row)

        # 解析路径步骤 JSON
        if alert.get('pathway_steps_json'):
            try:
                alert['pathway_steps'] = json.loads(alert['pathway_steps_json'])
                # 根据 step_id 查找步骤名称
                step_id = alert.get('step_id', '')
                if step_id and alert['pathway_steps']:
                    for step in alert['pathway_steps']:
                        if step.get('step_id') == step_id:
                            alert['step_name'] = step.get('name', step_id)
                            break
            except (json.JSONDecodeError, TypeError):
                alert['pathway_steps'] = []

        # 构建 pathway_definition 结构（兼容其他模块）
        if alert.get('pathway_id'):
            alert['pathway_definition'] = {
                'pathway_id': alert['pathway_id'],
                'name': alert.get('pathway_name', '')
            }

        alerts.append(alert)

    conn.close()
    return alerts


def validate_date_format(date_str: Optional[str], param_name: str) -> None:
    """验证日期格式"""
    if date_str is None:
        return
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError:
        raise click.BadParameter(f"{param_name} 必须是 YYYY-MM-DD 格式")


def do_report(
    output: Optional[str],
    fmt: str,
    from_date: Optional[str],
    to_date: Optional[str],
    dept: Optional[str],
    level: Optional[str]
) -> bool:
    """
    执行报告生成

    Args:
        output: 输出文件路径
        fmt: 输出格式 (json/csv/html/pdf)
        from_date: 开始日期
        to_date: 结束日期
        dept: 科室筛选
        level: 预警级别筛选

    Returns:
        是否成功
    """
    project_root = get_project_root()
    db_path = get_database_path(project_root)

    if not db_path.exists():
        click.echo(f"错误: 数据库不存在 ({db_path})", err=True)
        click.echo("请先运行 'python cli.py init' 初始化系统", err=True)
        return False

    # 验证日期格式
    try:
        validate_date_format(from_date, "--from-date")
        validate_date_format(to_date, "--to-date")
    except click.BadParameter as e:
        click.echo(f"错误: {e}", err=True)
        return False

    # 查询预警数据
    alerts = query_alerts_from_db(db_path, from_date, to_date, dept, level)

    if not alerts:
        click.echo("警告: 未找到符合条件的预警数据")

    click.echo(f"查询到 {len(alerts)} 条预警记录")

    # 确定输出路径
    if not output:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output = str(project_root / "data" / f"alert_report_{timestamp}.{fmt}")

    output_path = Path(output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # 根据格式导出
    try:
        if fmt == "json":
            content = export_alerts_json(alerts, str(output_path))
            click.echo(f"JSON 报告已生成: {output_path}")

        elif fmt == "csv":
            content = export_alerts_csv(alerts, str(output_path))
            click.echo(f"CSV 报告已生成: {output_path}")

        elif fmt == "html":
            title = "临床路径偏离预警报告"
            if from_date and to_date:
                title += f" ({from_date} 至 {to_date})"
            elif from_date:
                title += f" (从 {from_date} 起)"
            elif to_date:
                title += f" (截至 {to_date})"

            export_html_report(alerts, str(output_path), title=title)
            click.echo(f"HTML 报告已生成: {output_path}")

        elif fmt == "pdf":
            title = "临床路径偏离预警报告"
            if from_date and to_date:
                title += f" ({from_date} 至 {to_date})"
            elif from_date:
                title += f" (从 {from_date} 起)"
            elif to_date:
                title += f" (截至 {to_date})"

            pdf_data = export_pdf_report(alerts, str(output_path), title=title)
            click.echo(f"PDF 报告已生成: {output_path} ({len(pdf_data)} bytes)")

        return True

    except Exception as e:
        click.echo(f"错误: 生成报告失败: {e}", err=True)
        import traceback
        traceback.print_exc()
        return False


# Click 命令实现
@click.command("report")
@click.option("--output", "-o", type=str, help="输出文件路径")
@click.option(
    "--format", "-f", "fmt",
    type=click.Choice(["json", "csv", "html", "pdf"]),
    default="html",
    help="报告格式 (默认: html)"
)
@click.option("--from-date", type=str, help="开始日期 (YYYY-MM-DD)")
@click.option("--to-date", type=str, help="结束日期 (YYYY-MM-DD)")
@click.option("--dept", "-d", type=str, help="科室筛选")
@click.option("--level", "-l", type=str, help="预警级别筛选 (INFO/WARNING/CRITICAL/URGENT)")
@click.pass_context
def report(ctx, output, fmt, from_date, to_date, dept, level):
    """
    生成预警报告

    支持多种格式：JSON、CSV、HTML、PDF

    示例:
        python cli.py report
        python cli.py report --format html --output report.html
        python cli.py report --format pdf --from-date 2024-01-01 --to-date 2024-01-31
        python cli.py report --dept 内科 --level CRITICAL
        python cli.py report --format csv --output alerts.csv
    """
    mock_mode = ctx.obj.get("mock", False)

    try:
        success = do_report(output, fmt, from_date, to_date, dept, level)
        if not success:
            raise click.Abort()
    except click.Abort:
        raise
    except Exception as e:
        click.echo(f"报告生成异常: {e}", err=True)
        raise click.Abort()