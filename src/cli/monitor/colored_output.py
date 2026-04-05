"""
实时监控彩色输出格式化器
提供分级预警的终端彩色输出
"""
import sys
from datetime import datetime
from typing import Optional

# ANSI 转义序列
RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
RED = "\033[91m"
GREEN = "\033[92m"
YELLOW = "\033[93m"
BLUE = "\033[94m"
MAGENTA = "\033[95m"
CYAN = "\033[96m"
WHITE = "\033[97m"
BG_RED = "\033[41m"
BG_YELLOW = "\033[43m"

# 闪烁支持（部分终端不支持）
BRIGHT_RED = "\033[1;91m"

# 预警级别对应的颜色和样式
ALERT_STYLES = {
    "INFO": {"color": BLUE, "symbol": "ℹ", "bg": None},
    "WARNING": {"color": YELLOW, "symbol": "⚠", "bg": None},
    "CRITICAL": {"color": RED, "symbol": "✗", "bg": None},
    "URGENT": {"color": WHITE, "symbol": "⚡", "bg": BG_RED},
}

# 状态颜色
STATUS_COLORS = {
    "enrolled": CYAN,
    "in_progress": GREEN,
    "completed": DIM,
    "suspended": YELLOW,
    "discharged": BLUE,
    "normal": GREEN,
    "warning": YELLOW,
    "deviation": RED,
    "completed_step": GREEN,
    "skipped": MAGENTA,
}


def supports_color() -> bool:
    """检查终端是否支持彩色输出"""
    return sys.stdout.isatty()


def _colorize(text: str, color: str, bold: bool = False, bg: Optional[str] = None) -> str:
    """将文本着色（如果终端支持）"""
    if not supports_color():
        return text
    prefix = ""
    if bg:
        prefix += bg
    if bold:
        prefix += BOLD
    prefix += color
    return f"{prefix}{text}{RESET}"


def format_timestamp(dt: Optional[datetime] = None) -> str:
    """格式化时间戳为可读字符串"""
    if dt is None:
        dt = datetime.now()
    return dt.strftime("%H:%M:%S")


def format_alert_header(level: str, deviation_type: str, patient_id: str) -> str:
    """格式化预警头部"""
    style = ALERT_STYLES.get(level.upper(), ALERT_STYLES["INFO"])
    color = style["color"]
    symbol = style["symbol"]
    bg = style["bg"]

    header = f"[{format_timestamp()}] "
    header += _colorize(f"{symbol} ", color, bold=True, bg=bg)
    header += _colorize(f"{level.upper()} ", color, bold=True, bg=bg)
    header += _colorize(f"{deviation_type} ", color, bg=bg)
    header += _colorize(f"病人: {patient_id}", WHITE, bg=bg)
    return header


def format_patient_banner(
    patient_id: str,
    patient_name: str,
    pathway_name: str,
    dept_name: Optional[str] = None,
    status: Optional[str] = None,
) -> str:
    """格式化病人信息横幅"""
    parts = [
        _colorize(f"病人: {patient_id}", CYAN, bold=True),
        _colorize(f" {patient_name}", WHITE, bold=True),
        _colorize(f" | 路径: {pathway_name}", BLUE),
    ]
    if dept_name:
        parts.append(_colorize(f" | 科室: {dept_name}", DIM))
    if status:
        status_color = STATUS_COLORS.get(status, DIM)
        parts.append(_colorize(f" | 状态: {status.upper()}", status_color, bold=True))
    return "".join(parts)


def format_event_line(event_type: str, action: str, step_name: str, actor: Optional[str] = None) -> str:
    """格式化事件信息行"""
    ts = _colorize(format_timestamp(), DIM)
    event_label = _colorize(f"[{event_type}]", CYAN)
    action_text = _colorize(action, WHITE)
    step_text = _colorize(f"({step_name})", DIM)
    actor_text = f" by {actor}" if actor else ""
    return f"  {ts} {event_label} {action_text} {step_text}{actor_text}"


