/**
 * Alerts Filter - 预警历史筛选表单
 */

const AlertsFilter = (function() {
    'use strict';

    // Filter state
    let currentFilters = {
        page: 1,
        page_size: 20
    };

    // DOM elements cache
    let elements = {};

    /**
     * Initialize filter form
     */
    function init() {
        cacheElements();
        bindEvents();
        loadDefaultDates();
    }

    /**
     * Cache DOM elements
     */
    function cacheElements() {
        elements = {
            fromDate: document.getElementById('fromDate'),
            toDate: document.getElementById('toDate'),
            alertLevel: document.getElementById('alertLevel'),
            deviationType: document.getElementById('deviationType'),
            deptCode: document.getElementById('deptCode'),
            pathwayId: document.getElementById('pathwayId'),
            filterForm: document.getElementById('filterForm')
        };
    }

    /**
     * Bind event listeners
     */
    function bindEvents() {
        // Date inputs - no special binding needed
    }

    /**
     * Load default dates (today - 30 days to today)
     */
    function loadDefaultDates() {
        const today = new Date();
        const thirtyDaysAgo = new Date();
        thirtyDaysAgo.setDate(today.getDate() - 30);

        const formatDate = function(date) {
            return date.toISOString().split('T')[0];
        };

        if (elements.fromDate) {
            elements.fromDate.value = formatDate(thirtyDaysAgo);
        }
        if (elements.toDate) {
            elements.toDate.value = formatDate(today);
        }
    }

    /**
     * Load filter options (departments, pathways) from API
     */
    async function loadFilterOptions() {
        try {
            // Load department stats to populate dept dropdown
            const stats = await ApiClient.fetchDeptStats();
            populateDeptSelect(stats.departments || []);

            // Load pathway stats to populate pathway dropdown
            const overview = await ApiClient.fetchOverview();
            populatePathwaySelect(overview.by_pathway || []);
        } catch (error) {
            console.error('加载筛选选项失败:', error);
        }
    }

    /**
     * Populate department select
     */
    function populateDeptSelect(departments) {
        if (!elements.deptCode) return;

        // Keep first option (all)
        const currentValue = elements.deptCode.value;
        elements.deptCode.innerHTML = '<option value="">全科室</option>';

        departments.forEach(function(dept) {
            const option = document.createElement('option');
            option.value = dept.dept_code;
            option.textContent = `${dept.dept_name} (${dept.count})`;
            elements.deptCode.appendChild(option);
        });

        if (currentValue) {
            elements.deptCode.value = currentValue;
        }
    }

    /**
     * Populate pathway select
     */
    function populatePathwaySelect(pathways) {
        if (!elements.pathwayId) return;

        const currentValue = elements.pathwayId.value;
        elements.pathwayId.innerHTML = '<option value="">全路径</option>';

        pathways.forEach(function(pathway) {
            const option = document.createElement('option');
            option.value = pathway.pathway_id;
            option.textContent = `${pathway.pathway_name} (${pathway.count})`;
            elements.pathwayId.appendChild(option);
        });

        if (currentValue) {
            elements.pathwayId.value = currentValue;
        }
    }

    /**
     * Get current filters from form
     */
    function getFilters() {
        const filters = {
            page: currentFilters.page || 1,
            page_size: currentFilters.page_size || 20
        };

        // Get values from form
        const fromDate = elements.fromDate ? elements.fromDate.value : '';
        const toDate = elements.toDate ? elements.toDate.value : '';
        const level = elements.alertLevel ? elements.alertLevel.value : '';
        const deviationType = elements.deviationType ? elements.deviationType.value : '';
        const deptCode = elements.deptCode ? elements.deptCode.value : '';
        const pathwayId = elements.pathwayId ? elements.pathwayId.value : '';

        // Only add non-empty filters
        if (fromDate) filters.from_date = fromDate;
        if (toDate) filters.to_date = toDate;
        if (level) filters.level = level;
        if (deviationType) filters.deviation_type = deviationType;
        if (deptCode) filters.dept_code = deptCode;
        if (pathwayId) filters.pathway_id = pathwayId;

        return filters;
    }

    /**
     * Set page number
     */
    function setPage(page) {
        currentFilters.page = page;
    }

    /**
     * Get current page
     */
    function getPage() {
        return currentFilters.page || 1;
    }

    /**
     * Reset filters to default
     */
    function reset() {
        currentFilters = {
            page: 1,
            page_size: 20
        };
        loadDefaultDates();
    }

    // Public API
    return {
        init: init,
        loadFilterOptions: loadFilterOptions,
        getFilters: getFilters,
        setPage: setPage,
        getPage: getPage,
        reset: reset
    };
})();

// Export for global use
window.AlertsFilter = AlertsFilter;