/**
 * Charts - Chart.js 图表实现
 * 预警级别分布饼图、科室分布柱状图
 */

const Charts = (function() {
    'use strict';

    // 预警级别颜色映射
    const LEVEL_COLORS = {
        'URGENT': '#b71c1c',
        'CRITICAL': '#d32f2f',
        'WARNING': '#f57c00',
        'INFO': '#388e3c',
    };

    // 科室分布颜色列表
    const DEPT_COLORS = [
        '#1a73e8',
        '#0d47a1',
        '#00897b',
        '#43a047',
        '#f4511e',
        '#6d4c41',
        '#546e7a',
        '#7b1fa2',
        '#c2185b',
        '#0097a7',
    ];

    let alertLevelChart = null;
    let deptChart = null;

    // 默认图表配置
    const defaultChartOptions = {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
            legend: {
                position: 'bottom',
                labels: {
                    padding: 20,
                    usePointStyle: true,
                    font: {
                        size: 12,
                    },
                },
            },
        },
    };

    /**
     * 初始化预警级别饼图
     * @param {HTMLCanvasElement} canvas - Canvas 元素
     */
    function initAlertLevelChart(canvas) {
        if (alertLevelChart) {
            alertLevelChart.destroy();
        }

        const ctx = canvas.getContext('2d');
        alertLevelChart = new Chart(ctx, {
            type: 'doughnut',
            data: {
                labels: ['紧急 (URGENT)', '危急 (CRITICAL)', '警告 (WARNING)', '提示 (INFO)'],
                datasets: [{
                    data: [0, 0, 0, 0],
                    backgroundColor: [
                        LEVEL_COLORS.URGENT,
                        LEVEL_COLORS.CRITICAL,
                        LEVEL_COLORS.WARNING,
                        LEVEL_COLORS.INFO,
                    ],
                    borderWidth: 2,
                    borderColor: '#fff',
                }],
            },
            options: {
                ...defaultChartOptions,
                cutout: '55%',
                plugins: {
                    ...defaultChartOptions.plugins,
                    title: {
                        display: false,
                    },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                const total = context.dataset.data.reduce((a, b) => a + b, 0);
                                const value = context.raw;
                                const percentage = total > 0 ? ((value / total) * 100).toFixed(1) : 0;
                                return `${context.label}: ${value} (${percentage}%)`;
                            },
                        },
                    },
                },
            },
        });

        return alertLevelChart;
    }

    /**
     * 初始化科室分布柱状图
     * @param {HTMLCanvasElement} canvas - Canvas 元素
     */
    function initDeptChart(canvas) {
        if (deptChart) {
            deptChart.destroy();
        }

        const ctx = canvas.getContext('2d');
        deptChart = new Chart(ctx, {
            type: 'bar',
            data: {
                labels: [],
                datasets: [{
                    label: '预警数量',
                    data: [],
                    backgroundColor: DEPT_COLORS,
                    borderWidth: 0,
                    borderRadius: 4,
                }],
            },
            options: {
                ...defaultChartOptions,
                plugins: {
                    ...defaultChartOptions.plugins,
                    legend: {
                        display: false,
                    },
                    tooltip: {
                        callbacks: {
                            title: function(contexts) {
                                return contexts[0].label;
                            },
                            label: function(context) {
                                return `预警数量: ${context.raw}`;
                            },
                        },
                    },
                },
                scales: {
                    x: {
                        grid: {
                            display: false,
                        },
                        ticks: {
                            maxRotation: 45,
                            minRotation: 0,
                            font: {
                                size: 11,
                            },
                        },
                    },
                    y: {
                        beginAtZero: true,
                        ticks: {
                            stepSize: 1,
                            font: {
                                size: 11,
                            },
                        },
                        title: {
                            display: true,
                            text: '预警数量',
                        },
                    },
                },
            },
        });

        return deptChart;
    }

    /**
     * 更新预警级别图表
     * @param {Object} stats - 统计数据 { urgent: 0, critical: 0, warning: 0, info: 0 }
     */
    function updateAlertLevelChart(stats) {
        if (!alertLevelChart) return;

        alertLevelChart.data.datasets[0].data = [
            stats.urgent || 0,
            stats.critical || 0,
            stats.warning || 0,
            stats.info || 0,
        ];
        alertLevelChart.update('none');
    }

    /**
     * 更新科室分布图表
     * @param {Array} deptStats - 科室统计数据 [{ dept_name: '内科', count: 10 }, ...]
     */
    function updateDeptChart(deptStats) {
        if (!deptChart) return;

        const sorted = [...deptStats].sort((a, b) => b.count - a.count).slice(0, 10);

        deptChart.data.labels = sorted.map(d => d.dept_name || '未知');
        deptChart.data.datasets[0].data = sorted.map(d => d.count || 0);

        // 限制颜色数量
        deptChart.data.datasets[0].backgroundColor = DEPT_COLORS.slice(0, sorted.length);

        deptChart.update('none');
    }

    /**
     * 获取预警级别统计数据
     * @param {Array} alerts - 预警列表
     * @returns {Object} { urgent, critical, warning, info }
     */
    function aggregateAlertLevels(alerts) {
        const stats = { urgent: 0, critical: 0, warning: 0, info: 0 };

        alerts.forEach(alert => {
            const level = (alert.level || '').toLowerCase();
            if (level === 'urgent') stats.urgent++;
            else if (level === 'critical') stats.critical++;
            else if (level === 'warning') stats.warning++;
            else if (level === 'info') stats.info++;
        });

        return stats;
    }

    /**
     * 获取科室统计数据
     * @param {Array} alerts - 预警列表
     * @returns {Array} [{ dept_name: '内科', count: 10 }, ...]
     */
    function aggregateDeptStats(alerts) {
        const deptMap = {};

        alerts.forEach(alert => {
            const deptName = alert.dept_name || '未知科室';
            if (!deptMap[deptName]) {
                deptMap[deptName] = 0;
            }
            deptMap[deptName]++;
        });

        return Object.entries(deptMap)
            .map(([dept_name, count]) => ({ dept_name, count }))
            .sort((a, b) => b.count - a.count);
    }

    /**
     * 销毁所有图表
     */
    function destroyAll() {
        if (alertLevelChart) {
            alertLevelChart.destroy();
            alertLevelChart = null;
        }
        if (deptChart) {
            deptChart.destroy();
            deptChart = null;
        }
    }

    return {
        initAlertLevelChart,
        initDeptChart,
        updateAlertLevelChart,
        updateDeptChart,
        aggregateAlertLevels,
        aggregateDeptStats,
        destroyAll,
    };
})();

// 导出为全局变量
window.Charts = Charts;
