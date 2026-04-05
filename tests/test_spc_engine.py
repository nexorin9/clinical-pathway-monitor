"""
SPC 统计过程控制引擎测试
测试 X-bar chart、I-MR chart、CUSUM、偏离分数计算、预警级别判定
"""
import pytest
from src.engine.spc_engine import (
    SPCEngine,
    ControlLimits,
    SPCResult,
    create_spc_engine_from_pathway,
)
from src.engine.rules import AlertLevel


class TestControlLimits:
    """测试 ControlLimits 数据类"""

    def test_control_limits_creation(self):
        """测试创建控制限"""
        limits = ControlLimits(cl=10.0, ucl=15.0, lcl=5.0)

        assert limits.cl == 10.0
        assert limits.ucl == 15.0
        assert limits.lcl == 5.0

    def test_is_within_limits(self):
        """测试判断值是否在控制限内"""
        limits = ControlLimits(cl=10.0, ucl=15.0, lcl=5.0)

        assert limits.is_within_limits(10.0) is True  # 正好在中心线
        assert limits.is_within_limits(12.0) is True  # 在控制限内
        assert limits.is_within_limits(5.0) is True   # 正好在下限
        assert limits.is_within_limits(15.0) is True  # 正好在上限
        assert limits.is_within_limits(3.0) is False  # 低于下限
        assert limits.is_within_limits(17.0) is False  # 高于上限

    def test_to_dict(self):
        """测试控制限序列化"""
        limits = ControlLimits(cl=10.0, ucl=15.0, lcl=5.0)
        d = limits.to_dict()

        assert d["cl"] == 10.0
        assert d["ucl"] == 15.0
        assert d["lcl"] == 5.0


class TestSPCEngineXbar:
    """测试 SPC 引擎 X-bar 控制图"""

    def test_xbar_control_limits_normal_data(self):
        """测试正常数据的 X-bar 控制限计算"""
        data = [2.0, 2.1, 2.3, 2.0, 2.2, 2.1, 2.4, 2.0, 2.3, 2.1]
        engine = SPCEngine(historical_data=data)

        limits = engine._xbar_limits
        assert limits is not None
        assert limits.cl > 0  # 中心线应该是正数
        assert limits.ucl > limits.cl  # 上限大于中心线
        assert limits.lcl < limits.cl  # 下限小于中心线
        assert limits.lcl >= 0  # 下限非负

    def test_xbar_control_limits_single_value(self):
        """测试单数据点的 X-bar 控制限计算"""
        data = [2.0]
        engine = SPCEngine(historical_data=data)

        limits = engine.calculate_xbar_control_limits(data)
        assert limits.cl == 2.0
        assert limits.ucl == 3.0  # 1.5 倍

    def test_xbar_control_limits_empty_data(self):
        """测试空数据的 X-bar 控制限计算"""
        engine = SPCEngine()

        limits = engine.calculate_xbar_control_limits([])
        assert limits.cl == 0

    def test_xbar_control_limits_with_target(self):
        """测试指定目标值的 X-bar 控制限"""
        data = [2.0, 2.1, 2.3, 2.0]
        engine = SPCEngine(historical_data=data, target_value=2.0)

        assert engine.target_value == 2.0


class TestSPCEngineIMR:
    """测试 SPC 引擎 I-MR 控制图"""

    def test_imr_control_limits(self):
        """测试 I-MR 控制限计算"""
        data = [2.0, 2.1, 2.3, 2.0, 2.2, 2.1, 2.4, 2.0, 2.3, 2.1]
        engine = SPCEngine(historical_data=data)

        i_limits, mr_limits = engine._imr_limits
        assert i_limits is not None
        assert mr_limits is not None

        # I 图：中心线应该是均值
        assert i_limits.ucl > i_limits.cl
        assert i_limits.lcl < i_limits.cl

        # MR 图：下限通常为0
        assert mr_limits.lcl == 0
        assert mr_limits.ucl > mr_limits.cl

    def test_imr_single_value(self):
        """测试单数据点的 I-MR 控制限"""
        data = [2.0]
        engine = SPCEngine(historical_data=data)

        i_limits, mr_limits = engine.calculate_imr_control_limits(data)
        assert i_limits.cl == 2.0
        assert mr_limits.cl == 0


