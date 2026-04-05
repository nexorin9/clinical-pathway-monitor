"""
PDF 格式导出器
使用 reportlab 生成 PDF 预警报告
"""
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    PageBreak, KeepTogether
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT


# 偏离类型中文描述映射
DEVIATION_TYPE_MAP = {
    "SKIP_STEP": "跳步骤",
    "DELAYED": "延迟",
    "MISSING_ACTION": "漏做",
    "EXTRA_ACTION": "多做",
    "WRONG_SEQUENCE": "顺序错误"
}

# 预警级别颜色映射
ALERT_LEVEL_COLORS = {
    "INFO": colors.blue,
    "WARNING": colors.orange,
    "CRITICAL": colors.red,
    "URGENT": colors.darkred
}


def export_pdf_report(
    alerts: List[Dict[str, Any]],
    output_path: str,
    title: str = "临床路径偏离预警报告"
) -> bytes:
    """
    将预警列表导出为 PDF 报告

    Args:
        alerts: 预警列表
        output_path: 输出文件路径
        title: 报告标题

    Returns:
        PDF 字节数据
    """
    # 创建输出目录
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    # 创建 PDF 文档
    doc = SimpleDocTemplate(
        str(output_file),
        pagesize=A4,
        rightMargin=2*cm,
        leftMargin=2*cm,
        topMargin=2*cm,
        bottomMargin=2*cm
    )

    # 获取样式
    styles = getSampleStyleSheet()

    # 自定义样式
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=20,
        alignment=TA_CENTER,
        spaceAfter=20,
        textColor=colors.HexColor('#667eea')
    )

    subtitle_style = ParagraphStyle(
        'CustomSubtitle',
        parent=styles['Normal'],
        fontSize=10,
        alignment=TA_CENTER,
        textColor=colors.grey,
        spaceAfter=30
    )

    section_style = ParagraphStyle(
        'CustomSection',
        parent=styles['Heading2'],
        fontSize=14,
        spaceBefore=20,
        spaceAfter=10,
        textColor=colors.HexColor('#333333')
    )

    # 构建文档内容
    story = []

    # 标题
    story.append(Paragraph(title, title_style))
    story.append(Paragraph(
        f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        subtitle_style
    ))
    story.append(Spacer(1, 0.5*cm))

    # 统计摘要
    _add_summary_section(story, alerts, styles, section_style)

    # 预警列表
    _add_alerts_section(story, alerts, styles, section_style)

    # 页脚信息
    story.append(Spacer(1, 1*cm))
    story.append(Paragraph(
        "临床路径偏离实时预警系统 | Clinical Pathway Monitor",
        ParagraphStyle('Footer', parent=styles['Normal'], fontSize=8, alignment=TA_CENTER, textColor=colors.grey)
    ))

    # 生成 PDF
    doc.build(story)

    # 返回 PDF 数据
    with open(output_file, 'rb') as f:
        return f.read()


def _add_summary_section(story: List, alerts: List[Dict[str, Any]], styles, section_style) -> None:
    """添加统计摘要部分"""
    # 计算统计
    total = len(alerts)
    level_counts = {"INFO": 0, "WARNING": 0, "CRITICAL": 0, "URGENT": 0}
    type_counts: Dict[str, int] = {}

    for alert in alerts:
        level = alert.get("alert_level", "INFO")
        if level in level_counts:
            level_counts[level] += 1

        dev_type = alert.get("deviation_type", "UNKNOWN")
        type_counts[dev_type] = type_counts.get(dev_type, 0) + 1

    # 标题
    story.append(Paragraph("统计摘要", section_style))

    # 总体统计表
    summary_data = [
        ["指标", "数值"],
        ["总预警数", str(total)],
        ["提示 (INFO)", str(level_counts.get("INFO", 0))],
        ["警告 (WARNING)", str(level_counts.get("WARNING", 0))],
        ["严重 (CRITICAL)", str(level_counts.get("CRITICAL", 0))],
        ["紧急 (URGENT)", str(level_counts.get("URGENT", 0))],
    ]

    summary_table = Table(summary_data, colWidths=[6*cm, 4*cm])
    summary_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#667eea')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ('TOPPADDING', (0, 0), (-1, -1), 8),
        ('BACKGROUND', (0, 1), (-1, -1), colors.HexColor('#f8f9fa')),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8f9fa')]),
    ]))
    story.append(summary_table)
    story.append(Spacer(1, 0.5*cm))

    # 偏离类型分布
    if type_counts:
        story.append(Paragraph("偏离类型分布", ParagraphStyle(
            'SubSection', parent=styles['Normal'], fontSize=11, spaceBefore=10, spaceAfter=8
        )))

        type_data = [["偏离类型", "次数"]]
        for dev_type, count in sorted(type_counts.items(), key=lambda x: x[1], reverse=True):
            type_desc = DEVIATION_TYPE_MAP.get(dev_type, dev_type)
            type_data.append([type_desc, str(count)])

        type_table = Table(type_data, colWidths=[6*cm, 4*cm])
        type_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#764ba2')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f8f9fa')]),
        ]))
        story.append(type_table)

    story.append(Spacer(1, 0.3*cm))


