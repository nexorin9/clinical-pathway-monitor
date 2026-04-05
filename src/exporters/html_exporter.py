"""
HTML 格式导出器
生成带 CSS 样式和 Chart.js 图表的 HTML 报告
"""
import html
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional


# 偏离类型中文描述映射
DEVIATION_TYPE_MAP = {
    "SKIP_STEP": "跳步骤",
    "DELAYED": "延迟",
    "MISSING_ACTION": "漏做",
    "EXTRA_ACTION": "多做",
    "WRONG_SEQUENCE": "顺序错误"
}

# 预警级别中文描述映射和颜色
ALERT_LEVEL_MAP = {
    "INFO": {"label": "提示", "color": "#3b82f6", "bg_color": "#dbeafe"},
    "WARNING": {"label": "警告", "color": "#f59e0b", "bg_color": "#fef3c7"},
    "CRITICAL": {"label": "严重", "color": "#ef4444", "bg_color": "#fee2e2"},
    "URGENT": {"label": "紧急", "color": "#dc2626", "bg_color": "#fecaca"}
}


def export_html_report(
    alerts: List[Dict[str, Any]],
    output_path: str,
    title: str = "临床路径偏离预警报告",
    include_charts: bool = True
) -> str:
    """
    将预警列表导出为 HTML 报告

    Args:
        alerts: 预警列表
        output_path: 输出文件路径
        title: 报告标题
        include_charts: 是否包含 Chart.js 图表

    Returns:
        HTML 字符串（同时写入文件）
    """
    # 计算统计数据
    total_count = len(alerts)
    level_counts = {"INFO": 0, "WARNING": 0, "CRITICAL": 0, "URGENT": 0}
    type_counts: Dict[str, int] = {}
    dept_counts: Dict[str, int] = {}
    date_counts: Dict[str, int] = {}

    for alert in alerts:
        level = alert.get("alert_level", "INFO")
        if level in level_counts:
            level_counts[level] += 1

        dev_type = alert.get("deviation_type", "UNKNOWN")
        type_counts[dev_type] = type_counts.get(dev_type, 0) + 1

        dept_name = alert.get("dept_name", "未知科室")
        dept_counts[dept_name] = dept_counts.get(dept_name, 0) + 1

        detected_at = alert.get("detected_at", "")
        if detected_at:
            try:
                dt = datetime.fromisoformat(detected_at.replace("Z", "+00:00"))
                date_key = dt.strftime("%Y-%m-%d")
                date_counts[date_key] = date_counts.get(date_key, 0) + 1
            except (ValueError, TypeError):
                pass

    # 生成 HTML
    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 预警级别分布数据（用于图表）
    level_data = [
        level_counts.get("INFO", 0),
        level_counts.get("WARNING", 0),
        level_counts.get("CRITICAL", 0),
        level_counts.get("URGENT", 0)
    ]

    # 偏离类型分布数据（用于图表）
    type_labels = [DEVIATION_TYPE_MAP.get(t, t) for t in type_counts.keys()]
    type_data = list(type_counts.values())

    # 科室分布数据（用于图表）
    dept_labels = list(dept_counts.keys())[:10]  # 限制前10个
    dept_data = [dept_counts[d] for d in dept_labels]

    html_content = _generate_html_template(
        title=title,
        generated_at=generated_at,
        total_count=total_count,
        level_counts=level_counts,
        type_counts=type_counts,
        dept_counts=dept_counts,
        alerts=alerts,
        include_charts=include_charts,
        level_data=level_data,
        type_labels=type_labels,
        type_data=type_data,
        dept_labels=dept_labels,
        dept_data=dept_data
    )

    # 写入文件
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with open(output_file, "w", encoding="utf-8") as f:
        f.write(html_content)

    return html_content