class TestSPCEngineViolation:
    """测试 SPC 引擎违规检测"""

    def test_detect_violation_within_limits(self):
        """测试在控制限内的值不构成违规"""
        limits = ControlLimits(cl=10.0, ucl=15.0, lcl=5.0)
        engine = SPCEngine(historical_data=[10.0])

        assert engine.detect_spc_violation(12.0, limits) is False
        assert engine.detect_spc_violation(5.0, limits) is False

    def test_detect_violation_outside_limits(self):
        """测试超出控制限的值构成违规"""
        limits = ControlLimits(cl=10.0, ucl=15.0, lcl=5.0)
        engine = SPCEngine(historical_data=[10.0])

        assert engine.detect_spc_violation(16.0, limits) is True
        assert engine.detect_spc_violation(3.0, limits) is True

    def test_detect_violation_no_precalculated_limits(self):
        """测试没有预计算控制限时"""
        engine = SPCEngine()
        limits = ControlLimits(cl=10.0, ucl=15.0, lcl=5.0)

        # 应该使用传入的控制限
        assert engine.detect_spc_violation(12.0, limits) is False
        assert engine.detect_spc_violation(16.0, limits) is True


class TestSPCEngineCUSUM:
    """测试 SPC 引擎 CUSUM 累积和控制图"""

    def test_cusum_calculation(self):
        """测试 CUSUM 计算"""
        data = [10.0, 10.5, 10.2, 10.3, 10.1]
        engine = SPCEngine(historical_data=data, target_value=10.0, use_cusum=True)

        # 正常值应该不会导致 CUSUM 增长
        cusum_pos, cusum_neg = engine.calculate_cusum(10.0)
        assert cusum_pos >= 0
        assert cusum_neg >= 0

    def test_cusum_positive_drift(self):
        """测试正向偏移检测"""
        engine = SPCEngine(historical_data=[10.0] * 10, target_value=10.0, use_cusum=True)

        # 持续高于目标的值
        engine.reset_cusum()
        for _ in range(5):
            cusum_pos, cusum_neg = engine.calculate_cusum(11.0)

        # 应该有正向累积
        assert cusum_pos > 0

    def test_cusum_negative_drift(self):
        """测试负向偏移检测"""
        engine = SPCEngine(historical_data=[10.0] * 10, target_value=10.0, use_cusum=True)

        # 持续低于目标的值
        engine.reset_cusum()
        for _ in range(5):
            cusum_pos, cusum_neg = engine.calculate_cusum(9.0)

        # 应该有负向累积
        assert cusum_neg > 0

    def test_reset_cusum(self):
        """测试重置 CUSUM"""
        engine = SPCEngine(historical_data=[10.0] * 10, target_value=10.0, use_cusum=True)

        engine.calculate_cusum(11.0)
        engine.reset_cusum()

        # 重置后 CUSUM 应该为0
        cusum_pos, cusum_neg = engine.calculate_cusum(10.0)
        assert cusum_pos == 0
        assert cusum_neg == 0


