/**
 * AgriTech Disease Monitoring Dashboard
 * Frontend Controller - Real-time updates, polling, animations & charts
 */

// ─── Configuration & State ──────────────────────────────────────────────────
const CONFIG = {
    POLL_INTERVAL: 3000,          // 3 seconds live poll
    CHART_UPDATE_INTERVAL: 10000, // 10 seconds
    NOTIFICATION_DURATION: 4000
};

const state = {
    isPolling: true,
    hourlyChart: null,
    diseaseChart: null
};

// ─── DOM Elements ───────────────────────────────────────────────────────────
const elements = {
    totalScans: document.getElementById('totalScans'),
    highAlerts: document.getElementById('highAlerts'),
    mediumAlerts: document.getElementById('mediumAlerts'),
    activeNodes: document.getElementById('activeNodes'),
    highAlertBadge: document.getElementById('highAlertBadge'),
    latestAlertBanner: document.getElementById('latestAlertBanner'),
    alertTitle: document.getElementById('alertTitle'),
    alertDescription: document.getElementById('alertDescription'),
    alertConfidence: document.getElementById('alertConfidence'),
    alertTime: document.getElementById('alertTime'),
    logsTableBody: document.getElementById('logsTableBody'),
    eventFeed: document.getElementById('eventFeed'),
    lastSync: document.getElementById('lastSync'),
    toastContainer: document.getElementById('toastContainer'),
    refreshBtn: document.getElementById('refreshBtn'),
    testDataBtn: document.getElementById('testDataBtn'),
    sidebar: document.getElementById('sidebar'),
    sidebarToggle: document.getElementById('sidebarToggle'),
    sidebarClose: document.getElementById('sidebarClose'),
    sidebarOverlay: document.getElementById('sidebarOverlay'),
    filterCrop: document.getElementById('filterCrop'),
    filterAlert: document.getElementById('filterAlert'),
    logCountBadge: document.getElementById('logCountBadge')
};

// ─── Utility Functions ──────────────────────────────────────────────────────

function formatTime(timestamp) {
    if (!timestamp) return '--';
    const date = new Date(timestamp);
    return date.toLocaleTimeString('en-US', {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: true
    });
}

function formatDateTime(timestamp) {
    if (!timestamp) return '--';
    const date = new Date(timestamp);
    return date.toLocaleString('en-US', {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
        hour12: true
    });
}

function timeAgo(timestamp) {
    if (!timestamp) return '--';
    const now = new Date();
    const then = new Date(timestamp);
    const diffMs = now - then;
    const diffMins = Math.floor(diffMs / 60000);
    
    if (diffMins < 1) return 'Just now';
    if (diffMins === 1) return '1 min ago';
    if (diffMins < 60) return `${diffMins} mins ago`;
    const diffHours = Math.floor(diffMins / 60);
    if (diffHours === 1) return '1 hour ago';
    if (diffHours < 24) return `${diffHours} hours ago`;
    return formatDateTime(timestamp);
}

function getAlertBadge(confidence, diseaseLabel = '') {
    if (diseaseLabel && (diseaseLabel.includes('Healthy') || diseaseLabel.toLowerCase() === 'healthy')) {
        return { class: 'low', label: 'HEALTHY', icon: 'fa-check-circle' };
    }
    if (diseaseLabel && diseaseLabel === 'Uncertain') {
        return { class: 'medium', label: 'UNCERTAIN', icon: 'fa-question-circle' };
    }
    if (confidence > 0.70) {
        return { class: 'high', label: 'HIGH RISK', icon: 'fa-exclamation-triangle' };
    } else if (confidence >= 0.30) {
        return { class: 'medium', label: 'MEDIUM RISK', icon: 'fa-eye' };
    } else {
        return { class: 'low', label: 'LOW RISK', icon: 'fa-check-circle' };
    }
}

function getConfidenceColor(confidence, diseaseLabel = '') {
    if (diseaseLabel && diseaseLabel.includes('Healthy')) return 'low';
    if (confidence > 0.70) return 'high';
    if (confidence >= 0.30) return 'medium';
    return 'low';
}