def _generate_html_template(
    title: str,
    generated_at: str,
    total_count: int,
    level_counts: Dict[str, int],
    type_counts: Dict[str, int],
    dept_counts: Dict[str, int],
    alerts: List[Dict[str, Any]],
    include_charts: bool,
    level_data: List[int],
    type_labels: List[str],
    type_data: List[int],
    dept_labels: List[str],
    dept_data: List[int]
) -> str:
    """生成 HTML 报告模板"""

    # 预警卡片 HTML
    alert_cards_html = _generate_alert_cards(alerts)

    # 统计卡片 HTML
    stats_cards_html = _generate_stats_cards(total_count, level_counts, type_counts)

    # 图表 HTML
    charts_html = ""
    if include_charts:
        charts_html = _generate_charts_html(level_data, type_labels, type_data, dept_labels, dept_data)

    # 使用标准库的 html 模块进行转义
    import html as html_module
    escaped_title = html_module.escape(title)

    html_content = f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{escaped_title}</title>
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
            background: #f5f7fa;
            color: #333;
            line-height: 1.6;
        }}
        .container {{
            max-width: 1400px;
            margin: 0 auto;
            padding: 20px;
        }}
        .header {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 30px;
            border-radius: 12px;
            margin-bottom: 24px;
            box-shadow: 0 4px 6px rgba(0,0,0,0.1);
        }}
        .header h1 {{
            font-size: 28px;
            margin-bottom: 8px;
        }}
        .header .meta {{
            opacity: 0.9;
            font-size: 14px;
        }}
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }}
        .stat-card {{
            background: white;
            padding: 20px;
            border-radius: 10px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.05);
        }}
        .stat-card .label {{
            font-size: 13px;
            color: #666;
            margin-bottom: 8px;
        }}
        .stat-card .value {{
            font-size: 32px;
            font-weight: bold;
        }}
        .stat-card.info .value {{ color: #3b82f6; }}
        .stat-card.warning .value {{ color: #f59e0b; }}
        .stat-card.critical .value {{ color: #ef4444; }}
        .stat-card.urgent .value {{ color: #dc2626; }}
        .stat-card.total .value {{ color: #667eea; }}

        .charts-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(400px, 1fr));
            gap: 20px;
            margin-bottom: 24px;
        }}
        .chart-card {{
            background: white;
            padding: 20px;
            border-radius: 10px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.05);
        }}
        .chart-card h3 {{
            font-size: 16px;
            color: #333;
            margin-bottom: 16px;
        }}
        .chart-container {{
            position: relative;
            height: 250px;
        }}

        .section {{
            background: white;
            border-radius: 10px;
            padding: 24px;
            margin-bottom: 24px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.05);
        }}
        .section h2 {{
            font-size: 18px;
            color: #333;
            margin-bottom: 16px;
            padding-bottom: 12px;
            border-bottom: 2px solid #f0f0f0;
        }}

        .alert-list {{
            display: flex;
            flex-direction: column;
            gap: 12px;
        }}
        .alert-card {{
            border-left: 4px solid;
            padding: 16px;
            background: #fafafa;
            border-radius: 6px;
            transition: transform 0.2s;
        }}
        .alert-card:hover {{
            transform: translateX(4px);
        }}
        .alert-card.info {{ border-left-color: #3b82f6; background: #dbeafe20; }}
        .alert-card.warning {{ border-left-color: #f59e0b; background: #fef3c720; }}
        .alert-card.critical {{ border-left-color: #ef4444; background: #fee2e220; }}
        .alert-card.urgent {{ border-left-color: #dc2626; background: #fecaca20; }}

        .alert-header {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 8px;
        }}
        .alert-level {{
            padding: 4px 12px;
            border-radius: 20px;
            font-size: 12px;
            font-weight: bold;
        }}
        .alert-level.info {{ background: #dbeafe; color: #3b82f6; }}
        .alert-level.warning {{ background: #fef3c7; color: #f59e0b; }}
        .alert-level.critical {{ background: #fee2e2; color: #ef4444; }}
        .alert-level.urgent {{ background: #fecaca; color: #dc2626; }}

        .alert-time {{
            font-size: 13px;
            color: #666;
        }}
        .alert-body {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 8px;
            font-size: 14px;
        }}
        .alert-item {{
            display: flex;
            gap: 8px;
        }}
        .alert-item .label {{
            color: #888;
            min-width: 80px;
        }}
        .alert-item .value {{
            color: #333;
            word-break: break-all;
        }}

        .empty-state {{
            text-align: center;
            padding: 60px 20px;
            color: #888;
        }}
        .empty-state .icon {{
            font-size: 48px;
            margin-bottom: 16px;
        }}

        .footer {{
            text-align: center;
            padding: 20px;
            color: #888;
            font-size: 13px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>{html.escape(title)}</h1>
            <div class="meta">生成时间: {generated_at}</div>
        </div>

        <div class="stats-grid">
            {stats_cards_html}
        </div>

        {charts_html}

        <div class="section">
            <h2>预警详情（共 {total_count} 条）</h2>
            {alert_cards_html if alerts else '<div class="empty-state"><div class="icon">📋</div><p>暂无预警数据</p></div>'}
        </div>

        <div class="footer">
            临床路径偏离实时预警系统 | Clinical Pathway Monitor
        </div>
    </div>

    <script>
        // 页面加载完成后渲染图表
        document.addEventListener('DOMContentLoaded', function() {{
            // 预警级别饼图
            const levelCtx = document.getElementById('levelChart');
            if (levelCtx) {{
                new Chart(levelCtx, {{
                    type: 'doughnut',
                    data: {{
                        labels: ['提示 (INFO)', '警告 (WARNING)', '严重 (CRITICAL)', '紧急 (URGENT)'],
                        datasets: [{{
                            data: {level_data},
                            backgroundColor: ['#3b82f6', '#f59e0b', '#ef4444', '#dc2626'],
                            borderWidth: 0
                        }}]
                    }},
                    options: {{
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: {{
                            legend: {{ position: 'bottom' }}
                        }}
                    }}
                }});
            }}

            // 偏离类型柱状图
            const typeCtx = document.getElementById('typeChart');
            if (typeCtx && {len(type_labels)} > 0) {{
                new Chart(typeCtx, {{
                    type: 'bar',
                    data: {{
                        labels: {type_labels},
                        datasets: [{{
                            label: '偏离次数',
                            data: {type_data},
                            backgroundColor: '#667eea',
                            borderRadius: 4
                        }}]
                    }},
                    options: {{
                        responsive: true,
                        maintainAspectRatio: false,
                        plugins: {{
                            legend: {{ display: false }}
                        }},
                        scales: {{
                            y: {{ beginAtZero: true }}
                        }}
                    }}
                }});
            }}

            // 科室分布柱状图
            const deptCtx = document.getElementById('deptChart');
            if (deptCtx && {len(dept_labels)} > 0) {{
                new Chart(deptCtx, {{
                    type: 'bar',
                    data: {{
                        labels: {dept_labels},
                        datasets: [{{
                            label: '预警次数',
                            data: {dept_data},
                            backgroundColor: '#764ba2',
                            borderRadius: 4
                        }}]
                    }},
                    options: {{
                        responsive: true,
                        maintainAspectRatio: false,
                        indexAxis: 'y',
                        plugins: {{
                            legend: {{ display: false }}
                        }},
                        scales: {{
                            x: {{ beginAtZero: true }}
                        }}
                    }}
                }});
            }}
        }});
    </script>
</body>
</html>'''

    return html_content


def _generate_stats_cards(total: int, level_counts: Dict[str, int], type_counts: Dict[str, int]) -> str:
    """生成统计卡片 HTML"""
    cards = [
        ('total', '总预警数', total, 'total'),
        ('info', '提示 (INFO)', level_counts.get('INFO', 0), 'info'),
        ('warning', '警告 (WARNING)', level_counts.get('WARNING', 0), 'warning'),
        ('critical', '严重 (CRITICAL)', level_counts.get('CRITICAL', 0), 'critical'),
        ('urgent', '紧急 (URGENT)', level_counts.get('URGENT', 0), 'urgent'),
    ]

    return ''.join(f'''
        <div class="stat-card {cls}">
            <div class="label">{label}</div>
            <div class="value">{count}</div>
        </div>
    ''' for cls, label, count, _ in cards)


def _generate_alert_cards(alerts: List[Dict[str, Any]]) -> str:
    """生成预警卡片列表 HTML"""
    if not alerts:
        return ''

    cards = []
    for alert in alerts:
        level = alert.get('alert_level', 'INFO').lower()
        level_info = ALERT_LEVEL_MAP.get(alert.get('alert_level', 'INFO'), {})

        # 格式化时间
        detected_at = alert.get('detected_at', '')
        if detected_at:
            try:
                dt = datetime.fromisoformat(detected_at.replace('Z', '+00:00'))
                detected_at = dt.strftime('%Y-%m-%d %H:%M')
            except (ValueError, TypeError):
                pass

        # 获取路径名称
        pathway_name = ''
        pathway_def = alert.get('pathway_definition')
        if pathway_def and isinstance(pathway_def, dict):
            pathway_name = pathway_def.get('name', '')

        card = f'''
        <div class="alert-card {level}">
            <div class="alert-header">
                <span class="alert-level {level}">{level_info.get('label', level.upper())}</span>
                <span class="alert-time">{detected_at}</span>
            </div>
            <div class="alert-body">
                <div class="alert-item">
                    <span class="label">病人ID:</span>
                    <span class="value">{html.escape(str(alert.get('patient_id', '')))}</span>
                </div>
                <div class="alert-item">
                    <span class="label">病人姓名:</span>
                    <span class="value">{html.escape(str(alert.get('patient_name', '')))}</span>
                </div>
                <div class="alert-item">
                    <span class="label">路径:</span>
                    <span class="value">{html.escape(pathway_name or str(alert.get('pathway_id', '')))}</span>
                </div>
                <div class="alert-item">
                    <span class="label">步骤:</span>
                    <span class="value">{html.escape(str(alert.get('step_id', '')))}</span>
                </div>
                <div class="alert-item">
                    <span class="label">偏离类型:</span>
                    <span class="value">{DEVIATION_TYPE_MAP.get(alert.get('deviation_type', ''), alert.get('deviation_type', ''))}</span>
                </div>
                <div class="alert-item">
                    <span class="label">SPC分数:</span>
                    <span class="value">{alert.get('spc_score', 0):.1f}</span>
                </div>
                <div class="alert-item">
                    <span class="label">科室:</span>
                    <span class="value">{html.escape(str(alert.get('dept_name', '')))}</span>
                </div>
                <div class="alert-item" style="grid-column: 1 / -1;">
                    <span class="label">描述:</span>
                    <span class="value">{html.escape(str(alert.get('description', '')))}</span>
                </div>
            </div>
        </div>
        '''
        cards.append(card)

    return '<div class="alert-list">' + ''.join(cards) + '</div>'


def _generate_charts_html(
    level_data: List[int],
    type_labels: List[str],
    type_data: List[int],
    dept_labels: List[str],
    dept_data: List[int]
) -> str:
    """生成图表 HTML"""
    has_type_chart = len(type_labels) > 0
    has_dept_chart = len(dept_labels) > 0

    if not has_type_chart and not has_dept_chart:
        # 只有级别饼图时，单独显示
        return f'''
        <div class="charts-grid">
            <div class="chart-card">
                <h3>预警级别分布</h3>
                <div class="chart-container">
                    <canvas id="levelChart"></canvas>
                </div>
            </div>
        </div>
        '''

    charts = [
        '''
        <div class="chart-card">
            <h3>预警级别分布</h3>
            <div class="chart-container">
                <canvas id="levelChart"></canvas>
            </div>
        </div>
        '''
    ]

    if has_type_chart:
        charts.append('''
        <div class="chart-card">
            <h3>偏离类型分布</h3>
            <div class="chart-container">
                <canvas id="typeChart"></canvas>
            </div>
        </div>
        ''')

    if has_dept_chart:
        charts.append('''
        <div class="chart-card">
            <h3>科室分布（Top 10）</h3>
            <div class="chart-container">
                <canvas id="deptChart"></canvas>
            </div>
        </div>
        ''')

    return f'<div class="charts-grid">{"".join(charts)}</div>'