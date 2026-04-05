"""
SPC 统计过程控制引擎
基于 SPC（统计过程控制）方法量化临床路径执行过程中的偏离程度

支持的控制图方法：
- X-bar chart（均值图）：用于分析步骤执行时间的稳定性
- I-MR chart（个体-移动极差图）：用于分析单个病人路径执行的变异
- CUSUM（累积和控制图）：用于检测过程中小幅度但持续的偏移
"""
import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from src.engine.rules import AlertLevel


@dataclass
class ControlLimits:
    """
    控制图控制限

    Attributes:
        cl: 中心线（Center Line）
        ucl: 上控制限（Upper Control Limit）
        lcl: 下控制限（Lower Control Limit）
    """
    cl: float
    ucl: float
    lcl: float

    def is_within_limits(self, value: float) -> bool:
        """判断值是否在控制限内"""
        return self.lcl <= value <= self.ucl

    def to_dict(self) -> Dict[str, float]:
        """序列化为字典"""
        return {
            "cl": self.cl,
            "ucl": self.ucl,
            "lcl": self.lcl,
        }


@dataclass
class SPCResult:
    """
    SPC 分析结果

    Attributes:
        value: 当前观测值
        control_limits: 控制限
        is_violation: 是否超出控制限
        deviation_score: 偏离分数（0-100）
        alert_level: 预警级别
        cusum: 累积和（如果启用）
        description: 分析描述
    """
    value: float
    control_limits: ControlLimits
    is_violation: bool
    deviation_score: float
    alert_level: AlertLevel
    cusum: Optional[float] = None
    description: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """序列化为字典"""
        result = {
            "value": self.value,
            "control_limits": self.control_limits.to_dict(),
            "is_violation": self.is_violation,
            "deviation_score": self.deviation_score,
            "alert_level": self.alert_level.value,
            "description": self.description,
        }
        if self.cusum is not None:
            result["cusum"] = self.cusum
        return result


