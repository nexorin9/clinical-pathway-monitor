/**
 * Alerts Export - CSV 导出功能
 */

const AlertsExport = (function() {
    'use strict';

    // Configuration
    let config = {
        exportBtn: null,
        getFilters: null
    };

    // Export state
    let isExporting = false;

    /**
     * Initialize export functionality
     */
    function init(options) {
        config = {
            ...config,
            ...options
        };

        if (config.exportBtn) {
            config.exportBtn.addEventListener('click', handleExport);
            config.exportBtn.disabled = false;
        }
    }

    /**
     * Handle export button click
     */
    async function handleExport() {
        if (isExporting) return;

        try {
            isExporting = true;
            updateButtonState(true);

            // Get current filters
            const filters = config.getFilters ? config.getFilters() : {};

            // Set page_size to max to get all data (up to 10000)
            filters.page_size = 10000;
            filters.page = 1;

            // Fetch all alerts
            const result = await ApiClient.fetchAlerts(filters);
            const alerts = result.alerts || [];

            if (alerts.length === 0) {
                alert('没有可导出的数据');
                return;
            }

            // Generate CSV
            const csv = generateCSV(alerts);

            // Download CSV file
            downloadCSV(csv, generateFilename());

        } catch (error) {
            console.error('导出失败:', error);
            alert('导出失败: ' + error.message);
        } finally {
            isExporting = false;
            updateButtonState(false);
        }
    }

    /**
     * Generate CSV content from alerts
     */
    function generateCSV(alerts) {
        // Define CSV headers
        const headers = [
            '发生时间',
            '预警级别',
            '偏离类型',
            '病人姓名',
            '科室',
            '临床路径',
            '步骤ID',
            '偏离分数',
            '偏离程度',
            '预警描述',
            '建议操作'
        ];

        // Build rows
        const rows = alerts.map(function(alert) {
            return [
                formatDateTime(alert.detected_at),
                alert.alert_level_cn || alert.alert_level || '',
                alert.deviation_type_cn || alert.deviation_type || '',
                alert.patient_name || alert.patient_id || '',
                alert.dept_name || alert.dept_code || '',
                alert.pathway_name || alert.pathway_id || '',
                alert.step_id || '',
                alert.spc_score || 0,
                alert.deviation_degree || 0,
                escapeCSV(alert.description || ''),
                escapeCSV(alert.suggested_action || '')
            ];
        });

        // Combine headers and rows
        const csvContent = [
            headers.join(','),
            ...rows.map(function(row) {
                return row.map(function(cell) {
                    return typeof cell === 'string' ? escapeCSV(cell) : cell;
                }).join(',');
            })
        ].join('\n');

        return csvContent;
    }

    /**
     * Escape text for CSV (handle commas, quotes, newlines)
     */
    function escapeCSV(text) {
        if (text == null) return '';
        const str = String(text);
        // If contains comma, quote, or newline, wrap in quotes and escape internal quotes
        if (str.includes(',') || str.includes('"') || str.includes('\n')) {
            return '"' + str.replace(/"/g, '""') + '"';
        }
        return str;
    }

    /**
     * Generate CSV filename with current date
     */
    function generateFilename() {
        const now = new Date();
        const dateStr = now.toISOString().split('T')[0];
        const timeStr = now.toTimeString().split(' ')[0].replace(/:/g, '-');
        return `预警历史_${dateStr}_${timeStr}.csv`;
    }

    /**
     * Download CSV file
     */
    function downloadCSV(csvContent, filename) {
        // Create Blob with UTF-8 BOM for Excel compatibility
        const BOM = '\uFEFF';
        const blob = new Blob([BOM + csvContent], { type: 'text/csv;charset=utf-8;' });

        // Create download link
        const link = document.createElement('a');
        const url = URL.createObjectURL(blob);

        link.setAttribute('href', url);
        link.setAttribute('download', filename);
        link.style.visibility = 'hidden';

        document.body.appendChild(link);
        link.click();
        document.body.removeChild(link);

        // Clean up
        URL.revokeObjectURL(url);
    }

    /**
     * Format datetime for CSV
     */
    function formatDateTime(dateStr) {
        if (!dateStr) return '';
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
     * Update button state
     */
    function updateButtonState(exporting) {
        if (!config.exportBtn) return;

        config.exportBtn.disabled = exporting;

        if (exporting) {
            config.exportBtn.innerHTML = '<span>⏳</span> 导出中...';
        } else {
            config.exportBtn.innerHTML = '<span>📥</span> 导出 CSV';
        }
    }

    // Public API
    return {
        init: init
    };
})();

// Export for global use
window.AlertsExport = AlertsExport;