class TestSPCEngineDeviationScore:
    """测试偏离分数计算"""

    def test_deviation_score_within_limits(self):
        """测试控制限内的偏离分数（应该较低）"""
        limits = ControlLimits(cl=10.0, ucl=15.0, lcl=5.0)
        engine = SPCEngine(historical_data=[10.0])

        score = engine.calculate_deviation_score(12.0, limits)
        assert 0 <= score <= 20  # 范围内应该是0-20分

    def test_deviation_score_at_center_line(self):
        """测试正好在中心线上的分数（应该接近0）"""
        limits = ControlLimits(cl=10.0, ucl=15.0, lcl=5.0)
        engine = SPCEngine(historical_data=[10.0])

        score = engine.calculate_deviation_score(10.0, limits)
        assert score < 10  # 接近0

    def test_deviation_score_slightly_outside(self):
        """测试轻微超出控制限"""
        limits = ControlLimits(cl=10.0, ucl=15.0, lcl=5.0)
        engine = SPCEngine(historical_data=[10.0])

        score = engine.calculate_deviation_score(16.0, limits)  # 略超上限
        assert 40 <= score <= 60

    def test_deviation_score_far_outside(self):
        """测试严重超出控制限"""
        limits = ControlLimits(cl=10.0, ucl=15.0, lcl=5.0)
        engine = SPCEngine(historical_data=[10.0])

        score = engine.calculate_deviation_score(25.0, limits)  # 远超高上限
        assert 80 <= score <= 100

    def test_deviation_score_below_lower_limit(self):
        """测试低于下限"""
        limits = ControlLimits(cl=10.0, ucl=15.0, lcl=5.0)
        engine = SPCEngine(historical_data=[10.0])

        score = engine.calculate_deviation_score(2.0, limits)
        assert score >= 40  # 超出下限应该是中高分

    def test_deviation_score_no_limits(self):
        """测试没有控制限时"""
        engine = SPCEngine()

        score = engine.calculate_deviation_score(10.0)
        assert score == 0.0


class TestSPCEngineAlertLevel:
    """测试预警级别判定"""

    def test_alert_level_info(self):
        """测试 INFO 级别（0-39分）"""
        engine = SPCEngine()

        assert engine.determine_alert_level(0) == AlertLevel.INFO
        assert engine.determine_alert_level(20) == AlertLevel.INFO
        assert engine.determine_alert_level(39) == AlertLevel.INFO

    def test_alert_level_warning(self):
        """测试 WARNING 级别（40-59分）"""
        engine = SPCEngine()

        assert engine.determine_alert_level(40) == AlertLevel.WARNING
        assert engine.determine_alert_level(50) == AlertLevel.WARNING
        assert engine.determine_alert_level(59) == AlertLevel.WARNING

    def test_alert_level_critical(self):
        """测试 CRITICAL 级别（60-79分）"""
        engine = SPCEngine()

        assert engine.determine_alert_level(60) == AlertLevel.CRITICAL
        assert engine.determine_alert_level(70) == AlertLevel.CRITICAL
        assert engine.determine_alert_level(79) == AlertLevel.CRITICAL

    def test_alert_level_urgent(self):
        """测试 URGENT 级别（80-100分）"""
        engine = SPCEngine()

        assert engine.determine_alert_level(80) == AlertLevel.URGENT
        assert engine.determine_alert_level(90) == AlertLevel.URGENT
        assert engine.determine_alert_level(100) == AlertLevel.URGENT


class TestSPCEngineAnalyze:
    """测试综合分析"""

    def test_analyze_normal_value(self):
        """测试正常值的分析结果"""
        data = [2.0, 2.1, 2.3, 2.0, 2.2, 2.1, 2.4, 2.0, 2.3, 2.1]
        engine = SPCEngine(historical_data=data)

        result = engine.analyze(2.2)

        assert isinstance(result, SPCResult)
        assert result.value == 2.2
        assert result.is_violation is False
        assert result.deviation_score < 40
        assert result.alert_level in [AlertLevel.INFO, AlertLevel.WARNING]

    def test_analyze_abnormal_value(self):
        """测试异常值的分析结果"""
        data = [2.0, 2.1, 2.3, 2.0, 2.2, 2.1, 2.4, 2.0, 2.3, 2.1]
        engine = SPCEngine(historical_data=data)

        result = engine.analyze(5.0)  # 远超控制限

        assert result.is_violation is True
        assert result.deviation_score >= 40
        assert result.alert_level in [AlertLevel.WARNING, AlertLevel.CRITICAL, AlertLevel.URGENT]

    def test_analyze_with_custom_limits(self):
        """测试使用自定义控制限的分析"""
        engine = SPCEngine()
        custom_limits = ControlLimits(cl=10.0, ucl=20.0, lcl=0.0)

        result = engine.analyze(15.0, control_limits=custom_limits)

        assert result.control_limits == custom_limits
        assert result.is_violation is False

    def test_analyze_with_cusum_enabled(self):
        """测试启用 CUSUM 的分析"""
        engine = SPCEngine(historical_data=[10.0] * 20, target_value=10.0, use_cusum=True)

        # 多次分析，累积偏移
        for _ in range(10):
            result = engine.analyze(10.5)

        # CUSUM 应该被计算
        assert result.cusum is not None

    def test_analyze_result_to_dict(self):
        """测试分析结果序列化"""
        data = [2.0, 2.1, 2.3, 2.0, 2.2]
        engine = SPCEngine(historical_data=data)

        result = engine.analyze(2.5)
        d = result.to_dict()

        assert "value" in d
        assert "control_limits" in d
        assert "is_violation" in d
        assert "deviation_score" in d
        assert "alert_level" in d


