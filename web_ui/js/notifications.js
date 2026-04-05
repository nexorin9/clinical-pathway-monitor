/**
 * Notifications - 浏览器桌面通知
 */

const Notifications = (function() {
    'use strict';

    let permission = 'default';
    const CRITICAL_LEVELS = ['URGENT', 'CRITICAL'];

    /**
     * 初始化通知权限
     */
    async function init() {
        if (!('Notification' in window)) {
            console.warn('当前浏览器不支持桌面通知');
            return false;
        }

        if (Notification.permission === 'granted') {
            permission = 'granted';
            return true;
        }

        if (Notification.permission !== 'denied') {
            const result = await Notification.requestPermission();
            permission = result;
            return result === 'granted';
        }

        permission = 'denied';
        return false;
    }

    /**
     * 请求通知权限（可由用户主动触发）
     */
    async function requestPermission() {
        if (!('Notification' in window)) {
            return false;
        }
        const result = await Notification.requestPermission();
        permission = result;
        return result === 'granted';
    }

    /**
     * 检查是否已授权
     */
    function isGranted() {
        return permission === 'granted';
    }

    /**
     * 发送桌面通知
     * @param {Object} alert - 预警对象
     * @param {string} alert.level - 预警级别
     * @param {string} alert.message - 预警消息
     * @param {string} alert.patient_name - 病人姓名
     * @param {string} alert.dept_name - 科室名称
     */
    function notify(alert) {
        // 只有 CRITICAL 及以上级别才发送桌面通知
        if (!CRITICAL_LEVELS.includes(alert.level)) {
            return;
        }

        if (permission !== 'granted') {
            console.log('通知未授权:', alert);
            return;
        }

        const levelText = {
            'URGENT': '紧急',
            'CRITICAL': '危急',
        };

        const title = `🚨 ${levelText[alert.level] || alert.level}预警`;
        const options = {
            body: `${alert.patient_name || '未知病人'}: ${alert.message || '发生偏离'}`,
            icon: alert.level === 'URGENT' ? '🚨' : '⚠️',
            badge: '🚨',
            tag: `alert-${alert.event_id || Date.now()}`,
            requireInteraction: alert.level === 'URGENT',
            silent: false,
            data: alert,
        };

        try {
            const notification = new Notification(title, options);

            notification.onclick = function() {
                // 点击通知时聚焦到页面
                window.focus();
                notification.close();
            };

            notification.onclose = function() {
                // 通知自动关闭后的处理
            };

            // 5秒后自动关闭
            setTimeout(() => {
                notification.close();
            }, 5000);

        } catch (error) {
            console.error('创建通知失败:', error);
        }
    }

    /**
     * 发送测试通知
     */
    function testNotify() {
        notify({
            level: 'CRITICAL',
            event_id: 'test-001',
            patient_name: '测试病人',
            message: '这是一条测试预警通知',
            dept_name: '测试科室',
        });
    }

    /**
     * 获取当前权限状态
     */
    function getPermissionStatus() {
        if (!('Notification' in window)) {
            return 'unsupported';
        }
        return Notification.permission;
    }

    return {
        init,
        requestPermission,
        isGranted,
        notify,
        testNotify,
        getPermissionStatus,
    };
})();

// 导出为全局变量
window.Notifications = Notifications;
