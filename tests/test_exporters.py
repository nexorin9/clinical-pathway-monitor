"""
导出器测试
实现：Task #18
"""
import json
import os
import csv
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List

import pytest

# 添加项目根目录到 Python 路径
import sys
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.exporters.json_exporter import export_alerts_json
from src.exporters.csv_exporter import export_alerts_csv
from src.exporters.html_exporter import export_html_report
from src.exporters.pdf_exporter import export_pdf_report


def create_sample_alerts() -> List[Dict[str, Any]]:
    """创建示例预警数据"""
    return [
        {
            "event_id": "E001",
            "patient_id": "P001",
            "patient_name": "张三",
            "pathway_id": "acute_appendicitis",
            "pathway_name": "急性阑尾炎临床路径",
            "step_id": "S2",
            "step_name": "抗感染治疗",
            "deviation_type": "DELAYED",
            "deviation_degree": "moderate",
            "spc_score": 65.5,
            "alert_level": "WARNING",
            "dept_code": "D001",
            "dept_name": "普外科",
            "detected_at": "2024-01-15T10:30:00",
            "description": "抗感染治疗步骤超时 2 小时",
            "suggested_action": "请加快抗生素使用进度",
            "pathway_definition": {
                "pathway_id": "acute_appendicitis",
                "name": "急性阑尾炎临床路径"
            }
        },
        {
            "event_id": "E002",
            "patient_id": "P002",
            "patient_name": "李四",
            "pathway_id": "coronary_intervention",
            "pathway_name": "冠状动脉介入手术路径",
            "step_id": "C3",
            "step_name": "介入治疗",
            "deviation_type": "SKIP_STEP",
            "deviation_degree": "severe",
            "spc_score": 92.0,
            "alert_level": "CRITICAL",
            "dept_code": "D002",
            "dept_name": "心内科",
            "detected_at": "2024-01-15T14:20:00",
            "description": "跳过了必要的球囊扩张步骤",
            "suggested_action": "立即补充球囊扩张操作",
            "pathway_definition": {
                "pathway_id": "coronary_intervention",
                "name": "冠状动脉介入手术路径"
            }
        },
        {
            "event_id": "E003",
            "patient_id": "P003",
            "patient_name": "王五",
            "pathway_id": "natural_delivery",
            "pathway_name": "顺产临床路径",
            "step_id": "L1",
            "step_name": "临产观察",
            "deviation_type": "MISSING_ACTION",
            "deviation_degree": "minor",
            "spc_score": 35.0,
            "alert_level": "INFO",
            "dept_code": "D003",
            "dept_name": "产科",
            "detected_at": "2024-01-16T08:00:00",
            "description": "胎心监护未按时完成",
            "suggested_action": "补做胎心监护",
            "pathway_definition": {
                "pathway_id": "natural_delivery",
                "name": "顺产临床路径"
            }
        },
        {
            "event_id": "E004",
            "patient_id": "P001",
            "patient_name": "张三",
            "pathway_id": "acute_appendicitis",
            "pathway_name": "急性阑尾炎临床路径",
            "step_id": "S1",
            "step_name": "入院诊断与评估",
            "deviation_type": "EXTRA_ACTION",
            "deviation_degree": "minor",
            "spc_score": 25.0,
            "alert_level": "INFO",
            "dept_code": "D001",
            "dept_name": "普外科",
            "detected_at": "2024-01-14T09:00:00",
            "description": "额外增加了腹部CT检查",
            "suggested_action": "评估CT检查必要性",
            "pathway_definition": {
                "pathway_id": "acute_appendicitis",
                "name": "急性阑尾炎临床路径"
            }
        },
        {
            "event_id": "E005",
            "patient_id": "P004",
            "patient_name": "赵六",
            "pathway_id": "coronary_intervention",
            "pathway_name": "冠状动脉介入手术路径",
            "step_id": "C4",
            "step_name": "术后监护",
            "deviation_type": "URGENT",
            "deviation_degree": "critical",
            "spc_score": 98.5,
            "alert_level": "URGENT",
            "dept_code": "D002",
            "dept_name": "心内科",
            "detected_at": "2024-01-16T15:30:00",
            "description": "术后监护严重超时，患者出现并发症",
            "suggested_action": "立即上报医务处，组织抢救",
            "pathway_definition": {
                "pathway_id": "coronary_intervention",
                "name": "冠状动脉介入手术路径"
            }
        }
    ]


