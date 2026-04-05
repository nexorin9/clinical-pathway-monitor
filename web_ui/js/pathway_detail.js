/**
 * 病人路径详情查询与展示
 * 调用 /api/patients/{id}/pathway 获取数据并渲染
 */

const PathwayDetail = (function() {
    'use strict';

    let currentPatient = null;
    let ganttChart = null;
    let deviationModal = null;

    /**
     * 初始化路径详情模块
     * @param {Object} options - 配置选项
     */
    function init(options = {}) {
        // 初始化甘特图
        ganttChart = options.ganttChart || GanttChart;

        // 绑定病人选择器
        bindPatientSelector();

        // 如果有初始病人ID，加载数据
        if (options.patientId) {
            loadPatientPathway(options.patientId);
        }
    }

    /**
     * 绑定病人选择器
     */
    function bindPatientSelector() {
        const selector = document.getElementById('patientSelector');
        if (selector) {
            selector.addEventListener('change', (e) => {
                const patientId = e.target.value;
                if (patientId) {
                    loadPatientPathway(patientId);
                } else {
                    clearDisplay();
                }
            });
        }
    }

    /**
     * 加载病人路径数据
     * @param {string} patientId - 病人ID
     */
    async function loadPatientPathway(patientId) {
        const container = document.getElementById('pathwayContent');
        if (!container) {
            console.error('路径内容容器未找到');
            return;
        }

        // 显示加载状态
        showLoading(container);

        try {
            const data = await ApiClient.fetchPatientPathway(patientId);
            currentPatient = data;
            renderPathwayDetail(container, data);
        } catch (error) {
            console.error('加载病人路径详情失败:', error);
            showError(container, error.message);
        }
    }

    /**
     * 显示加载状态
     */
    function showLoading(container) {
        container.innerHTML = `
            <div class="gantt-loading">
                <div class="gantt-spinner"></div>
                <div>正在加载路径数据...</div>
            </div>
        `;
    }

    /**
     * 显示错误状态
     */
    function showError(container, message) {
        container.innerHTML = `
            <div class="gantt-empty">
                <div class="gantt-empty-icon">❌</div>
                <div class="gantt-empty-text">加载失败: ${escapeHtml(message)}</div>
            </div>
        `;
    }

    /**
     * 清空显示
     */
    function clearDisplay() {
        currentPatient = null;
        const container = document.getElementById('pathwayContent');
        if (container) {
            container.innerHTML = `
                <div class="gantt-empty">
                    <div class="gantt-empty-icon">👈</div>
                    <div class="gantt-empty-text">请从上方选择一位病人查看路径详情</div>
                </div>
            `;
        }
    }

    /**
     * 渲染路径详情
     */
    function renderPathwayDetail(container, data) {
        if (!data || !data.pathway) {
            container.innerHTML = `
                <div class="gantt-empty">
                    <div class="gantt-empty-icon">📋</div>
                    <div class="gantt-empty-text">该病人暂无路径信息</div>
                </div>
            `;
            return;
        }

        // 渲染病人信息和甘特图
        container.innerHTML = `
            <div class="pathway-detail">
                <div class="pathway-info">
                    ${renderPatientInfo(data)}
                </div>
                <div class="pathway-gantt" id="ganttContainer">
                    <!-- 甘特图将在此渲染 -->
                </div>
            </div>
        `;

        // 渲染甘特图
        const ganttContainer = document.getElementById('ganttContainer');
        if (ganttContainer && ganttChart) {
            ganttChart.render(ganttContainer, data);
        }

        // 绑定偏离点击事件
        if (ganttChart) {
            ganttChart.init(ganttContainer, {
                data: data,
                onDeviationClick: showDeviationModal
            });
        }
    }

    /**
     * 渲染病人基本信息
     */
    function renderPatientInfo(data) {
        const patient = data.patient || {};
        const pathway = data.pathway || {};
        const currentStep = data.current_step || {};
        const deviations = data.deviations || [];

        const statusMap = {
            'ENROLLED': '已入组',
            'IN_PROGRESS': '进行中',
            'COMPLETED': '已完成',
            'SUSPENDED': '已暂停',
            'DISCHARGED': '已出院'
        };

        const alertLevelCount = {
            URGENT: 0,
            CRITICAL: 0,
            WARNING: 0,
            INFO: 0
        };

        deviations.forEach(dev => {
            if (dev.alert_level && alertLevelCount.hasOwnProperty(dev.alert_level)) {
                alertLevelCount[dev.alert_level]++;
            }
        });

        return `
            <div class="patient-info-card">
                <div class="info-header">
                    <h3 class="info-title">病人信息</h3>
                    <span class="patient-status status-${patient.status || 'unknown'}">
                        ${statusMap[patient.status] || patient.status || '未知'}
                    </span>
                </div>
                <div class="info-grid">
                    <div class="info-item">
                        <span class="info-label">姓名</span>
                        <span class="info-value">${escapeHtml(patient.patient_name || 'N/A')}</span>
                    </div>
                    <div class="info-item">
                        <span class="info-label">科室</span>
                        <span class="info-value">${escapeHtml(patient.dept_name || patient.dept_code || 'N/A')}</span>
                    </div>
                    <div class="info-item">
                        <span class="info-label">诊断</span>
                        <span class="info-value">${escapeHtml(patient.diagnosis || 'N/A')}</span>
                    </div>
                    <div class="info-item">
                        <span class="info-label">路径</span>
                        <span class="info-value">${escapeHtml(pathway.name || 'N/A')}</span>
                    </div>
                    <div class="info-item">
                        <span class="info-label">入组时间</span>
                        <span class="info-value">${formatDateTime(patient.enrolled_at)}</span>
                    </div>
                    <div class="info-item">
                        <span class="info-label">当前步骤</span>
                        <span class="info-value">${escapeHtml(currentStep.name || 'N/A')}</span>
                    </div>
                </div>
                ${deviations.length > 0 ? `
                <div class="deviation-summary">
                    <span class="summary-label">预警统计:</span>
                    ${alertLevelCount.URGENT > 0 ? `<span class="alert-badge urgent">紧急 ${alertLevelCount.URGENT}</span>` : ''}
                    ${alertLevelCount.CRITICAL > 0 ? `<span class="alert-badge critical">危急 ${alertLevelCount.CRITICAL}</span>` : ''}
                    ${alertLevelCount.WARNING > 0 ? `<span class="alert-badge warning">警告 ${alertLevelCount.WARNING}</span>` : ''}
                    ${alertLevelCount.INFO > 0 ? `<span class="alert-badge info">提示 ${alertLevelCount.INFO}</span>` : ''}
                </div>
                ` : ''}
            </div>
        `;
    }

    /**
     * 显示偏离详情弹窗
     */
    function showDeviationModal(deviation, step) {
        if (!deviationModal) {
            deviationModal = createDeviationModal();
            document.body.appendChild(deviationModal);
        }

        const deviationTypeMap = {
            'DELAYED': '延迟',
            'SKIP_STEP': '跳步骤',
            'MISSING_ACTION': '漏做',
            'EXTRA_ACTION': '多做',
            'WRONG_SEQUENCE': '顺序错误'
        };

        const content = deviationModal.querySelector('.modal-content');
        content.innerHTML = `
            <div class="modal-header">
                <h3>偏离详情</h3>
                <button class="modal-close" onclick="PathwayDetail.closeModal()">&times;</button>
            </div>
            <div class="modal-body">
                <div class="detail-section">
                    <h4>基本信息</h4>
                    <div class="detail-row">
                        <span class="detail-label">步骤</span>
                        <span class="detail-value">${escapeHtml(step.name)}</span>
                    </div>
                    <div class="detail-row">
                        <span class="detail-label">偏离类型</span>
                        <span class="detail-value">${deviationTypeMap[deviation.deviation_type] || deviation.deviation_type}</span>
                    </div>
                    <div class="detail-row">
                        <span class="detail-label">预警级别</span>
                        <span class="detail-value alert-level-${(deviation.alert_level || 'INFO').toLowerCase()}">${deviation.alert_level}</span>
                    </div>
                    <div class="detail-row">
                        <span class="detail-label">偏离程度</span>
                        <span class="detail-value">${deviation.deviation_degree || 'N/A'}</span>
                    </div>
                    <div class="detail-row">
                        <span class="detail-label">SPC评分</span>
                        <span class="detail-value">${deviation.spc_score || 'N/A'}</span>
                    </div>
                    <div class="detail-row">
                        <span class="detail-label">发生时间</span>
                        <span class="detail-value">${formatDateTime(deviation.detected_at)}</span>
                    </div>
                </div>
                ${deviation.description ? `
                <div class="detail-section">
                    <h4>偏离描述</h4>
                    <p class="deviation-desc">${escapeHtml(deviation.description)}</p>
                </div>
                ` : ''}
                ${deviation.suggested_action ? `
                <div class="detail-section">
                    <h4>建议处理</h4>
                    <p class="suggested-action">${escapeHtml(deviation.suggested_action)}</p>
                </div>
                ` : ''}
            </div>
        `;

        deviationModal.classList.add('visible');
    }

    /**
     * 关闭偏离详情弹窗
     */
    function closeModal() {
        if (deviationModal) {
            deviationModal.classList.remove('visible');
        }
    }

    /**
     * 创建偏离详情弹窗
     */
    function createDeviationModal() {
        const modal = document.createElement('div');
        modal.className = 'deviation-modal';
        modal.innerHTML = `
            <style>
                .deviation-modal {
                    display: none;
                    position: fixed;
                    top: 0;
                    left: 0;
                    right: 0;
                    bottom: 0;
                    background: rgba(0, 0, 0, 0.5);
                    z-index: 1000;
                    align-items: center;
                    justify-content: center;
                }
                .deviation-modal.visible {
                    display: flex;
                }
                .modal-content {
                    background: #fff;
                    border-radius: 12px;
                    width: 90%;
                    max-width: 500px;
                    max-height: 80vh;
                    overflow-y: auto;
                    box-shadow: 0 10px 40px rgba(0, 0, 0, 0.2);
                }
                .modal-header {
                    display: flex;
                    justify-content: space-between;
                    align-items: center;
                    padding: 16px 20px;
                    border-bottom: 1px solid #e8ecf0;
                }
                .modal-header h3 {
                    margin: 0;
                    font-size: 16px;
                    color: #1a2633;
                }
                .modal-close {
                    background: none;
                    border: none;
                    font-size: 24px;
                    color: #718096;
                    cursor: pointer;
                    padding: 0;
                    line-height: 1;
                }
                .modal-close:hover {
                    color: #1a2633;
                }
                .modal-body {
                    padding: 20px;
                }
                .detail-section {
                    margin-bottom: 16px;
                }
                .detail-section:last-child {
                    margin-bottom: 0;
                }
                .detail-section h4 {
                    font-size: 13px;
                    color: #718096;
                    margin: 0 0 8px 0;
                    text-transform: uppercase;
                    letter-spacing: 0.5px;
                }
                .detail-row {
                    display: flex;
                    justify-content: space-between;
                    padding: 6px 0;
                    border-bottom: 1px solid #f0f2f4;
                }
                .detail-row:last-child {
                    border-bottom: none;
                }
                .detail-label {
                    color: #718096;
                    font-size: 13px;
                }
                .detail-value {
                    color: #2d3748;
                    font-size: 13px;
                    font-weight: 500;
                }
                .alert-level-urgent { color: #dc2626; }
                .alert-level-critical { color: #b91c1c; }
                .alert-level-warning { color: #92400e; }
                .alert-level-info { color: #0369a1; }
                .deviation-desc {
                    background: #fef2f2;
                    padding: 10px;
                    border-radius: 6px;
                    border-left: 3px solid #ef4444;
                    font-size: 13px;
                    color: #b91c1c;
                    margin: 0;
                }
                .suggested-action {
                    background: #f0fdf4;
                    padding: 10px;
                    border-radius: 6px;
                    border-left: 3px solid #10b981;
                    font-size: 13px;
                    color: #166534;
                    margin: 0;
                }
            </style>
            <div class="modal-content"></div>
        `;
        return modal;
    }

    /**
     * 获取当前病人数据
     */
    function getCurrentPatient() {
        return currentPatient;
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
     * HTML转义
     */
    function escapeHtml(text) {
        if (!text) return '';
        const div = document.createElement('div');
        div.textContent = text;
        return div.innerHTML;
    }

    // 导出公共接口
    return {
        init,
        loadPatientPathway,
        getCurrentPatient,
        closeModal
    };
})();

// 导出为全局变量
window.PathwayDetail = PathwayDetail;
