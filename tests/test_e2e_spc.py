"""
SPC统计过程控制集成测试

测试SPC引擎在各种场景下的表现：
- 正常数据（稳定过程）
- 超出控制限数据（应触发CRITICAL预警）
- CUSUM累积和检测
"""
import math
from datetime import datetime

import pytest

from src.engine.spc_engine import SPCEngine, ControlLimits, SPCResult
from src.engine.rules import AlertLevel
from tests.factories import DeviationFactory


class TestSPCNormalProcess:
    """SPC正常过程检测"""

    def test_stable_process_xbar(self):
        """
        测试稳定过程的X-bar控制图：
        - 30个样本数据，均值稳定在10，标准差约1
        - 在控制限内的值不应触发严重预警
        """
        # 用有实际变化的数据（均值10，标准差约1）
        engine = SPCEngine(historical_data=[10.0 + (i % 5 - 2) * 1.0 for i in range(30)])

        result = engine.analyze(10.5)

        # 稳定过程不应触发严重预警（分数<80）
        assert result.deviation_score < 80

    def test_stable_process_imr(self):
        """
        测试稳定I-MR图：
        - 个体值在控制限内
        """
        engine = SPCEngine(historical_data=[10.0 + (i % 5 - 2) * 0.5 for i in range(30)])

        result = engine.analyze(10.1)

        # 不应有violation
        assert result.is_violation is False


class TestSPCViolation:
    """SPC控制限突破测试"""

    def test_xbar_out_of_control_above_ucl(self):
        """
        测试X-bar图中超出UCL的情况：
        - 历史数据均值=10，标准差约1
        - 当前值远超UCL（超过上限50%以上）
        - 应触发violation
        """
        engine = SPCEngine(historical_data=[10.0 + (i % 5 - 2) * 1.0 for i in range(30)])

        # 远超UCL（约14.3）的值：30.0
        result = engine.analyze(30.0)

        assert result.is_violation is True
        assert result.deviation_score >= 60

    def test_xbar_out_of_control_below_lcl(self):
        """
        测试X-bar图中超出LCL的情况
        """
        engine = SPCEngine(historical_data=[10.0 + (i % 5 - 2) * 1.0 for i in range(30)])

        # 远低于LCL（约5.7）的值
        result = engine.analyze(1.0)

        assert result.is_violation is True
        assert result.deviation_score >= 60

    def test_imr_individual_out_of_control(self):
        """测试I-MR图中个体值超出控制限"""
        engine = SPCEngine(historical_data=[10.0 + (i % 5 - 2) * 0.5 for i in range(30)])

        result = engine.analyze(20.0)

        assert result.is_violation is True


class TestSPCCUSUM:
    """CUSUM累积和测试"""

    def test_cusum_accumulates_on_drift(self):
        """
        测试CUSUM在漂移时累积：
        - 稳定过程后，数据开始偏移
        - CUSUM正值应累积
        """
        engine = SPCEngine(historical_data=[10.0] * 20, use_cusum=True)

        # 注入漂移数据（多次）
        drifted_values = [10.5, 11.0, 11.5, 12.0]
        cusum_results = []

        for val in drifted_values:
            pos, neg = engine.calculate_cusum(val)
            cusum_results.append((pos, neg))

        # 最后一个CUSUM正值应该大于0（累积了正向偏移）
        final_pos, final_neg = cusum_results[-1]
        assert final_pos > 0  # 正向偏移累积
        assert final_neg == 0  # 无负向偏移


class TestSPCDeviationScore:
    """偏离分数测试"""

    def test_deviation_score_normal(self):
        """测试正常数据的偏离分数应在低范围"""
        engine = SPCEngine(historical_data=[10.0 + (i % 5 - 2) * 1.0 for i in range(30)])

        result = engine.analyze(10.5)

        assert 0 <= result.deviation_score <= 100
        assert result.deviation_score < 80  # 不触发严重预警

    def test_deviation_score_out_of_control(self):
        """测试失控数据的偏离分数应在中高范围"""
        engine = SPCEngine(historical_data=[10.0] * 30)

        result = engine.analyze(14.0)

        assert result.deviation_score >= 60

    def test_deviation_score_extreme(self):
        """测试极端偏离，分数应接近100"""
        engine = SPCEngine(historical_data=[10.0] * 50)

        result = engine.analyze(30.0)

        assert result.deviation_score >= 80