def _add_alerts_section(story: List, alerts: List[Dict[str, Any]], styles, section_style) -> None:
    """添加预警列表部分"""
    story.append(PageBreak())
    story.append(Paragraph("预警详情", section_style))

    if not alerts:
        story.append(Paragraph("暂无预警数据", styles['Normal']))
        return

    # 分页显示，每页约10条
    page_size = 10
    total_pages = (len(alerts) + page_size - 1) // page_size

    for page_idx in range(total_pages):
        start_idx = page_idx * page_size
        end_idx = min((page_idx + 1) * page_size, len(alerts))
        page_alerts = alerts[start_idx:end_idx]

        # 页内标题
        if total_pages > 1:
            story.append(Paragraph(
                f"（第 {page_idx + 1}/{total_pages} 页）",
                ParagraphStyle('PageNum', parent=styles['Normal'], fontSize=9, textColor=colors.grey)
            ))
            story.append(Spacer(1, 0.3*cm))

        # 表头
        table_data = [
            [
                Paragraph("<b>时间</b>", styles['Normal']),
                Paragraph("<b>病人</b>", styles['Normal']),
                Paragraph("<b>路径</b>", styles['Normal']),
                Paragraph("<b>步骤</b>", styles['Normal']),
                Paragraph("<b>偏离类型</b>", styles['Normal']),
                Paragraph("<b>级别</b>", styles['Normal']),
                Paragraph("<b>SPC</b>", styles['Normal']),
            ]
        ]

        for alert in page_alerts:
            # 格式化时间
            detected_at = alert.get('detected_at', '')
            if detected_at:
                try:
                    dt = datetime.fromisoformat(detected_at.replace('Z', '+00:00'))
                    detected_at = dt.strftime('%m-%d %H:%M')
                except (ValueError, TypeError):
                    pass

            # 获取路径名称
            pathway_name = ''
            pathway_def = alert.get('pathway_definition')
            if pathway_def and isinstance(pathway_def, dict):
                pathway_name = pathway_def.get('name', '')
            if not pathway_name:
                pathway_name = alert.get('pathway_id', '')

            # 获取级别颜色
            level = alert.get('alert_level', 'INFO')
            level_color = ALERT_LEVEL_COLORS.get(level, colors.black)

            # 偏离类型描述
            dev_type = DEVIATION_TYPE_MAP.get(
                alert.get('deviation_type', ''),
                alert.get('deviation_type', '')
            )

            row = [
                Paragraph(str(detected_at), styles['Normal']),
                Paragraph(str(alert.get('patient_name', alert.get('patient_id', ''))), styles['Normal']),
                Paragraph(pathway_name[:8], styles['Normal']),  # 截断避免过长
                Paragraph(str(alert.get('step_id', '')), styles['Normal']),
                Paragraph(dev_type, styles['Normal']),
                Paragraph(f"<font color='{level_color.hexval()}'>{level}</font>", styles['Normal']),
                Paragraph(f"{alert.get('spc_score', 0):.1f}", styles['Normal']),
            ]
            table_data.append(row)

        # 创建表格
        alert_table = Table(
            table_data,
            colWidths=[2.2*cm, 2.5*cm, 2.5*cm, 1.5*cm, 2*cm, 1.8*cm, 1.5*cm]
        )

        # 表格样式
        table_style = [
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#667eea')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, -1), 6),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#dddddd')),
        ]

        # 交替行颜色
        for i in range(1, len(table_data)):
            if i % 2 == 0:
                table_style.append(('BACKGROUND', (0, i), (-1, i), colors.HexColor('#f8f9fa')))
            else:
                table_style.append(('BACKGROUND', (0, i), (-1, i), colors.white))

        # 级别高亮
        for i, alert in enumerate(page_alerts, 1):
            level = alert.get('alert_level', 'INFO')
            if level == 'CRITICAL':
                table_style.append(('BACKGROUND', (5, i), (5, i), colors.HexColor('#fee2e2')))
            elif level == 'URGENT':
                table_style.append(('BACKGROUND', (5, i), (5, i), colors.HexColor('#fecaca')))

        alert_table.setStyle(TableStyle(table_style))
        story.append(alert_table)

        if page_idx < total_pages - 1:
            story.append(PageBreak())

    story.append(Spacer(1, 0.3*cm))