class TestSPCEngineUpdate:
    """测试 SPC 引擎更新"""

    def test_update_historical_data(self):
        """测试更新历史数据"""
        engine = SPCEngine(historical_data=[1.0, 2.0, 3.0])

        original_limits = engine._xbar_limits
        engine.update_historical_data([4.0, 5.0])

        assert len(engine.historical_data) == 5
        assert engine._xbar_limits is not None

    def test_get_control_limits(self):
        """测试获取控制限"""
        data = [2.0, 2.1, 2.3, 2.0]
        engine = SPCEngine(historical_data=data)

        limits = engine.get_control_limits()
        assert limits is not None
        assert limits.cl > 0

    def test_get_imr_limits(self):
        """测试获取 I-MR 控制限"""
        data = [2.0, 2.1, 2.3, 2.0]
        engine = SPCEngine(historical_data=data)

        imr_limits = engine.get_imr_limits()
        assert imr_limits is not None
        assert len(imr_limits) == 2


class TestCreateSPCEngineFromPathway:
    """测试从路径数据创建 SPC 引擎"""

    def test_create_from_pathway_dict(self):
        """测试从路径字典创建引擎"""
        pathway_data = [
            {"duration_hours": 2.0},
            {"duration_hours": 2.5},
            {"duration_hours": 2.3},
            {"duration_hours": 2.1},
        ]

        engine = create_spc_engine_from_pathway(pathway_data, time_field="duration_hours")
        assert engine is not None
        assert len(engine.historical_data) == 4

    def test_create_from_pathway_empty(self):
        """测试空路径数据"""
        engine = create_spc_engine_from_pathway([], time_field="duration_hours")
        assert engine is not None
        assert len(engine.historical_data) == 0


class TestSPCIntegration:
    """SPC 引擎集成测试"""

    def test_clinical_pathway_duration_monitoring(self):
        """测试临床路径执行时间监控场景"""
        # 模拟历史正常执行时间
        historical_times = [48.0, 50.0, 49.5, 51.0, 48.5, 50.5, 49.0, 50.0, 48.0, 49.5]
        engine = SPCEngine(historical_data=historical_times, target_value=50.0)

        # 测试正常执行时间
        result = engine.analyze(49.0)
        assert result.is_violation is False
        assert result.deviation_score < 30

        # 测试稍超预期的执行时间
        result = engine.analyze(55.0)
        # 可能在控制限内或外，取决于计算

        # 测试严重超时
        result = engine.analyze(72.0)
        assert result.is_violation is True
        assert result.deviation_score >= 40
        assert result.alert_level in [AlertLevel.WARNING, AlertLevel.CRITICAL, AlertLevel.URGENT]

    def test_cusum_drift_detection(self):
        """测试 CUSUM 漂移检测"""
        # 初始正常数据
        initial_data = [10.0] * 20
        engine = SPCEngine(historical_data=initial_data, target_value=10.0, use_cusum=True)

        # 检测到小幅度但持续的偏移
        engine.reset_cusum()
        for _ in range(15):
            result = engine.analyze(10.3)

        # 应该检测到漂移
        assert result.cusum is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])