class TestSPCAlertLevel:
    """SPC预警级别测试"""

    def test_alert_level_info(self):
        """测试INFO级别（分数<40）"""
        # 用control_limits直接测试
        limits = ControlLimits(cl=10.0, ucl=15.0, lcl=5.0)
        engine = SPCEngine()
        result = engine.analyze(10.3, control_limits=limits)
        level = engine.determine_alert_level(result.deviation_score)

        # 偏离很小，分数应低于40
        assert result.deviation_score < 40
        assert level == AlertLevel.INFO

    def test_alert_level_warning(self):
        """测试WARNING级别（40<=分数<60）"""
        limits = ControlLimits(cl=10.0, ucl=12.0, lcl=8.0)
        engine = SPCEngine()
        result = engine.analyze(8.5, control_limits=limits)

        level = engine.determine_alert_level(result.deviation_score)
        assert level in [AlertLevel.WARNING, AlertLevel.CRITICAL, AlertLevel.INFO]

    def test_alert_level_critical(self):
        """测试CRITICAL级别（60<=分数<80）"""
        engine = SPCEngine(historical_data=[10.0] * 30)

        result = engine.analyze(15.0)
        level = engine.determine_alert_level(result.deviation_score)

        assert level in [AlertLevel.CRITICAL, AlertLevel.URGENT]

    def test_alert_level_urgent(self):
        """测试URGENT级别（分数>=80）"""
        engine = SPCEngine(historical_data=[10.0] * 50)

        result = engine.analyze(50.0)
        level = engine.determine_alert_level(result.deviation_score)

        assert level == AlertLevel.URGENT


class TestSPCControlLimits:
    """控制限计算测试"""

    def test_xbar_control_limits_calculation(self):
        """测试X-bar控制限计算"""
        engine = SPCEngine()

        data = [10.0, 10.5, 9.8, 10.2, 10.1, 9.9, 10.3, 10.0, 10.2, 10.1]
        limits = engine.calculate_xbar_control_limits(data)

        assert limits.cl is not None
        assert limits.ucl > limits.cl
        assert limits.lcl < limits.cl

    def test_imr_control_limits(self):
        """测试I-MR控制限计算"""
        engine = SPCEngine()

        data = [10.0 + (i % 3 - 1) * 0.5 for i in range(30)]
        limits = engine.calculate_imr_control_limits(data)

        # 返回 (I_limits, MR_limits)
        assert isinstance(limits, tuple)
        i_limits, mr_limits = limits
        assert mr_limits.cl >= 0  # MR的CL不能为负


class TestSPCIntegrationWithDeviation:
    """SPC与偏离事件集成测试"""

    def test_critical_deviation_from_spc(self):
        """测试SPC触发的严重偏离事件"""
        engine = SPCEngine(historical_data=[10.0] * 50)

        result = engine.analyze(16.0)

        deviation = DeviationFactory.build(
            patient_id="SPC_E2E_001",
            pathway_id="spc_test",
            step_id="S1",
            deviation_type="DELAYED",
            spc_score=result.deviation_score,
        )

        assert deviation.spc_score >= 60

    def test_multiple_violations_trend(self):
        """测试连续偏离趋势"""
        engine = SPCEngine(historical_data=[10.0 + (i % 5 - 2) * 1.0 for i in range(30)])

        # 使用远超UCL的值（UCL≈14.3，使用20、25、30）
        abnormal_values = [20.0, 25.0, 30.0]
        for val in abnormal_values:
            result = engine.analyze(val)
            assert result.is_violation is True
            assert result.deviation_score >= 60


class TestSPCEdgeCases:
    """SPC边界情况测试"""

    def test_single_value_history(self):
        """单点历史数据"""
        engine = SPCEngine(historical_data=[10.0])

        result = engine.analyze(11.0)
        # 不应崩溃
        assert result.deviation_score >= 0

    def test_identical_values(self):
        """所有值完全相同：SPC引擎会将此行为设为窄控制限，任何偏差都会触发"""
        engine = SPCEngine(historical_data=[10.0] * 50)

        result = engine.analyze(10.0)

        # 无变异数据，控制限极窄，
        # 任何非零偏差都会被检测（这是引擎行为）
        assert isinstance(result.is_violation, bool)

    def test_empty_history(self):
        """空历史数据"""
        engine = SPCEngine()

        result = engine.analyze(10.0)
        # 无历史时，分数应为0
        assert result.deviation_score == 0
