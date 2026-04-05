/**
 * 甘特图渲染器 - Canvas 实现病人路径时间线
 * 显示预期 vs 实际步骤执行时间，偏离区域高亮
 */

const GanttChart = (function() {
    'use strict';

    // 甘特图配置
    const CONFIG = {
        rowHeight: 50,
        labelWidth: 140,
        minBarWidth: 30,
        padding: 10,
        labelPadding: 12,
        barHeight: 24,
        timelineHeight: 36,
        colors: {
            expected: '#e3e8ee',
            expectedBorder: '#9ca3af',
            actual: '#3b82f6',
            actualEnd: '#2563eb',
            deviation: '#ef4444',
            deviationEnd: '#dc2626',
            warning: '#f59e0b',
            warningEnd: '#d97706',
            completed: '#10b981',
            completedEnd: '#059669',
            pending: '#e3e8ee',
            pendingBorder: '#c5ced9',
            grid: '#e5e8eb',
            label: '#4a5568',
            text: '#1a2633',
            timeline: '#6b7280',
            timelineBg: '#f8f9fa',
        }
    };

    let currentData = null;
    let tooltip = null;
    let onDeviationClick = null;

    /**
     * 初始化甘特图
     * @param {HTMLElement} container - 容器元素
     * @param {Object} options - 配置选项
     */
    function init(container, options = {}) {
        if (!container) {
            console.error('甘特图容器未指定');
            return;
        }

        // 创建 tooltip
        tooltip = document.createElement('div');
        tooltip.className = 'gantt-tooltip';
        document.body.appendChild(tooltip);

        // 如果有初始数据，渲染
        if (options.data) {
            render(container, options.data);
        }

        // 绑定点击事件
        if (options.onDeviationClick) {
            onDeviationClick = options.onDeviationClick;
        }
    }

    /**
     * 渲染甘特图
     * @param {HTMLElement} container - 容器元素
     * @param {Object} data - 路径数据
     */
    function render(container, data) {
        currentData = data;

        // 清空容器
        container.innerHTML = '';

        if (!data || !data.pathway || !data.pathway.steps || data.pathway.steps.length === 0) {
            container.innerHTML = renderEmpty();
            return;
        }

        // 计算时间范围
        const { startTime, endTime, totalHours } = calculateTimeRange(data);

        // 创建甘特图结构
        const ganttEl = document.createElement('div');
        ganttEl.className = 'gantt-chart-wrapper';

        // 创建 Canvas
        const canvas = document.createElement('canvas');
        canvas.className = 'gantt-chart';

        const rows = data.pathway.steps.length + 1; // +1 for timeline
        const width = Math.max(container.clientWidth - 20, totalHours * 20 + CONFIG.labelWidth);
        const height = rows * CONFIG.rowHeight + CONFIG.timelineHeight;

        canvas.width = width;
        canvas.height = height;

        const ctx = canvas.getContext('2d');

        // 渲染
        renderTimeline(ctx, data, startTime, totalHours);
        renderRows(ctx, data, startTime, totalHours);

        ganttEl.appendChild(canvas);
        container.appendChild(ganttEl);

        // 绑定 Canvas 点击事件
        canvas.addEventListener('click', (e) => handleCanvasClick(e, data, startTime, totalHours, canvas));

        // 渲染图例
        const legend = renderLegend();
        container.appendChild(legend);

        // 渲染事件时间线
        if (data.deviations && data.deviations.length > 0) {
            const timeline = renderEventTimeline(data);
            container.appendChild(timeline);
        }
    }

    /**
     * 计算时间范围
     */
    function calculateTimeRange(data) {
        const enrolledAt = new Date(data.patient.enrolled_at);
        const steps = data.pathway.steps;
        const currentStepIndex = data.current_step ? data.current_step.index : steps.length - 1;

        // 计算总时间：入院时间 + 所有已完成步骤的预期时间 + 当前步骤的预期时间
        let totalExpectedHours = 0;
        steps.forEach((step, i) => {
            if (i <= currentStepIndex) {
                totalExpectedHours += (step.expected_duration_hours || 8);
            }
        });

        // 如果有实际事件，使用实际时间范围
        let latestEventTime = enrolledAt;
        if (data.deviations && data.deviations.length > 0) {
            data.deviations.forEach(dev => {
                const devTime = new Date(dev.detected_at);
                if (devTime > latestEventTime) {
                    latestEventTime = devTime;
                }
            });
        }

        const latestTime = latestEventTime > new Date(enrolledAt.getTime() + totalExpectedHours * 3600000)
            ? latestEventTime
            : new Date(enrolledAt.getTime() + totalExpectedHours * 3600000);

        const totalHours = Math.max(
            (latestTime - enrolledAt) / 3600000,
            totalExpectedHours
        ) + 4; // 额外4小时缓冲

        return {
            startTime: enrolledAt,
            endTime: new Date(enrolledAt.getTime() + totalHours * 3600000),
            totalHours: totalHours
        };
    }

    /**
     * 渲染时间轴
     */
    function renderTimeline(ctx, data, startTime, totalHours) {
        const x = CONFIG.labelWidth;
        const y = 0;
        const width = ctx.canvas.width - CONFIG.labelWidth;
        const height = CONFIG.timelineHeight;

        // 背景
        ctx.fillStyle = CONFIG.colors.timelineBg;
        ctx.fillRect(x, y, width, height);

        // 绘制刻度
        const tickCount = Math.min(Math.floor(totalHours / 4) + 1, 12);
        const tickInterval = totalHours / tickCount;

        ctx.fillStyle = CONFIG.colors.timeline;
        ctx.font = '11px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif';
        ctx.textAlign = 'center';

        for (let i = 0; i <= tickCount; i++) {
            const hours = i * tickInterval;
            const tickX = x + (hours / totalHours) * width;

            // 刻度线
            ctx.strokeStyle = CONFIG.colors.grid;
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.moveTo(tickX, y);
            ctx.lineTo(tickX, height);
            ctx.stroke();

            // 时间标签
            const tickTime = new Date(startTime.getTime() + hours * 3600000);
            const label = formatTimeLabel(tickTime);
            ctx.fillText(label, tickX, y + height - 10);
        }

        // 底部边框
        ctx.strokeStyle = CONFIG.colors.grid;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.moveTo(x, y + height);
        ctx.lineTo(x + width, y + height);
        ctx.stroke();
    }

    /**
     * 渲染行（步骤）
     */
    function renderRows(ctx, data, startTime, totalHours) {
        const steps = data.pathway.steps;
        const currentStepIndex = data.current_step ? data.current_step.index : -1;
        const enrolledAt = new Date(data.patient.enrolled_at);

        // 计算每个步骤的预期和实际时间
        let cumulativeHours = 0;

        steps.forEach((step, i) => {
            const rowY = CONFIG.timelineHeight + i * CONFIG.rowHeight;
            const barAreaX = CONFIG.labelWidth;
            const barAreaWidth = ctx.canvas.width - CONFIG.labelWidth;

            // 标签背景
            ctx.fillStyle = i % 2 === 0 ? '#f8f9fa' : '#fff';
            ctx.fillRect(0, rowY, CONFIG.labelWidth, CONFIG.rowHeight);

            // 标签文字
            ctx.fillStyle = CONFIG.colors.label;
            ctx.font = '13px -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif';
            ctx.textAlign = 'left';
            const label = truncateText(ctx, step.name, CONFIG.labelWidth - CONFIG.labelPadding * 2);
            ctx.fillText(label, CONFIG.labelPadding, rowY + CONFIG.rowHeight / 2 + 5);

            // 标签边框
            ctx.strokeStyle = CONFIG.colors.grid;
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.moveTo(CONFIG.labelWidth, rowY);
            ctx.lineTo(CONFIG.labelWidth, rowY + CONFIG.rowHeight);
            ctx.stroke();

            // 计算该步骤的时间范围
            const stepExpectedHours = step.expected_duration_hours || 8;
            const stepStartHours = cumulativeHours;
            const stepEndHours = cumulativeHours + stepExpectedHours;

            // 绘制预期条（背景虚线框）
            const expectedX = barAreaX + (stepStartHours / totalHours) * barAreaWidth;
            const expectedWidth = Math.max((stepExpectedHours / totalHours) * barAreaWidth, CONFIG.minBarWidth);

            ctx.strokeStyle = CONFIG.colors.expectedBorder;
            ctx.lineWidth = 1;
            ctx.setLineDash([4, 4]);
            ctx.strokeRect(expectedX, rowY + (CONFIG.rowHeight - CONFIG.barHeight - 8) / 2, expectedWidth, CONFIG.barHeight);
            ctx.setLineDash([]);

            // 绘制实际条
            let actualHours = stepExpectedHours;
            let barColor = CONFIG.colors.completed;
            let barColorEnd = CONFIG.colors.completedEnd;
            let isDeviation = false;

            // 检查偏离
            if (data.deviations && data.deviations.length > 0) {
                const stepDeviations = data.deviations.filter(d => d.step_id === step.step_id);
                if (stepDeviations.length > 0) {
                    const latestDev = stepDeviations[0];
                    if (latestDev.alert_level === 'CRITICAL' || latestDev.alert_level === 'URGENT') {
                        actualHours = stepExpectedHours * 1.5;
                        barColor = CONFIG.colors.deviation;
                        barColorEnd = CONFIG.colors.deviationEnd;
                        isDeviation = true;
                    } else if (latestDev.alert_level === 'WARNING') {
                        actualHours = stepExpectedHours * 1.2;
                        barColor = CONFIG.colors.warning;
                        barColorEnd = CONFIG.colors.warningEnd;
                    }
                }
            }

            // 如果是当前步骤或之后的步骤，显示待完成状态
            if (i > currentStepIndex) {
                barColor = CONFIG.colors.pending;
                barColorEnd = CONFIG.colors.pendingBorder;
                actualHours = stepExpectedHours * 0.3;
            } else if (i === currentStepIndex) {
                // 当前步骤用实际进度
                actualHours = Math.min(actualHours, stepExpectedHours);
            }

            const actualX = barAreaX + (stepStartHours / totalHours) * barAreaWidth;
            const actualWidth = Math.max((actualHours / totalHours) * barAreaWidth, CONFIG.minBarWidth);

            // 渐变条
            const gradient = ctx.createLinearGradient(actualX, 0, actualX + actualWidth, 0);
            gradient.addColorStop(0, barColor);
            gradient.addColorStop(1, barColorEnd);
            ctx.fillStyle = gradient;

            // 圆角矩形
            const barY = rowY + (CONFIG.rowHeight - CONFIG.barHeight) / 2;
            roundRect(ctx, actualX, barY, actualWidth, CONFIG.barHeight, 4);

            // 存储偏离信息用于点击检测
            if (isDeviation) {
                ctx.deviationData = ctx.deviationData || [];
                ctx.deviationData.push({
                    x: actualX,
                    y: barY,
                    width: actualWidth,
                    height: CONFIG.barHeight,
                    deviation: stepDeviations[0],
                    step: step
                });
            }

            // 行底边框
            ctx.strokeStyle = CONFIG.colors.grid;
            ctx.lineWidth = 1;
            ctx.beginPath();
            ctx.moveTo(0, rowY + CONFIG.rowHeight);
            ctx.lineTo(ctx.canvas.width, rowY + CONFIG.rowHeight);
            ctx.stroke();

            cumulativeHours += stepExpectedHours;
        });
    }

    /**
     * 处理 Canvas 点击
     */
    function handleCanvasClick(e, data, startTime, totalHours, canvas) {
        const rect = canvas.getBoundingClientRect();
        const x = e.clientX - rect.left;
        const y = e.clientY - rect.top;

        // 检查是否点击了偏离区域
        const deviationData = canvas.deviationData || [];
        for (const dev of deviationData) {
            if (x >= dev.x && x <= dev.x + dev.width &&
                y >= dev.y && y <= dev.y + dev.height) {
                showDeviationTooltip(e.clientX, e.clientY, dev.deviation, dev.step);
                if (onDeviationClick) {
                    onDeviationClick(dev.deviation, dev.step);
                }
                return;
            }
        }

        // 隐藏 tooltip
        hideTooltip();
    }

    /**
     * 显示偏离详情弹窗
     */
    function showDeviationTooltip(x, y, deviation, step) {
        const levelClass = (deviation.alert_level || 'INFO').toLowerCase();
        const deviationTypeMap = {
            'DELAYED': '延迟',
            'SKIP_STEP': '跳步骤',
            'MISSING_ACTION': '漏做',
            'EXTRA_ACTION': '多做',
            'WRONG_SEQUENCE': '顺序错误'
        };

        tooltip.innerHTML = `
            <div class="tooltip-header">
                <span class="tooltip-title">${step.name}</span>
                <span class="tooltip-level ${levelClass}">${deviation.alert_level}</span>
            </div>
            <div class="tooltip-body">
                <div class="tooltip-row">
                    <span class="tooltip-label">偏离类型</span>
                    <span class="tooltip-value">${deviationTypeMap[deviation.deviation_type] || deviation.deviation_type}</span>
                </div>
                <div class="tooltip-row">
                    <span class="tooltip-label">偏离程度</span>
                    <span class="tooltip-value">${deviation.deviation_degree || 'N/A'}</span>
                </div>
                <div class="tooltip-row">
                    <span class="tooltip-label">SPC评分</span>
                    <span class="tooltip-value">${deviation.spc_score || 'N/A'}</span>
                </div>
                <div class="tooltip-row">
                    <span class="tooltip-label">发生时间</span>
                    <span class="tooltip-value">${formatDateTime(deviation.detected_at)}</span>
                </div>
                ${deviation.description ? `
                <div class="tooltip-deviation">
                    <div class="tooltip-deviation-text">${deviation.description}</div>
                </div>` : ''}
            </div>
        `;

        // 定位
        const tooltipWidth = 320;
        const tooltipHeight = 280;
        let left = x + 15;
        let top = y - tooltipHeight / 2;

        // 边界检测
        if (left + tooltipWidth > window.innerWidth) {
            left = x - tooltipWidth - 15;
        }
        if (top < 10) {
            top = 10;
        }
        if (top + tooltipHeight > window.innerHeight) {
            top = window.innerHeight - tooltipHeight - 10;
        }

        tooltip.style.left = left + 'px';
        tooltip.style.top = top + 'px';
        tooltip.classList.add('visible');
    }

    /**
     * 隐藏 tooltip
     */
    function hideTooltip() {
        tooltip.classList.remove('visible');
    }

    /**
     * 渲染空状态
     */
    function renderEmpty() {
        return `
            <div class="gantt-empty">
                <div class="gantt-empty-icon">📋</div>
                <div class="gantt-empty-text">暂无路径数据</div>
            </div>
        `;
    }

    /**
     * 渲染图例
     */
    function renderLegend() {
        const legend = document.createElement('div');
        legend.className = 'gantt-legend';
        legend.innerHTML = `
            <div class="legend-item">
                <span class="legend-color legend-expected"></span>
                <span>预期时间</span>
            </div>
            <div class="legend-item">
                <span class="legend-color legend-actual"></span>
                <span>实际时间</span>
            </div>
            <div class="legend-item">
                <span class="legend-color legend-completed"></span>
                <span>已完成</span>
            </div>
            <div class="legend-item">
                <span class="legend-color legend-deviation"></span>
                <span>偏离</span>
            </div>
            <div class="legend-item">
                <span class="legend-color legend-warning"></span>
                <span>预警</span>
            </div>
        `;
        return legend;
    }

    /**
     * 渲染事件时间线
     */
    function renderEventTimeline(data) {
        const container = document.createElement('div');
        container.className = 'event-timeline';

        const title = document.createElement('div');
        title.className = 'event-timeline-title';
        title.textContent = '偏离事件时间线';
        container.appendChild(title);

        const list = document.createElement('ul');
        list.className = 'event-list';

        data.deviations.slice(0, 10).forEach(dev => {
            const item = document.createElement('li');
            item.className = 'event-item';

            let dotClass = 'normal';
            if (dev.alert_level === 'CRITICAL' || dev.alert_level === 'URGENT') {
                dotClass = 'deviation';
            } else if (dev.alert_level === 'WARNING') {
                dotClass = 'warning';
            }

            const deviationTypeMap = {
                'DELAYED': '延迟',
                'SKIP_STEP': '跳步骤',
                'MISSING_ACTION': '漏做',
                'EXTRA_ACTION': '多做',
                'WRONG_SEQUENCE': '顺序错误'
            };

            item.innerHTML = `
                <span class="event-dot ${dotClass}"></span>
                <div class="event-content">
                    <div class="event-time">${formatDateTime(dev.detected_at)}</div>
                    <div class="event-text">
                        <strong>${deviationTypeMap[dev.deviation_type] || dev.deviation_type}</strong>
                        ${dev.description ? `- ${dev.description}` : ''}
                    </div>
                </div>
            `;

            list.appendChild(item);
        });

        container.appendChild(list);
        return container;
    }

    /**
     * 绘制圆角矩形
     */
    function roundRect(ctx, x, y, width, height, radius) {
        ctx.beginPath();
        ctx.moveTo(x + radius, y);
        ctx.lineTo(x + width - radius, y);
        ctx.quadraticCurveTo(x + width, y, x + width, y + radius);
        ctx.lineTo(x + width, y + height - radius);
        ctx.quadraticCurveTo(x + width, y + height, x + width - radius, y + height);
        ctx.lineTo(x + radius, y + height);
        ctx.quadraticCurveTo(x, y + height, x, y + height - radius);
        ctx.lineTo(x, y + radius);
        ctx.quadraticCurveTo(x, y, x + radius, y);
        ctx.closePath();
        ctx.fill();
    }

    /**
     * 截断文本
     */
    function truncateText(ctx, text, maxWidth) {
        const ellipsis = '...';
        let width = ctx.measureText(text).width;
        if (width <= maxWidth) return text;

        while (width > maxWidth - ctx.measureText(ellipsis).width) {
            text = text.slice(0, -1);
            width = ctx.measureText(text).width;
        }
        return text + ellipsis;
    }

    /**
     * 格式化时间标签
     */
    function formatTimeLabel(date) {
        const hours = date.getHours();
        const minutes = date.getMinutes();
        const month = date.getMonth() + 1;
        const day = date.getDate();

        if (hours === 0 && minutes === 0) {
            return `${month}/${day}`;
        }
        return `${hours}:${minutes.toString().padStart(2, '0')}`;
    }

    /**
     * 格式化日期时间
     */
    function formatDateTime(dateStr) {
        if (!dateStr) return 'N/A';
        const date = new Date(dateStr);
        return date.toLocaleString('zh-CN', {
            year: 'numeric',
            month: '2-digit',
            day: '2-digit',
            hour: '2-digit',
            minute: '2-digit'
        });
    }

    /**
     * 销毁甘特图
     */
    function destroy() {
        if (tooltip && tooltip.parentNode) {
            tooltip.parentNode.removeChild(tooltip);
        }
        tooltip = null;
        currentData = null;
    }

    // 导出公共接口
    return {
        init,
        render,
        destroy,
        hideTooltip
    };
})();

// 导出为全局变量
window.GanttChart = GanttChart;