class SPCEngine:
    """
    SPC 统计过程控制引擎

    用于量化临床路径执行过程中的偏离程度，支持：
    - X-bar chart：基于历史数据计算控制限
    - I-MR chart：个体值与移动极差图
    - CUSUM：累积和控制图
    - 偏离分数计算：0-100
    - 预警级别判定：INFO/WARNING/CRITICAL
    """

    # SPC 常数（用于 I-MR 图）
    D2 = 1.128  # n=2 时的常数
    D3 = 0.0    # n=2 时的常数（MR 图下限恒为0）
    D4 = 3.267  # n=2 时的常数（用于 UCL of MR）
    A2 = 0.853  # n=2 时用于 X-bar chart 的常数

    # CUSUM 默认参数
    DEFAULT_CUSUM_K = 0.5  # 参考值偏移（标准差的倍数）
    DEFAULT_CUSUM_H = 5.0  # 决策边界

    def __init__(
        self,
        historical_data: Optional[List[float]] = None,
        target_value: Optional[float] = None,
        use_cusum: bool = True,
        cusum_k: float = DEFAULT_CUSUM_K,
        cusum_h: float = DEFAULT_CUSUM_H,
    ):
        """
        初始化 SPC 引擎

        Args:
            historical_data: 历史数据（用于计算控制限）
            target_value: 目标值（默认为历史数据均值）
            use_cusum: 是否启用 CUSUM
            cusum_k: CUSUM 参考值偏移（标准差的倍数）
            cusum_h: CUSUM 决策边界
        """
        self.historical_data = historical_data or []
        self.target_value = target_value
        self.use_cusum = use_cusum
        self.cusum_k = cusum_k
        self.cusum_h = cusum_h

        # 预计算控制限
        self._xbar_limits: Optional[ControlLimits] = None
        self._imr_limits: Optional[Tuple[ControlLimits, ControlLimits]] = None

        if self.historical_data:
            self._calculate_control_limits()

        # CUSUM 累积和
        self._cusum_positive = 0.0  # 正向偏移累积
        self._cusum_negative = 0.0  # 负向偏移累积

    def _calculate_control_limits(self) -> None:
        """基于历史数据预计算控制限"""
        if not self.historical_data or len(self.historical_data) < 2:
            return

        # X-bar 控制限
        self._xbar_limits = self.calculate_xbar_control_limits(self.historical_data)

        # I-MR 控制限
        self._imr_limits = self.calculate_imr_control_limits(self.historical_data)

    def calculate_xbar_control_limits(
        self,
        data: List[float],
        sigma_multiplier: float = 3.0,
    ) -> ControlLimits:
        """
        计算 X-bar 控制图的控制限

        X-bar chart 用于监控过程均值，基于子组数据的均值判断过程是否稳定

        Args:
            data: 历史数据列表
            sigma_multiplier: 控制限倍数（默认3σ）

        Returns:
            ControlLimits: 包含中心线、上控制限、下控制限
        """
        if len(data) < 2:
            # 数据不足，返回默认值（基于 target_value 或 0）
            cl = self.target_value if self.target_value is not None else (data[0] if data else 0)
            return ControlLimits(cl=cl, ucl=cl * 1.5, lcl=max(0, cl * 0.5))

        # 计算均值和标准差
        mean = sum(data) / len(data)
        variance = sum((x - mean) ** 2 for x in data) / (len(data) - 1)
        std_dev = math.sqrt(variance) if variance > 0 else 0.01

        # X-bar chart 的标准误差 = σ / sqrt(n)，但这里假设每个数据点是单个观测值
        # 对于连续数据的监控，使用简化的方法
        # 控制限 = 均值 ± 3 * 标准差
        ucl = mean + sigma_multiplier * std_dev
        lcl = mean - sigma_multiplier * std_dev

        # 确保 lcl 不为负（对于时间等非负指标）
        if lcl < 0:
            lcl = 0

        return ControlLimits(cl=mean, ucl=ucl, lcl=lcl)

    def calculate_imr_control_limits(
        self,
        data: List[float],
        sigma_multiplier: float = 3.0,
    ) -> Tuple[ControlLimits, ControlLimits]:
        """
        计算 I-MR（个体值-移动极差）控制图的控制限

        I-MR chart 用于监控单个观测值的变异，适用于：
        - 每个病人路径执行时间
        - 单个步骤的持续时间

        Args:
            data: 历史数据列表
            sigma_multiplier: 控制限倍数（默认3σ）

        Returns:
            Tuple[ControlLimits, ControlLimits]: (I控制限, MR控制限)
        """
        if len(data) < 2:
            cl = self.target_value if self.target_value is not None else (data[0] if data else 0)
            return (
                ControlLimits(cl=cl, ucl=cl * 1.5, lcl=max(0, cl * 0.5)),
                ControlLimits(cl=0, ucl=0, lcl=0),
            )

        # I（个体值）控制限
        mean = sum(data) / len(data)
        variance = sum((x - mean) ** 2 for x in data) / (len(data) - 1)
        std_dev = math.sqrt(variance) if variance > 0 else 0.01

        i_ucl = mean + sigma_multiplier * std_dev
        i_lcl = mean - sigma_multiplier * std_dev
        if i_lcl < 0:
            i_lcl = 0

        i_limits = ControlLimits(cl=mean, ucl=i_ucl, lcl=i_lcl)

        # MR（移动极差）控制限
        # MR_i = |x_i - x_{i-1}|
        moving_ranges = [abs(data[i] - data[i - 1]) for i in range(1, len(data))]
        mr_mean = sum(moving_ranges) / len(moving_ranges) if moving_ranges else 0

        # MR 控制限使用 D2 和 D4 常数（n=2 时）
        mr_ucl = self.D4 * mr_mean
        mr_lcl = self.D3 * mr_mean  # 通常为0

        mr_limits = ControlLimits(cl=mr_mean, ucl=mr_ucl, lcl=mr_lcl)

        return (i_limits, mr_limits)

    def detect_spc_violation(
        self,
        value: float,
        control_limits: Optional[ControlLimits] = None,
    ) -> bool:
        """
        检测当前值是否超出控制限

        Args:
            value: 当前观测值
            control_limits: 控制限（如果为None，使用预计算的控制限）

        Returns:
            bool: 是否超出控制限
        """
        if control_limits is None:
            if self._xbar_limits is not None:
                control_limits = self._xbar_limits
            else:
                return False

        return not control_limits.is_within_limits(value)

    def calculate_cusum(
        self,
        value: float,
        target: Optional[float] = None,
        k: Optional[float] = None,
    ) -> Tuple[float, float]:
        """
        计算 CUSUM（累积和控制图）值

        CUSUM 用于检测过程中小幅度但持续的偏移，比 Shewhart 图更敏感

        Args:
            value: 当前观测值
            target: 目标值（默认为预设置或历史数据均值）
            k: 参考值偏移（标准差的倍数），默认0.5

        Returns:
            Tuple[float, float]: (正向CUSUM, 负向CUSUM)
        """
        if target is None:
            if self.target_value is not None:
                target = self.target_value
            elif self._xbar_limits is not None:
                target = self._xbar_limits.cl
            else:
                target = sum(self.historical_data) / len(self.historical_data) if self.historical_data else 0

        if k is None:
            k = self.cusum_k

        # 计算标准差
        if self.historical_data and len(self.historical_data) >= 2:
            mean = sum(self.historical_data) / len(self.historical_data)
            variance = sum((x - mean) ** 2 for x in self.historical_data) / (len(self.historical_data) - 1)
            std_dev = math.sqrt(variance) if variance > 0 else 1.0
        else:
            std_dev = 1.0

        # CUSUM 计算
        # C+ = max(0, C+ + (x - μ - kσ))
        # C- = max(0, C- - (x - μ + kσ))
        cusum_pos = max(0, self._cusum_positive + (value - target - k * std_dev))
        cusum_neg = max(0, self._cusum_negative - (value - target + k * std_dev))

        self._cusum_positive = cusum_pos
        self._cusum_negative = cusum_neg

        return (cusum_pos, cusum_neg)

    def reset_cusum(self) -> None:
        """重置 CUSUM 累积和"""
        self._cusum_positive = 0.0
        self._cusum_negative = 0.0

    def calculate_deviation_score(
        self,
        value: float,
        control_limits: Optional[ControlLimits] = None,
        use_cusum: bool = False,
    ) -> float:
        """
        计算偏离分数（0-100）

        分数计算逻辑：
        - 0-20: 正常范围内
        - 20-40: 轻微偏离（1-2σ 范围）
        - 40-60: 中度偏离（2-3σ 范围）
        - 60-80: 严重偏离（超过3σ）
        - 80-100: 危急偏离（远超控制限）

        Args:
            value: 当前观测值
            control_limits: 控制限
            use_cusum: 是否使用 CUSUM 计算分数

        Returns:
            float: 偏离分数（0-100）
        """
        if control_limits is None:
            if self._xbar_limits is not None:
                control_limits = self._xbar_limits
            else:
                # 无法计算，返回0
                return 0.0

        # 计算偏离程度（相对于控制限范围）
        range_size = control_limits.ucl - control_limits.lcl
        if range_size == 0:
            range_size = 1.0

        cl = control_limits.cl

        if control_limits.is_within_limits(value):
            # 在控制限内，根据与中心线的距离计算轻微分数
            distance_from_cl = abs(value - cl)
            max_distance = max(abs(control_limits.ucl - cl), abs(cl - control_limits.lcl))

            if max_distance == 0:
                max_distance = 1.0

            ratio = distance_from_cl / max_distance
            # 范围内：0-20分
            score = ratio * 20
            return min(20.0, score)

        else:
            # 超出控制限
            if value > control_limits.ucl:
                # 超出上限
                excess = value - control_limits.ucl
            else:
                # 超出下限
                excess = control_limits.lcl - value

            # 计算相对于控制范围的超出程度
            ratio = excess / range_size

            # 超出控制限：40-100分
            if ratio <= 0.5:
                score = 40 + ratio * 40  # 40-60
            elif ratio <= 1.0:
                score = 60 + (ratio - 0.5) * 40  # 60-80
            else:
                score = 80 + min(20, (ratio - 1.0) * 20)  # 80-100

            return min(100.0, max(40.0, score))

    def determine_alert_level(
        self,
        deviation_score: float,
    ) -> AlertLevel:
        """
        根据偏离分数确定预警级别

        Args:
            deviation_score: 偏离分数（0-100）

        Returns:
            AlertLevel: 预警级别
        """
        return AlertLevel.from_score(deviation_score)

    def analyze(
        self,
        value: float,
        control_limits: Optional[ControlLimits] = None,
        use_cusum: Optional[bool] = None,
    ) -> SPCResult:
        """
        综合分析：检测控制限偏离、计算 CUSUM、计算偏离分数、确定预警级别

        Args:
            value: 当前观测值
            control_limits: 控制限（如果为None，使用预计算的控制限）
            use_cusum: 是否启用 CUSUM（如果为None，使用引擎设置）

        Returns:
            SPCResult: SPC 分析结果
        """
        if control_limits is None:
            control_limits = self._xbar_limits

        if use_cusum is None:
            use_cusum = self.use_cusum

        # 检测是否超出控制限
        is_violation = False
        if control_limits is not None:
            is_violation = self.detect_spc_violation(value, control_limits)

        # 计算 CUSUM（仅当有历史数据或预计算了控制限时使用）
        cusum = None
        has_valid_baseline = (
            (self.historical_data and len(self.historical_data) >= 2) or
            self.target_value is not None or
            self._xbar_limits is not None
        )
        if use_cusum and has_valid_baseline:
            cusum_pos, cusum_neg = self.calculate_cusum(value)
            cusum = cusum_pos + cusum_neg

            # 如果 CUSUM 超过决策边界，也视为违规
            if cusum >= self.cusum_h:
                is_violation = True

        # 计算偏离分数
        deviation_score = 0.0
        if control_limits is not None:
            deviation_score = self.calculate_deviation_score(value, control_limits, use_cusum and has_valid_baseline)
        elif cusum is not None and has_valid_baseline:
            # 仅基于 CUSUM 计算分数
            deviation_score = min(100.0, (cusum / self.cusum_h) * 80)

        # 确定预警级别
        alert_level = self.determine_alert_level(deviation_score)

        # 生成描述
        description = self._generate_description(value, control_limits, is_violation, deviation_score, cusum)

        return SPCResult(
            value=value,
            control_limits=control_limits or ControlLimits(cl=0, ucl=0, lcl=0),
            is_violation=is_violation,
            deviation_score=deviation_score,
            alert_level=alert_level,
            cusum=cusum,
            description=description,
        )

    def _generate_description(
        self,
        value: float,
        control_limits: Optional[ControlLimits],
        is_violation: bool,
        deviation_score: float,
        cusum: Optional[float],
    ) -> str:
        """生成分析结果描述"""
        if not is_violation:
            return f"值 {value:.2f} 在控制限内，运行正常"

        if control_limits is None:
            return f"检测到偏离，分数 {deviation_score:.1f}"

        if value > control_limits.ucl:
            excess = value - control_limits.ucl
            return f"值 {value:.2f} 超出上限 {control_limits.ucl:.2f}，偏离 +{excess:.2f}，分数 {deviation_score:.1f}"
        else:
            excess = control_limits.lcl - value
            return f"值 {value:.2f} 低于下限 {control_limits.lcl:.2f}，偏离 -{excess:.2f}，分数 {deviation_score:.1f}"

    def update_historical_data(self, new_data: List[float]) -> None:
        """
        更新历史数据并重新计算控制限

        Args:
            new_data: 新的历史数据
        """
        self.historical_data.extend(new_data)
        self._calculate_control_limits()

    def get_control_limits(self) -> Optional[ControlLimits]:
        """获取当前的控制限"""
        return self._xbar_limits

    def get_imr_limits(self) -> Optional[Tuple[ControlLimits, ControlLimits]]:
        """获取 I-MR 控制限"""
        return self._imr_limits


def create_spc_engine_from_pathway(
    pathway_data: List[Dict[str, Any]],
    time_field: str = "duration_hours",
) -> SPCEngine:
    """
    从路径数据创建 SPC 引擎

    Args:
        pathway_data: 路径步骤历史数据列表
        time_field: 时间字段名

    Returns:
        SPCEngine: 初始化好的 SPC 引擎
    """
    durations = []
    for item in pathway_data:
        if time_field in item:
            durations.append(float(item[time_field]))

    return SPCEngine(historical_data=durations if durations else None)


if __name__ == "__main__":
    # 示例用法
    engine = SPCEngine(historical_data=[2.0, 2.5, 2.3, 2.7, 2.1, 2.4, 2.2, 2.6, 2.8, 2.0])

    print("X-bar Control Limits:", engine._xbar_limits)
    print("I-MR Control Limits:", engine._imr_limits)

    # 分析新数据点
    result = engine.analyze(3.5)
    print(f"Value: {result.value}")
    print(f"Violation: {result.is_violation}")
    print(f"Deviation Score: {result.deviation_score}")
    print(f"Alert Level: {result.alert_level}")
    print(f"Description: {result.description}")