def format_deviation_detail(
    step_id: str,
    step_name: str,
    deviation_degree: str,
    spc_score: float,
    description: str,
) -> str:
    """格式化偏离详情"""
    lines = []
    # 步骤信息
    step_info = _colorize(f"  步骤: {step_id} - {step_name}", WHITE)
    lines.append(step_info)

    # 偏离程度
    degree_color = YELLOW if deviation_degree in ("轻度", "中度") else RED
    degree_text = _colorize(f"  偏离程度: {deviation_degree}", degree_color, bold=True)
    lines.append(degree_text)

    # SPC 分数
    score_color = GREEN if spc_score < 30 else (YELLOW if spc_score < 60 else RED)
    score_text = _colorize(f"  SPC分数: {spc_score:.1f}", score_color, bold=True)
    lines.append(score_text)

    # 描述
    if description:
        desc_text = _colorize(f"  描述: {description}", DIM)
        lines.append(desc_text)

    return "\n".join(lines)


def format_suggested_action(suggested_action: Optional[str]) -> str:
    """格式化建议操作"""
    if not suggested_action:
        return ""
    return _colorize(f"  → 建议: {suggested_action}", GREEN)


def format_step_status(
    step_id: str,
    step_name: str,
    status: str,
    elapsed_hours: Optional[float] = None,
    expected_hours: Optional[float] = None,
) -> str:
    """格式化步骤状态行"""
    status_color = STATUS_COLORS.get(status, DIM)
    status_symbols = {
        "normal": "✓",
        "warning": "⚠",
        "deviation": "✗",
        "completed": "✓",
        "skipped": "⊘",
    }
    symbol = status_symbols.get(status, "?")
    symbol_text = _colorize(symbol, status_color, bold=True)

    step_text = _colorize(f"{step_id}: {step_name}", WHITE)
    time_text = ""
    if elapsed_hours is not None and expected_hours is not None:
        time_text = _colorize(f" [{elapsed_hours:.1f}/{expected_hours}h]", DIM)
    elif elapsed_hours is not None:
        time_text = _colorize(f" [{elapsed_hours:.1f}h]", DIM)

    status_text = _colorize(f"[{status.upper()}]", status_color, bold=True)
    return f"  {symbol_text} {step_text}{time_text} {status_text}"


def format_summary_line(
    total_events: int,
    total_deviations: int,
    active_patients: int,
    running_time_seconds: float,
) -> str:
    """格式化汇总行"""
    summary_parts = [
        _colorize(f"事件: {total_events}", CYAN),
        _colorize(f" | 偏离: {total_deviations}", RED if total_deviations > 0 else GREEN),
        _colorize(f" | 在院: {active_patients}", BLUE),
        _colorize(f" | 运行时长: {running_time_seconds:.0f}s", DIM),
    ]
    return "".join(summary_parts)


def format_divider() -> str:
    """格式化分隔线"""
    if supports_color():
        return _colorize("─" * 60, DIM)
    return "─" * 60


def format_banner(title: str) -> str:
    """格式化横幅"""
    if supports_color():
        return f"{BOLD}{CYAN}{title}{RESET}"
    return title


def format_system_message(message: str, level: str = "INFO") -> str:
    """格式化系统消息"""
    color_map = {
        "INFO": BLUE,
        "WARNING": YELLOW,
        "ERROR": RED,
        "SUCCESS": GREEN,
    }
    color = color_map.get(level.upper(), DIM)
    ts = _colorize(format_timestamp(), DIM)
    prefix = _colorize(f"[SYSTEM]", color, bold=True)
    return f"  {ts} {prefix} {message}"


def clear_line() -> str:
    """清除当前行（用于覆盖输出）"""
    if supports_color():
        return "\033[2K\r"
    return "\r"


def get_color_for_level(level: str) -> str:
    """获取预警级别对应的颜色"""
    style = ALERT_STYLES.get(level.upper(), ALERT_STYLES["INFO"])
    return style["color"]
