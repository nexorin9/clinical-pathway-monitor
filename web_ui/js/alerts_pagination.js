/**
 * Alerts Pagination - 分页组件
 */

const Pagination = (function() {
    'use strict';

    // Configuration
    let config = {
        container: null,
        infoEl: null,
        controlsEl: null,
        onPageChange: null
    };

    // Current state
    let state = {
        currentPage: 1,
        totalPages: 1,
        total: 0
    };

    // Max visible page buttons
    const MAX_VISIBLE_PAGES = 5;

    /**
     * Initialize pagination
     */
    function init(options) {
        config = {
            ...config,
            ...options
        };
    }

    /**
     * Render pagination controls
     */
    function render(options) {
        state = {
            currentPage: options.currentPage || 1,
            totalPages: options.totalPages || 1,
            total: options.total || 0
        };

        // Show/hide container
        if (config.container) {
            config.container.style.display = state.totalPages > 1 ? 'flex' : 'none';
        }

        // Update info text
        updateInfo();

        // Update page buttons
        updateControls();
    }

    /**
     * Update pagination info text
     */
    function updateInfo() {
        if (!config.infoEl) return;

        const start = (state.currentPage - 1) * 20 + 1;
        const end = Math.min(state.currentPage * 20, state.total);

        if (state.total === 0) {
            config.infoEl.textContent = '无数据';
        } else {
            config.infoEl.textContent = `第 ${state.currentPage} 页，共 ${state.totalPages} 页（${state.total} 条记录）`;
        }
    }

    /**
     * Update page button controls
     */
    function updateControls() {
        if (!config.controlsEl) return;

        const pages = generatePageNumbers();

        let html = '';

        // Previous button
        html += buildButton('上一页', state.currentPage > 1 ? state.currentPage - 1 : null, state.currentPage === 1);

        // Page numbers
        pages.forEach(function(page) {
            if (page === '...') {
                html += '<span class="pagination-ellipsis">...</span>';
            } else {
                html += buildButton(page, page, false, page === state.currentPage);
            }
        });

        // Next button
        html += buildButton('下一页', state.currentPage < state.totalPages ? state.currentPage + 1 : null, state.currentPage === state.totalPages);

        config.controlsEl.innerHTML = html;

        // Bind click events
        bindButtonClicks();
    }

    /**
     * Generate page number array with ellipsis
     */
    function generatePageNumbers() {
        const pages = [];
        const total = state.totalPages;
        const current = state.currentPage;
        const max = MAX_VISIBLE_PAGES;

        if (total <= max) {
            // Show all pages
            for (let i = 1; i <= total; i++) {
                pages.push(i);
            }
        } else {
            // Always show first page
            pages.push(1);

            // Calculate range around current page
            let start = Math.max(2, current - 1);
            let end = Math.min(total - 1, current + 1);

            // Adjust if at the beginning
            if (current <= 2) {
                end = Math.min(max - 1, total - 1);
            }

            // Adjust if at the end
            if (current >= total - 1) {
                start = Math.max(total - max + 2, 2);
            }

            // Add ellipsis after first page if needed
            if (start > 2) {
                pages.push('...');
            }

            // Add middle pages
            for (let i = start; i <= end; i++) {
                pages.push(i);
            }

            // Add ellipsis before last page if needed
            if (end < total - 1) {
                pages.push('...');
            }

            // Always show last page
            pages.push(total);
        }

        return pages;
    }

    /**
     * Build page button HTML
     */
    function buildButton(label, pageNum, disabled, active) {
        const classes = ['pagination-btn'];
        if (active) classes.push('active');
        if (disabled) classes.push('disabled');

        return `
            <button class="${classes.join(' ')}"
                    data-page="${pageNum}"
                    ${disabled || active ? 'disabled' : ''}>
                ${label}
            </button>
        `;
    }

    /**
     * Bind click events to page buttons
     */
    function bindButtonClicks() {
        if (!config.controlsEl) return;

        const buttons = config.controlsEl.querySelectorAll('.pagination-btn[data-page]');
        buttons.forEach(function(btn) {
            btn.addEventListener('click', function() {
                const page = parseInt(btn.dataset.page, 10);
                if (!isNaN(page) && page !== state.currentPage && config.onPageChange) {
                    config.onPageChange(page);
                }
            });
        });
    }

    /**
     * Go to specific page
     */
    function goToPage(page) {
        if (page < 1 || page > state.totalPages) return;
        if (config.onPageChange) {
            config.onPageChange(page);
        }
    }

    /**
     * Go to next page
     */
    function nextPage() {
        goToPage(state.currentPage + 1);
    }

    /**
     * Go to previous page
     */
    function prevPage() {
        goToPage(state.currentPage - 1);
    }

    // Public API
    return {
        init: init,
        render: render,
        goToPage: goToPage,
        nextPage: nextPage,
        prevPage: prevPage
    };
})();

// Export for global use
window.Pagination = Pagination;