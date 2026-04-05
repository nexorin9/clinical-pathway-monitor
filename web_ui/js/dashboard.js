/**
 * Dashboard - 预警仪表盘主逻辑
 * 实时预警卡片更新、WebSocket 推送、图表联动
 */

(function() {
    'use strict';

    // DOM 元素缓存
    const elements = {};

    // 状态
    const state = {
        alerts: [],
        stats: { urgent: 0, critical: 0, warning: 0, info: 0 },
        currentFilters: {
            level: '',
            dept_code: '',
        },
        refreshInterval: null,
        autoRefreshMs: 30000,
    };

    // 预警级别中文映射
    const LEVEL_TEXT = {
        'URGENT': '紧急',
        'CRITICAL': '危急',
        'WARNING': '警告',
        'INFO': '提示',
    };

    // 偏离类型中文映射
    const DEVIATION_TEXT = {
        'DELAYED': '延迟',
        'SKIP_STEP': '跳步骤',
        'MISSING_ACTION': '漏做',
        'EXTRA_ACTION': '多做',
        'WRONG_SEQUENCE': '顺序错误',
    };

    /**
     * 初始化仪表盘
     */
    async function init() {
        console.log('仪表盘初始化中...');

        // 缓存 DOM 元素
        cacheElements();

        // 初始化通知
        await Notifications.init();

        // 初始化图表
        Charts.initAlertLevelChart(elements.alertLevelChart);
        Charts.initDeptChart(elements.deptChart);

        // 设置事件监听
        setupEventListeners();

        // 注册 WebSocket 消息处理器
        ApiClient.onMessage(handleWSMessage);
        ApiClient.onConnection(handleConnectionChange);

        // 尝试连接 WebSocket
        try {
            await ApiClient.connectWS();
        } catch (e) {
            console.warn('WebSocket 连接失败，将使用轮询模式:', e.message);
        }

        // 加载初始数据
        await refreshData();

        // 启动自动刷新
        startAutoRefresh();

        // 更新最后刷新时间
        updateLastRefreshTime();
    }

    /**
     * 缓存 DOM 元素
     */
    function cacheElements() {
        elements.connectionStatus = document.getElementById('connectionStatus');
        elements.lastUpdate = document.getElementById('lastUpdate');
        elements.totalAlerts = document.getElementById('totalAlerts');
        elements.criticalAlerts = document.getElementById('criticalAlerts');
        elements.warningAlerts = document.getElementById('warningAlerts');
        elements.infoAlerts = document.getElementById('infoAlerts');
        elements.alertLevelChart = document.getElementById('alertLevelChart');
        elements.deptChart = document.getElementById('deptChart');
        elements.alertsGrid = document.getElementById('alertsGrid');
        elements.levelFilter = document.getElementById('levelFilter');
        elements.deptFilter = document.getElementById('deptFilter');
        elements.refreshBtn = document.getElementById('refreshBtn');
    }

    /**
     * 设置事件监听
     */
    function setupEventListeners() {
        // 筛选器变化
        elements.levelFilter.addEventListener('change', onFilterChange);
        elements.deptFilter.addEventListener('change', onFilterChange);

        // 刷新按钮
        elements.refreshBtn.addEventListener('click', onRefreshClick);
    }

    /**
     * 处理筛选器变化
     */
    async function onFilterChange() {
        state.currentFilters.level = elements.levelFilter.value;
        state.currentFilters.dept_code = elements.deptFilter.value;

        // 重新获取数据
        await refreshData();
    }

    /**
     * 处理刷新按钮点击
     */
    async function onRefreshClick() {
        await refreshData();
        updateLastRefreshTime();
    }

    /**
     * 处理 WebSocket 消息
     * @param {Object} data - WebSocket 消息数据
     */
    function handleWSMessage(data) {
        console.log('收到 WebSocket 消息:', data);

        // 处理新预警
        if (data.type === 'new_alert' || data.alert) {
            const alert = data.alert || data;
            addAlertCard(alert, true);

            // 发送桌面通知（CRITICAL 及以上）
            Notifications.notify(alert);

            // 更新统计数据
            updateStatsFromAlert(alert);

            // 更新图表
            Charts.updateAlertLevelChart(state.stats);
            updateDeptChartFromAlert(alert);
        }
    }

    /**
     * 处理连接状态变化
     * @param {Object} data - 连接状态数据
     */
    function handleConnectionChange(data) {
        const statusDot = elements.connectionStatus.querySelector('.status-dot');
        const statusText = elements.connectionStatus.querySelector('.status-text');

        if (data.type === 'connected') {
            statusDot.className = 'status-dot connected';
            statusText.textContent = '已连接';
        } else if (data.type === 'disconnected') {
            statusDot.className = 'status-dot disconnected';
            statusText.textContent = '已断开';
        } else if (data.type === 'error') {
            statusDot.className = 'status-dot disconnected';
            statusText.textContent = '连接错误';
        }
    }

    /**
     * 刷新所有数据
     */
    async function refreshData() {
        try {
            // 获取预警列表
            const alertsResult = await ApiClient.fetchAlerts({
                ...state.currentFilters,
                page_size: 100,
            });

            // 获取科室统计
            const deptStatsResult = await ApiClient.fetchDeptStats();

            // 更新状态
            state.alerts = alertsResult.alerts || alertsResult || [];
            const deptStats = deptStatsResult.departments || deptStatsResult || [];

            // 计算统计数据
            state.stats = Charts.aggregateAlertLevels(state.alerts);

            // 更新 UI
            updateStats();
            updateDeptFilter(state.alerts);
            renderAlertCards(state.alerts);
            Charts.updateAlertLevelChart(state.stats);
            Charts.updateDeptChart(deptStats);

            updateLastRefreshTime();

        } catch (error) {
            console.error('刷新数据失败:', error);
            // 如果是 API 不可用，显示友好提示
            if (error.message.includes('Failed to fetch') || error.message.includes('NetworkError')) {
                showApiUnavailable();
            }
        }
    }

    /**
     * 更新统计卡片
     */
    function updateStats() {
        elements.totalAlerts.textContent = state.alerts.length;
        elements.criticalAlerts.textContent = state.stats.urgent + state.stats.critical;
        elements.warningAlerts.textContent = state.stats.warning;
        elements.infoAlerts.textContent = state.stats.info;
    }

    /**
     * 更新科室筛选器
     * @param {Array} alerts - 预警列表
     */
    function updateDeptFilter(alerts) {
        const depts = new Set();
        alerts.forEach(alert => {
            if (alert.dept_name) {
                depts.add(alert.dept_name);
            }
        });

        // 保留第一个"全科室"选项
        const currentValue = elements.deptFilter.value;
        elements.deptFilter.innerHTML = '<option value="">全科室</option>';

        Array.from(depts).sort().forEach(dept => {
            const option = document.createElement('option');
            option.value = dept;
            option.textContent = dept;
            elements.deptFilter.appendChild(option);
        });

        // 恢复之前的选择
        if (currentValue) {
            elements.deptFilter.value = currentValue;
        }
    }

    /**
     * 渲染预警卡片列表
     * @param {Array} alerts - 预警列表
     */
    function renderAlertCards(alerts) {
        if (!alerts || alerts.length === 0) {
            elements.alertsGrid.innerHTML = `
                <div class="alerts-empty">
                    <p>暂无预警数据</p>
                    <p class="alerts-empty-hint">预警信息将在这里实时显示</p>
                </div>
            `;
            return;
        }

        // 按时间倒序排列
        const sortedAlerts = [...alerts].sort((a, b) => {
            const timeA = new Date(a.detected_at || 0).getTime();
            const timeB = new Date(b.detected_at || 0).getTime();
            return timeB - timeA;
        });

        const html = sortedAlerts.map(alert => createAlertCardHTML(alert)).join('');

        // 保留前 50 条预警卡片，避免 DOM 过大
        const recentAlerts = sortedAlerts.slice(0, 50);

        elements.alertsGrid.innerHTML = recentAlerts.map(alert => createAlertCardHTML(alert)).join('');
    }

    /**
     * 添加单个预警卡片（用于 WebSocket 实时推送）
     * @param {Object} alert - 预警对象
     * @param {boolean} prepend - 是否添加到列表开头
     */
    function addAlertCard(alert, prepend = false) {
        // 检查是否已存在
        const existing = document.querySelector(`[data-alert-id="${alert.event_id}"]`);
        if (existing) return;

        const cardHTML = createAlertCardHTML(alert);

        if (prepend) {
            // 插入到开头
            const firstCard = elements.alertsGrid.querySelector('.alert-card');
            if (firstCard) {
                firstCard.insertAdjacentHTML('beforebegin', cardHTML);
            } else {
                // 清空空状态提示
                elements.alertsGrid.innerHTML = cardHTML;
            }
        } else {
            elements.alertsGrid.insertAdjacentHTML('beforeend', cardHTML);
        }

        // 限制卡片数量
        const cards = elements.alertsGrid.querySelectorAll('.alert-card');
        if (cards.length > 50) {
            cards[cards.length - 1].remove();
        }
    }

    /**
     * 创建预警卡片 HTML
     * @param {Object} alert - 预警对象
     * @returns {string} HTML 字符串
     */
    function createAlertCardHTML(alert) {
        const level = alert.level || 'INFO';
        const levelText = LEVEL_TEXT[level] || level;
        const deviationText = DEVIATION_TEXT[alert.deviation_type] || alert.deviation_type || '';
        const detectedAt = formatTime(alert.detected_at);

        return `
            <div class="alert-card ${level.toLowerCase()}" data-alert-id="${alert.event_id || ''}">
                <div class="alert-header">
                    <span class="alert-level ${level.toLowerCase()}">${levelText}</span>
                    <span class="alert-time">${detectedAt}</span>
                </div>
                <div class="alert-body">
                    <div class="alert-patient">${escapeHtml(alert.patient_name || '未知病人')}</div>
                    <div class="alert-message">${escapeHtml(alert.message || '')}</div>
                </div>
                <div class="alert-footer">
                    <span>📁 ${escapeHtml(alert.pathway_name || alert.pathway_id || '未知路径')}</span>
                    <span>🏥 ${escapeHtml(alert.dept_name || '未知科室')}</span>
                    ${deviationText ? `<span>⚠️ ${deviationText}</span>` : ''}
                </div>
            </div>
        `;
    }

    /**
     * 从预警更新统计
     * @param {Object} alert - 预警对象
     */
    function updateStatsFromAlert(alert) {
        const level = (alert.level || '').toUpperCase();

        if (level === 'URGENT') state.stats.urgent++;
        else if (level === 'CRITICAL') state.stats.critical++;
        else if (level === 'WARNING') state.stats.warning++;
        else if (level === 'INFO') state.stats.info++;

        state.alerts.unshift(alert);

        // 更新显示
        elements.totalAlerts.textContent = state.alerts.length;
        elements.criticalAlerts.textContent = state.stats.urgent + state.stats.critical;
        elements.warningAlerts.textContent = state.stats.warning;
        elements.infoAlerts.textContent = state.stats.info;
    }

    /**
     * 从预警更新科室图表
     * @param {Object} alert - 预警对象
     */
    function updateDeptChartFromAlert(alert) {
        // 简化更新：直接重新获取科室统计
        // 完整实现应该增量更新
    }

    /**
     * 格式化时间
     * @param {string} timestamp - ISO 时间字符串
     * @returns {string} 格式化后的时间字符串
     */
    function formatTime(timestamp) {
        if (!timestamp) return '--';

        const date = new Date(timestamp);
        if (isNaN(date.getTime())) return '--';

        const now = new Date();
        const diff = now - date;

        // 1分钟内
        if (diff < 60000) {
            return '刚刚';
        }
        // 1小时内
        if (diff < 3600000) {
            const mins = Math.floor(diff / 60000);
            return `${mins}分钟前`;
        }
        // 24小时内
        if (diff < 86400000) {
            const hours = Math.floor(diff / 3600000);
            return `${hours}小时前`;
        }

        // 完整日期时间
        const month = date.getMonth() + 1;
        const day = date.getDate();
        const hours = date.getHours().toString().padStart(2, '0');
        const mins = date.getMinutes().toString().padStart(2, '0');
        return `${month}/${day} ${hours}:${mins}`;
    }

    /**
     * HTML 转义
     * @param {string} str - 原始字符串
     * @returns {string} 转义后的字符串
     */
    function escapeHtml(str) {
        if (!str) return '';
        const div = document.createElement('div');
        div.textContent = str;
        return div.innerHTML;
    }

    /**
     * 更新最后刷新时间
     */
    function updateLastRefreshTime() {
        const now = new Date();
        const timeStr = now.toLocaleTimeString('zh-CN', {
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit',
        });
        elements.lastUpdate.textContent = `最后更新: ${timeStr}`;
    }

    /**
     * 启动自动刷新
     */
    function startAutoRefresh() {
        if (state.refreshInterval) {
            clearInterval(state.refreshInterval);
        }
        state.refreshInterval = setInterval(refreshData, state.autoRefreshMs);
    }

    /**
     * 停止自动刷新
     */
    function stopAutoRefresh() {
        if (state.refreshInterval) {
            clearInterval(state.refreshInterval);
            state.refreshInterval = null;
        }
    }

    /**
     * 显示 API 不可用提示
     */
    function showApiUnavailable() {
        elements.alertsGrid.innerHTML = `
            <div class="alerts-empty">
                <p>⚠️ 无法连接到 API 服务</p>
                <p class="alerts-empty-hint">请确保后端服务已启动 (默认: http://localhost:8000)</p>
                <button class="btn-refresh" onclick="Dashboard.refresh()" style="margin-top: 1rem;">重试连接</button>
            </div>
        `;
    }

    // 导出全局接口
    window.Dashboard = {
        init,
        refresh: refreshData,
        startAutoRefresh,
        stopAutoRefresh,
    };

    // 页面加载完成后初始化
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', init);
    } else {
        init();
    }

})();
