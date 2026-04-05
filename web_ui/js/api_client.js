/**
 * API Client - 封装所有 API 调用和 WebSocket 连接管理
 */

const ApiClient = (function() {
    'use strict';

    // 默认配置
    const DEFAULT_API_BASE = 'http://localhost:8000';
    const DEFAULT_WS_BASE = 'ws://localhost:8000';

    let apiBase = DEFAULT_API_BASE;
    let wsBase = DEFAULT_WS_BASE;
    let wsConnection = null;
    let reconnectAttempts = 0;
    let maxReconnectAttempts = 5;
    let reconnectDelay = 3000;
    let messageHandlers = [];
    let connectionHandlers = [];

    /**
     * 配置 API 基础地址
     */
    function configure(options) {
        if (options.apiBase) apiBase = options.apiBase;
        if (options.wsBase) wsBase = options.wsBase;
        if (options.maxReconnectAttempts) maxReconnectAttempts = options.maxReconnectAttempts;
        if (options.reconnectDelay) reconnectDelay = options.reconnectDelay;
    }

    /**
     * 通用请求封装
     */
    async function request(endpoint, options = {}) {
        const url = `${apiBase}${endpoint}`;
        const defaultOptions = {
            headers: {
                'Content-Type': 'application/json',
            },
        };
        const config = { ...defaultOptions, ...options };

        try {
            const response = await fetch(url, config);
            if (!response.ok) {
                throw new Error(`HTTP ${response.status}: ${response.statusText}`);
            }
            const contentType = response.headers.get('content-type');
            if (contentType && contentType.includes('application/json')) {
                return await response.json();
            }
            return await response.text();
        } catch (error) {
            console.error(`API 请求失败 [${endpoint}]:`, error);
            throw error;
        }
    }

    /**
     * GET 请求
     */
    async function get(endpoint, params = {}) {
        const queryString = new URLSearchParams(params).toString();
        const url = queryString ? `${endpoint}?${queryString}` : endpoint;
        return request(url, { method: 'GET' });
    }

    /**
     * POST 请求
     */
    async function post(endpoint, data = {}) {
        return request(endpoint, {
            method: 'POST',
            body: JSON.stringify(data),
        });
    }

    /**
     * 获取预警列表
     */
    async function fetchAlerts(filters = {}) {
        const params = {};
        if (filters.level) params.level = filters.level;
        if (filters.dept_code) params.dept_code = filters.dept_code;
        if (filters.pathway_id) params.pathway_id = filters.pathway_id;
        if (filters.from_date) params.from_date = filters.from_date;
        if (filters.to_date) params.to_date = filters.to_date;
        if (filters.page) params.page = filters.page;
        if (filters.page_size) params.page_size = filters.page_size;

        const result = await get('/api/alerts', params);
        return result;
    }

    /**
     * 获取科室统计
     */
    async function fetchDeptStats() {
        return get('/api/stats/department');
    }

    /**
     * 获取全局概览
     */
    async function fetchOverview() {
        return get('/api/stats/overview');
    }

    /**
     * 获取病人路径详情
     */
    async function fetchPatientPathway(patientId) {
        return get(`/api/patients/${patientId}/pathway`);
    }

    /**
     * 获取健康状态
     */
    async function fetchHealth() {
        try {
            return await get('/api/health');
        } catch (e) {
            return { status: 'error', message: e.message };
        }
    }

    // ==================== WebSocket 管理 ====================

    /**
     * 连接到 WebSocket
     */
    function connectWS() {
        return new Promise((resolve, reject) => {
            const wsUrl = `${wsBase}/api/ws/alerts`;
            console.log('正在连接 WebSocket:', wsUrl);

            try {
                wsConnection = new WebSocket(wsUrl);
            } catch (error) {
                console.error('WebSocket 创建失败:', error);
                reject(error);
                return;
            }

            wsConnection.onopen = function(event) {
                console.log('WebSocket 已连接');
                reconnectAttempts = 0;
                notifyConnectionHandlers({ type: 'connected' });
                resolve(event);
            };

            wsConnection.onmessage = function(event) {
                try {
                    const data = JSON.parse(event.data);
                    notifyMessageHandlers(data);
                } catch (error) {
                    console.error('WebSocket 消息解析失败:', error);
                }
            };

            wsConnection.onerror = function(error) {
                console.error('WebSocket 错误:', error);
                notifyConnectionHandlers({ type: 'error', error });
            };

            wsConnection.onclose = function(event) {
                console.log('WebSocket 已关闭, code:', event.code, 'reason:', event.reason);
                notifyConnectionHandlers({ type: 'disconnected' });
                attemptReconnect();
            };
        });
    }

    /**
     * 尝试重连
     */
    function attemptReconnect() {
        if (reconnectAttempts >= maxReconnectAttempts) {
            console.log('已达到最大重连次数，不再重连');
            return;
        }

        reconnectAttempts++;
        console.log(`${reconnectDelay / 1000}秒后尝试第 ${reconnectAttempts} 次重连...`);

        setTimeout(() => {
            connectWS().catch(() => {
                // connectWS 内部会处理重连
            });
        }, reconnectDelay);
    }

    /**
     * 断开 WebSocket
     */
    function disconnectWS() {
        if (wsConnection) {
            maxReconnectAttempts = 0; // 防止自动重连
            wsConnection.close();
            wsConnection = null;
        }
    }

    /**
     * 发送消息（如果连接可用）
     */
    function sendWS(data) {
        if (wsConnection && wsConnection.readyState === WebSocket.OPEN) {
            wsConnection.send(JSON.stringify(data));
        }
    }

    /**
     * 获取连接状态
     */
    function getWSState() {
        if (!wsConnection) return 'CLOSED';
        switch (wsConnection.readyState) {
            case WebSocket.CONNECTING: return 'CONNECTING';
            case WebSocket.OPEN: return 'OPEN';
            case WebSocket.CLOSING: return 'CLOSING';
            case WebSocket.CLOSED: return 'CLOSED';
            default: return 'UNKNOWN';
        }
    }

    /**
     * 注册消息处理器
     */
    function onMessage(handler) {
        if (typeof handler === 'function') {
            messageHandlers.push(handler);
        }
    }

    /**
     * 移除消息处理器
     */
    function offMessage(handler) {
        messageHandlers = messageHandlers.filter(h => h !== handler);
    }

    /**
     * 注册连接状态处理器
     */
    function onConnection(handler) {
        if (typeof handler === 'function') {
            connectionHandlers.push(handler);
        }
    }

    /**
     * 移除连接状态处理器
     */
    function offConnection(handler) {
        connectionHandlers = connectionHandlers.filter(h => h !== handler);
    }

    /**
     * 通知所有消息处理器
     */
    function notifyMessageHandlers(data) {
        messageHandlers.forEach(handler => {
            try {
                handler(data);
            } catch (error) {
                console.error('消息处理器执行错误:', error);
            }
        });
    }

    /**
     * 通知所有连接状态处理器
     */
    function notifyConnectionHandlers(data) {
        connectionHandlers.forEach(handler => {
            try {
                handler(data);
            } catch (error) {
                console.error('连接状态处理器执行错误:', error);
            }
        });
    }

    // 导出公共接口
    return {
        configure,
        // REST API
        get,
        post,
        fetchAlerts,
        fetchDeptStats,
        fetchOverview,
        fetchPatientPathway,
        fetchHealth,
        // WebSocket
        connectWS,
        disconnectWS,
        sendWS,
        getWSState,
        onMessage,
        offMessage,
        onConnection,
        offConnection,
    };
})();

// 导出为全局变量
window.ApiClient = ApiClient;