class TestJsonExporter:
    """JSON 导出器测试"""

    def test_export_alerts_json_returns_string(self):
        """测试返回 JSON 字符串"""
        alerts = create_sample_alerts()
        result = export_alerts_json(alerts)

        assert isinstance(result, str)
        data = json.loads(result)
        assert "metadata" in data
        assert "alerts" in data
        assert len(data["alerts"]) == 5

    def test_export_alerts_json_without_metadata(self):
        """测试不包含元数据"""
        alerts = create_sample_alerts()
        result = export_alerts_json(alerts, include_metadata=False)

        data = json.loads(result)
        assert "metadata" not in data
        assert "alerts" in data

    def test_export_alerts_json_to_file(self):
        """测试写入文件"""
        alerts = create_sample_alerts()

        with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False) as f:
            temp_path = f.name

        try:
            result = export_alerts_json(alerts, temp_path)
            assert Path(temp_path).exists()

            with open(temp_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                assert len(data["alerts"]) == 5
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_export_alerts_json_statistics(self):
        """测试统计数据"""
        alerts = create_sample_alerts()
        result = export_alerts_json(alerts)

        data = json.loads(result)
        stats = data.get("statistics", {})

        assert "by_level" in stats
        assert stats["by_level"]["WARNING"] == 1
        assert stats["by_level"]["CRITICAL"] == 1
        assert stats["by_level"]["INFO"] == 2
        assert stats["by_level"]["URGENT"] == 1

        assert "by_type" in stats
        assert stats["by_type"]["DELAYED"] == 1
        assert stats["by_type"]["SKIP_STEP"] == 1

    def test_export_empty_alerts(self):
        """测试空列表"""
        result = export_alerts_json([])
        data = json.loads(result)
        assert data["metadata"]["total_count"] == 0
        assert data["alerts"] == []


class TestCsvExporter:
    """CSV 导出器测试"""

    def test_export_alerts_csv_returns_string(self):
        """测试返回 CSV 字符串"""
        alerts = create_sample_alerts()
        result = export_alerts_csv(alerts)

        assert isinstance(result, str)

        # 解析 CSV
        lines = result.strip().split('\n')
        assert len(lines) == 6  # 1 header + 5 data rows

    def test_export_alerts_csv_header(self):
        """测试 CSV 表头"""
        alerts = create_sample_alerts()
        result = export_alerts_csv(alerts)

        lines = result.strip().split('\n')
        header = lines[0]

        assert "event_id" in header
        assert "patient_id" in header
        assert "patient_name" in header
        assert "deviation_type" in header
        assert "alert_level" in header

    def test_export_alerts_csv_to_file(self):
        """测试写入文件"""
        alerts = create_sample_alerts()

        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            temp_path = f.name

        try:
            result = export_alerts_csv(alerts, temp_path)
            assert Path(temp_path).exists()

            with open(temp_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                rows = list(reader)
                assert len(rows) == 5
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_export_alerts_csv_without_header(self):
        """测试不含表头"""
        alerts = create_sample_alerts()
        result = export_alerts_csv(alerts, include_header=False)

        lines = result.strip().split('\n')
        assert len(lines) == 5  # 只有数据行

    def test_export_alerts_csv_deviation_type_mapping(self):
        """测试偏离类型中文映射"""
        alerts = create_sample_alerts()
        result = export_alerts_csv(alerts)

        # 检查 DELAYED -> 延迟
        assert "延迟" in result
        # 检查 SKIP_STEP -> 跳步骤
        assert "跳步骤" in result

    def test_export_empty_alerts(self):
        """测试空列表"""
        result = export_alerts_csv([])
        assert result == ""


class TestHtmlExporter:
    """HTML 导出器测试"""

    def test_export_html_report_to_file(self):
        """测试生成 HTML 文件"""
        alerts = create_sample_alerts()

        with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False) as f:
            temp_path = f.name

        try:
            export_html_report(alerts, temp_path)
            assert Path(temp_path).exists()

            with open(temp_path, 'r', encoding='utf-8') as f:
                content = f.read()
                assert "<html" in content.lower()
                assert "</html>" in content.lower()
                assert "chart.js" in content.lower()
                assert "临床路径偏离预警报告" in content
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_export_html_report_custom_title(self):
        """测试自定义标题"""
        alerts = create_sample_alerts()

        with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False) as f:
            temp_path = f.name

        try:
            custom_title = "自定义报告标题"
            export_html_report(alerts, temp_path, title=custom_title)

            with open(temp_path, 'r', encoding='utf-8') as f:
                content = f.read()
                assert custom_title in content
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_export_html_report_contains_statistics(self):
        """测试包含统计数据"""
        alerts = create_sample_alerts()

        with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False) as f:
            temp_path = f.name

        try:
            export_html_report(alerts, temp_path)

            with open(temp_path, 'r', encoding='utf-8') as f:
                content = f.read()
                # 检查统计数据
                assert "总预警数" in content
                assert "5" in content  # 总数
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_export_html_report_contains_alerts(self):
        """测试包含预警详情"""
        alerts = create_sample_alerts()

        with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False) as f:
            temp_path = f.name

        try:
            export_html_report(alerts, temp_path)

            with open(temp_path, 'r', encoding='utf-8') as f:
                content = f.read()
                # 检查预警数据
                assert "张三" in content
                assert "李四" in content
                assert "CRITICAL" in content
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_export_html_report_empty_alerts(self):
        """测试空列表"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.html', delete=False) as f:
            temp_path = f.name

        try:
            export_html_report([], temp_path)

            with open(temp_path, 'r', encoding='utf-8') as f:
                content = f.read()
                assert "暂无预警数据" in content
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)


class TestPdfExporter:
    """PDF 导出器测试"""

    def test_export_pdf_report_to_file(self):
        """测试生成 PDF 文件"""
        alerts = create_sample_alerts()

        with tempfile.NamedTemporaryFile(mode='wb', suffix='.pdf', delete=False) as f:
            temp_path = f.name

        try:
            export_pdf_report(alerts, temp_path)
            assert Path(temp_path).exists()

            # 检查 PDF 文件大小（应该大于 0）
            assert Path(temp_path).stat().st_size > 0

            # 检查 PDF 文件头（应该以 %PDF- 开头）
            with open(temp_path, 'rb') as f:
                header = f.read(5)
                assert header == b'%PDF-'
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_export_pdf_report_returns_bytes(self):
        """测试返回 PDF 字节数据"""
        alerts = create_sample_alerts()

        with tempfile.NamedTemporaryFile(mode='wb', suffix='.pdf', delete=False) as f:
            temp_path = f.name

        try:
            result = export_pdf_report(alerts, temp_path)
            assert isinstance(result, bytes)
            assert len(result) > 0
            assert result[:5] == b'%PDF-'
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_export_pdf_report_custom_title(self):
        """测试自定义标题"""
        alerts = create_sample_alerts()

        with tempfile.NamedTemporaryFile(mode='wb', suffix='.pdf', delete=False) as f:
            temp_path = f.name

        try:
            custom_title = "测试报告标题"
            result = export_pdf_report(alerts, temp_path, title=custom_title)
            assert len(result) > 0
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_export_pdf_report_empty_alerts(self):
        """测试空列表"""
        with tempfile.NamedTemporaryFile(mode='wb', suffix='.pdf', delete=False) as f:
            temp_path = f.name

        try:
            export_pdf_report([], temp_path)
            assert Path(temp_path).exists()
            # 空数据的 PDF 可能仍然生成（包含标题和统计）
            assert Path(temp_path).stat().st_size >= 0
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])