function getDiseaseIcon(disease = '') {
    if (disease.includes('Healthy')) return '<i class="fas fa-check-circle text-success"></i>';
    if (disease.includes('Blight')) return '<i class="fas fa-virus text-danger"></i>';
    if (disease.includes('Rust') || disease.includes('Spot')) return '<i class="fas fa-bacterium text-warning"></i>';
    if (disease.includes('Mold') || disease.includes('Wilt')) return '<i class="fas fa-biohazard text-warning"></i>';
    return '<i class="fas fa-seedling text-info"></i>';
}

// ─── Toast Notifications ────────────────────────────────────────────────────

function showToast(title, message, type = 'info') {
    if (!elements.toastContainer) return;
    const toastId = `toast-${Date.now()}`;
    const toastClass = type === 'alert' ? 'toast-alert' : type === 'warning' ? 'toast-warning' : '';
    const icon = type === 'alert' ? 'fa-exclamation-circle' : type === 'warning' ? 'fa-exclamation-triangle' : 'fa-info-circle';
    const iconColor = type === 'alert' ? 'text-danger' : type === 'warning' ? 'text-warning' : 'text-success';
    
    const toastHTML = `
        <div class="toast custom-toast ${toastClass}" id="${toastId}" role="alert" data-bs-delay="${CONFIG.NOTIFICATION_DURATION}">
            <div class="toast-header bg-transparent border-0">
                <i class="fas ${icon} ${iconColor} me-2"></i>
                <strong class="me-auto">${title}</strong>
                <small>${formatTime(new Date())}</small>
                <button type="button" class="btn-close" data-bs-dismiss="toast"></button>
            </div>
            <div class="toast-body pt-0">
                ${message}
            </div>
        </div>
    `;
    
    elements.toastContainer.insertAdjacentHTML('beforeend', toastHTML);
    const toastEl = document.getElementById(toastId);
    if (toastEl) {
        const toast = new bootstrap.Toast(toastEl);
        toast.show();
        toastEl.addEventListener('hidden.bs.toast', () => toastEl.remove());
    }
}

// ─── Dashboard Data Loading ─────────────────────────────────────────────────

async function loadStats() {
    if (!elements.totalScans) return;
    try {
        const response = await fetch('/api/stats');
        const data = await response.json();
        
        animateCounter(elements.totalScans, data.total_scans_today);
        if (elements.highAlerts) animateCounter(elements.highAlerts, data.alert_breakdown.high || 0);
        if (elements.mediumAlerts) animateCounter(elements.mediumAlerts, data.alert_breakdown.medium || 0);
        if (elements.activeNodes) animateCounter(elements.activeNodes, data.active_nodes);
        
        if (data.latest_alert && elements.latestAlertBanner) {
            updateAlertBanner(data.latest_alert);
        }
        
        if (elements.lastSync) {
            elements.lastSync.textContent = timeAgo(data.server_time);
        }
    } catch (error) {
        console.error('[Stats] Error loading stats:', error);
    }
}

function animateCounter(element, target) {
    if (!element) return;
    const current = parseInt(element.textContent) || 0;
    if (current === target) return;
    
    const diff = target - current;
    const steps = 15;
    const increment = diff / steps;
    let step = 0;
    
    const timer = setInterval(() => {
        step++;
        const value = Math.round(current + (increment * step));
        element.textContent = value;
        if (step >= steps) {
            element.textContent = target;
            clearInterval(timer);
        }
    }, 25);
}

function updateAlertBanner(alert) {
    if (!elements.latestAlertBanner) return;
    const badge = getAlertBadge(alert.confidence_score, alert.disease_label);
    
    if (elements.alertTitle) elements.alertTitle.innerHTML = `${getDiseaseIcon(alert.disease_label)} ${alert.disease_label}`;
    if (elements.alertDescription) elements.alertDescription.textContent = `Detected on ${alert.crop_type} in ${alert.sector || 'Sector 1'} by ${alert.pi_id}`;
    if (elements.alertConfidence) {
        elements.alertConfidence.className = `badge badge-alert ${badge.class}`;
        elements.alertConfidence.innerHTML = `<i class="fas ${badge.icon}"></i> ${badge.label} (${(alert.confidence_score * 100).toFixed(1)}%)`;
    }
    if (elements.alertTime) elements.alertTime.textContent = formatDateTime(alert.timestamp);
    elements.latestAlertBanner.style.display = 'block';
}

