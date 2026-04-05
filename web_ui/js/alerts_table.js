/**
 * Alerts Table - 预警表格渲染
 */

const AlertsTable = (function() {
    'use strict';

    // Table configuration
    let config = {
        tableContainer: null,
        loadingState: null,
        onViewDetail: null
    };

    // Sort state
    let sortState = {
        column: 'detected_at',
        direction: 'desc'
    };

    // Current data
    let currentAlerts = [];

    /**
     * Initialize table renderer
     */
    function init(options) {
        config = {
            ...config,
            ...options
        };
    }

    /**
     * Show loading state
     */
    function showLoading() {
        if (!config.tableContainer) return;

        config.tableContainer.innerHTML = `
            <div class="loading-state">
                <div class="loading-spinner"></div>
                <p>加载中...</p>
            </div>
        `;
    }

    /**
     * Show error state
     */
    function showError(message) {
        if (!config.tableContainer) return;

        config.tableContainer.innerHTML = `
            <div class="empty-state">
                <div class="empty-state-icon">⚠️</div>
                <h4>加载失败</h4>
                <p>${escapeHtml(message)}</p>
            </div>
        `;
    }

    /**
     * Show empty state
     */
    function showEmpty() {
        if (!config.tableContainer) return;

        config.tableContainer.innerHTML = `
            <div class="empty-state">
                <div class="empty-state-icon">📋</div>
                <h4>暂无预警数据</h4>
                <p>当前筛选条件下没有预警记录</p>
            </div>
        `;
    }

    /**
     * Render alerts table
     */
    function render(alerts, options) {
        if (!config.tableContainer) return;

        // Store callbacks
        if (options && options.onViewDetail) {
            config.onViewDetail = options.onViewDetail;
        }

        // Store current data
        currentAlerts = alerts || [];

        // Show empty state if no data
        if (!currentAlerts.length) {
            showEmpty();
            return;
        }

        // Sort alerts
        const sortedAlerts = sortAlerts(currentAlerts);

        // Build table HTML
        const tableHtml = `
            <table class="alerts-table">
                <thead>
                    <tr>
                        ${buildHeaderCell('detected_at', '发生时间')}
                        ${buildHeaderCell('alert_level', '级别')}
                        ${buildHeaderCell('patient_name', '病人')}
                        ${buildHeaderCell('pathway_name', '路径')}
                        ${buildHeaderCell('deviation_type', '偏离类型')}
                        ${buildHeaderCell('spc_score', '分数')}
                        ${buildHeaderCell('dept_name', '科室')}
                        <th>操作</th>
                    </tr>
                </thead>
                <tbody>
                    ${sortedAlerts.map(alert => buildTableRow(alert)).join('')}
                </tbody>
            </table>
        `;

        config.tableContainer.innerHTML = tableHtml;

        // Bind sort header clicks
        bindSortHeaders();

        // Bind view buttons
        bindViewButtons();
    }

    /**
     * Build table header cell
     */
    function buildHeaderCell(column, label) {
        const isSorted = sortState.column === column;
        const sortIcon = isSorted
            ? (sortState.direction === 'asc' ? '▲' : '▼')
            : '↕';

        return `
            <th data-column="${column}" class="${isSorted ? 'sorted' : ''}">
                ${label}
                <span class="sort-icon">${sortIcon}</span>
            </th>
        `;
    }

    /**
     * Build table row
     */
    function buildTableRow(alert) {
        const levelClass = alert.alert_level ? alert.alert_level.toLowerCase() : '';
        const scoreClass = getScoreClass(alert.spc_score);

        return `
            <tr data-alert-id="${alert.event_id}">
                <td class="time-cell">${formatDateTime(alert.detected_at)}</td>
                <td>
                    <span class="alert-level-badge ${levelClass}">${alert.alert_level_cn || alert.alert_level}</span>
                </td>
                <td class="patient-cell">${escapeHtml(alert.patient_name || alert.patient_id)}</td>
                <td>${escapeHtml(alert.pathway_name || alert.pathway_id || '-')}</td>
                <td class="deviation-type-cell">${alert.deviation_type_cn || alert.deviation_type}</td>
                <td class="spc-score-cell ${scoreClass}">${alert.spc_score}</td>
                <td class="dept-cell">${escapeHtml(alert.dept_name || alert.dept_code || '-')}</td>
                <td class="action-cell">
                    <button class="btn-view" data-action="view" data-alert-id="${alert.event_id}">查看</button>
                </td>
            </tr>
        `;
    }

    /**
     * Get score class based on value
     */
    function getScoreClass(score) {
        if (score >= 70) return 'high';
        if (score >= 40) return 'medium';
        return 'low';
    }

    /**
     * Sort alerts based on current sort state
     */
    function sortAlerts(alerts) {
        const column = sortState.column;
        const direction = sortState.direction;
        const multiplier = direction === 'asc' ? 1 : -1;

        return [...alerts].sort(function(a, b) {
            let valueA = a[column];
            let valueB = b[column];

            // Handle null/undefined
            if (valueA == null) valueA = '';
            if (valueB == null) valueB = '';

            // Numeric columns
            if (['spc_score', 'deviation_degree'].includes(column)) {
                valueA = Number(valueA) || 0;
                valueB = Number(valueB) || 0;
                return (valueA - valueB) * multiplier;
            }

            // Date columns
            if (column === 'detected_at') {
                valueA = new Date(valueA).getTime() || 0;
                valueB = new Date(valueB).getTime() || 0;
                return (valueA - valueB) * multiplier;
            }

            // String columns
            valueA = String(valueA).toLowerCase();
            valueB = String(valueB).toLowerCase();
            if (valueA < valueB) return -1 * multiplier;
            if (valueA > valueB) return 1 * multiplier;
            return 0;
        });
    }

    /**
     * Bind sort header click events
     */
    function bindSortHeaders() {
        if (!config.tableContainer) return;

        const headers = config.tableContainer.querySelectorAll('th[data-column]');
        headers.forEach(function(header) {
            header.addEventListener('click', function() {
                const column = header.dataset.column;

                // Toggle direction if same column, otherwise reset to desc
                if (sortState.column === column) {
                    sortState.direction = sortState.direction === 'asc' ? 'desc' : 'asc';
                } else {
                    sortState.column = column;
                    sortState.direction = 'desc';
                }

                // Re-render table
                render(currentAlerts, { onViewDetail: config.onViewDetail });
            });
        });
    }

    /**
     * Bind view button click events
     */
    function bindViewButtons() {
        if (!config.tableContainer) return;

        const buttons = config.tableContainer.querySelectorAll('[data-action="view"]');
        buttons.forEach(function(btn) {
            btn.addEventListener('click', function() {
                const alertId = btn.dataset.alertId;
                const alert = currentAlerts.find(function(a) {
                    return a.event_id === alertId;
                });

                if (alert && config.onViewDetail) {
                    config.onViewDetail(alert);
                }
            });
        });
    }

    /**
     * Format datetime for display
     */
    function formatDateTime(dateStr) {
        if (!dateStr) return '-';
        const date = new Date(dateStr);
        return date.toLocaleString('zh-CN', {
            year: 'numeric',
            month: '2-digit',
            day: '2-digit',
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit'
        });
    }

    /**
     * Escape HTML to prevent XSS
     */
    function escapeHtml(text) {
        if (text == null) return '';
        const div = document.createElement('div');
        div.textContent = String(text);
        return div.innerHTML;
    }

    // Public API
    return {
        init: init,
        showLoading: showLoading,
        showError: showError,
        showEmpty: showEmpty,
        render: render
    };
})();

// Export for global use
window.AlertsTable = AlertsTable;