// ─── Table Logs Loading ─────────────────────────────────────────────────────

async function loadLogs() {
    if (!elements.logsTableBody) return;
    
    try {
        const crop = elements.filterCrop ? elements.filterCrop.value : '';
        const alert = elements.filterAlert ? elements.filterAlert.value : '';
        
        // On overview dashboard show 6 entries; on dedicated logs show up to 100
        const isLogsPage = window.location.pathname.includes('/logs');
        const limit = isLogsPage ? 100 : 6;
        
        let url = `/api/logs?limit=${limit}`;
        if (crop) url += `&crop=${encodeURIComponent(crop)}`;
        if (alert) url += `&alert=${encodeURIComponent(alert)}`;
        
        const response = await fetch(url);
        const logs = await response.json();
        
        if (elements.logCountBadge) {
            elements.logCountBadge.textContent = `${logs.length} Records`;
        }
        
        renderLogsTable(logs);
    } catch (error) {
        console.error('[Logs] Error loading logs:', error);
    }
}

function renderLogsTable(logs) {
    if (!elements.logsTableBody) return;
    
    if (!logs || logs.length === 0) {
        elements.logsTableBody.innerHTML = `
            <tr>
                <td colspan="8" class="text-center text-muted py-5">
                    <i class="fas fa-inbox fa-2x mb-3 d-block opacity-50"></i>
                    No disease logs found matching criteria
                </td>
            </tr>
        `;
        return;
    }
    
    const rowsHTML = logs.map(log => {
        const badge = getAlertBadge(log.confidence_score, log.disease_label);
        const confColor = getConfidenceColor(log.confidence_score, log.disease_label);
        
        // Image cell thumbnail
        let imageCell;
        if (log.image_path) {
            imageCell = `<img src="/static/${log.image_path}" class="image-thumbnail rounded shadow-sm cursor-pointer" 
                         onclick="viewImage('/static/${log.image_path}', '${log.disease_label}', '${log.crop_type}', ${log.confidence_score}, '${log.timestamp}')" 
                         title="Click to inspect photo" alt="Leaf Specimen">`;
        } else if (log.image_requested) {
            imageCell = `<span class="badge bg-secondary">Uploading...</span>`;
        } else {
            imageCell = `<button class="btn btn-outline-primary btn-sm btn-image-request" 
                         onclick="requestImage(${log.id}, this)">
                         <i class="fas fa-camera me-1"></i> Request
                      </button>`;
        }
        
        return `
            <tr data-id="${log.id}">
                <td>${formatTime(log.timestamp)}</td>
                <td><span class="badge bg-light text-dark border font-monospace">${log.pi_id}</span></td>
                <td><span class="text-muted small">${log.sector || 'Sector 1'}</span></td>
                <td><strong>${log.crop_type}</strong></td>
                <td>${getDiseaseIcon(log.disease_label)} ${log.disease_label}</td>
                <td>
                    <div class="confidence-bar">
                        <div class="confidence-fill ${confColor}" style="width: ${log.confidence_score * 100}%"></div>
                    </div>
                    <span class="fw-bold small">${(log.confidence_score * 100).toFixed(1)}%</span>
                </td>
                <td><span class="badge-alert ${badge.class}"><i class="fas ${badge.icon}"></i> ${badge.label}</span></td>
                <td>${imageCell}</td>
            </tr>
        `;
    }).join('');
    
    elements.logsTableBody.innerHTML = rowsHTML;
}

// ─── Modal & Image Viewer ───────────────────────────────────────────────────

function viewImage(src, caption, crop = '', confidence = null, timestamp = '') {
    const modalImg = document.getElementById('modalImage');
    const modalCap = document.getElementById('modalImageCaption');
    const modalMeta = document.getElementById('modalImageMeta');
    const modalTime = document.getElementById('modalImageTime');
    
    if (modalImg) modalImg.src = src;
    if (modalCap) modalCap.innerHTML = `${getDiseaseIcon(caption)} ${caption}`;
    
    if (modalMeta) {
        let metaHtml = '';
        if (crop) metaHtml += `<span class="badge bg-light text-dark border me-2"><i class="fas fa-seedling text-success me-1"></i>Crop: ${crop}</span>`;
        if (confidence !== null) {
            const confPct = Math.round(confidence * 100);
            metaHtml += `<span class="badge bg-success me-2">${confPct}% Confidence</span>`;
        }
        modalMeta.innerHTML = metaHtml;
    }
    
    if (modalTime && timestamp) modalTime.textContent = `Captured: ${formatDateTime(timestamp)}`;
    
    const modalEl = document.getElementById('imageModal');
    if (modalEl) {
        const modal = new bootstrap.Modal(modalEl);
        modal.show();
    }
}

async function requestImage(logId, button) {
    button.disabled = true;
    button.classList.add('pending');
    button.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Requesting...';
    
    try {
        const response = await fetch('/api/request-image', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ log_id: logId })
        });
        const data = await response.json();
        if (data.success) {
            showToast('Image Requested', data.message, 'info');
        } else {
            showToast('Error', data.error || 'Failed to request image', 'alert');
            button.disabled = false;
            button.classList.remove('pending');
            button.innerHTML = '<i class="fas fa-camera"></i> Request';
        }
    } catch (error) {
        console.error('[Image] Request error:', error);
        button.disabled = false;
        button.classList.remove('pending');
        button.innerHTML = '<i class="fas fa-camera"></i> Request';
    }
}

// ─── System Events Loading ──────────────────────────────────────────────────

async function loadEvents() {
    if (!elements.eventFeed) return;
    try {
        const response = await fetch('/api/system-events?limit=8');
        const events = await response.json();
        
        const eventsHTML = events.map(event => {
            let iconClass = 'sync';
            if (event.event_type.includes('connect')) iconClass = 'connect';
            if (event.event_type.includes('error')) iconClass = 'error';
            if (event.event_type.includes('disease')) iconClass = 'disease';
            
            const icon = event.event_type.includes('connect') ? 'fa-wifi' :
                        event.event_type.includes('error') ? 'fa-times-circle' :
                        event.event_type.includes('disease') ? 'fa-virus' : 'fa-sync';
            
            return `
                <div class="event-item">
                    <div class="event-icon ${iconClass}">
                        <i class="fas ${icon}"></i>
                    </div>
                    <div class="event-content">
                        <p>${event.message}</p>
                        <small>${timeAgo(event.timestamp)}</small>
                    </div>
                </div>
            `;
        }).join('');
        
        elements.eventFeed.innerHTML = eventsHTML || '<p class="text-muted text-center py-4">No system events logged</p>';
    } catch (error) {
        console.error('[Events] Error loading events:', error);
    }
}

// ─── Charts ─────────────────────────────────────────────────────────────────

function initCharts() {
    const hourlyEl = document.getElementById('hourlyChart');
    const diseaseEl = document.getElementById('diseaseChart');
    if (!hourlyEl || !diseaseEl) return;
    
    // Hourly Activity Chart
    const hourlyCtx = hourlyEl.getContext('2d');
    state.hourlyChart = new Chart(hourlyCtx, {
        type: 'line',
        data: {
            labels: Array.from({length: 24}, (_, i) => `${i}:00`),
            datasets: [{
                label: 'Scans',
                data: new Array(24).fill(0),
                borderColor: '#2e7d32',
                backgroundColor: 'rgba(46, 125, 50, 0.1)',
                borderWidth: 2,
                fill: true,
                tension: 0.4,
                pointRadius: 3,
                pointBackgroundColor: '#2e7d32'
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
                y: { beginAtZero: true, ticks: { stepSize: 1, font: { size: 11 } }, grid: { color: 'rgba(0,0,0,0.05)' } },
                x: { ticks: { font: { size: 11 }, maxTicksLimit: 8 }, grid: { display: false } }
            }
        }
    });
    
    // Disease Distribution Chart
    const diseaseCtx = diseaseEl.getContext('2d');
    state.diseaseChart = new Chart(diseaseCtx, {
        type: 'doughnut',
        data: {
            labels: ['Healthy', 'Diseased / Review'],
            datasets: [{
                data: [0, 0],
                backgroundColor: ['#66bb6a', '#d32f2f'],
                borderWidth: 0,
                hoverOffset: 4
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { position: 'bottom', labels: { padding: 12, font: { size: 11 } } }
            },
            cutout: '65%'
        }
    });
    
    loadChartData();
}

async function loadChartData() {
    if (!state.hourlyChart || !state.diseaseChart) return;
    try {
        const trendResponse = await fetch('/api/hourly-trend');
        const trendData = await trendResponse.json();
        state.hourlyChart.data.labels = trendData.labels;
        state.hourlyChart.data.datasets[0].data = trendData.data;
        state.hourlyChart.update();
        
        const statsResponse = await fetch('/api/stats');
        const stats = await statsResponse.json();
        const healthy = stats.alert_breakdown.low || 0;
        const diseased = (stats.alert_breakdown.high || 0) + (stats.alert_breakdown.medium || 0);
        state.diseaseChart.data.datasets[0].data = [healthy, diseased];
        state.diseaseChart.update();
    } catch (error) {
        console.error('[Charts] Error loading chart data:', error);
    }
}

// ─── Test Data Generator ────────────────────────────────────────────────────

async function generateTestData() {
    if (!elements.testDataBtn) return;
    const btn = elements.testDataBtn;
    const originalHTML = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Sending...';
    
    try {
        const response = await fetch('/api/test-data', { method: 'POST' });
        const data = await response.json();
        if (data.success) {
            showToast('Test Data Sent', `${data.data.disease_label} on ${data.data.crop_type}`, 'info');
            loadStats();
            loadLogs();
            loadEvents();
            loadChartData();
        }
    } catch (error) {
        console.error('[Test] Error:', error);
    } finally {
        btn.disabled = false;
        btn.innerHTML = originalHTML;
    }
}

// ─── Sidebar Toggle ─────────────────────────────────────────────────────────

function toggleSidebar() {
    const sidebar = document.getElementById('sidebar');
    const overlay = document.getElementById('sidebarOverlay');
    if (sidebar) sidebar.classList.toggle('show');
    if (overlay) overlay.classList.toggle('show');
}

// ─── Polling Loop ───────────────────────────────────────────────────────────

function startPolling() {
    loadStats();
    loadLogs();
    loadEvents();
    
    setInterval(() => {
        if (state.isPolling) {
            loadStats();
            loadLogs();
            loadEvents();
        }
    }, CONFIG.POLL_INTERVAL);
    
    setInterval(() => {
        if (state.isPolling) {
            loadChartData();
        }
    }, CONFIG.CHART_UPDATE_INTERVAL);
}

// ─── Event Listeners ────────────────────────────────────────────────────────

document.addEventListener('DOMContentLoaded', () => {
    initCharts();
    startPolling();
    
    elements.sidebarToggle?.addEventListener('click', toggleSidebar);
    elements.sidebarClose?.addEventListener('click', toggleSidebar);
    elements.sidebarOverlay?.addEventListener('click', toggleSidebar);
    
    elements.refreshBtn?.addEventListener('click', () => {
        const icon = elements.refreshBtn.querySelector('i');
        if (icon) icon.classList.add('fa-spin');
        Promise.all([loadStats(), loadLogs(), loadEvents(), loadChartData()])
            .then(() => {
                setTimeout(() => { if (icon) icon.classList.remove('fa-spin'); }, 500);
                showToast('Refreshed', 'Dashboard data synchronized', 'info');
            });
    });
    
    elements.testDataBtn?.addEventListener('click', generateTestData);
    elements.filterCrop?.addEventListener('change', loadLogs);
    elements.filterAlert?.addEventListener('change', loadLogs);
});

// Expose functions globally for onclick events in HTML
window.requestImage = requestImage;
window.viewImage = viewImage;
window.getDiseaseIcon = getDiseaseIcon;
window.formatTime = formatTime;
window.showToast = showToast;
