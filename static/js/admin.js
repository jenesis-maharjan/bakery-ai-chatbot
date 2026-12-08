// ==========================================
// ADMIN DASHBOARD - COMPLETE JAVASCRIPT
// WITH DATE PICKER, RS. CURRENCY, ORDER MANAGEMENT
// ==========================================

let revenueChart = null;
let rewardChart = null;
let currentPeriod = 'week';
let currentStartDate = null;
let currentEndDate = null;
let allOrders = [];
let currentFilter = 'all';

// ==========================================
// DATE HELPER FUNCTIONS
// ==========================================

function formatDateForAPI(date) {
    return date.toISOString().split('T')[0];
}

function getDateRange(period) {
    const today = new Date();
    let startDate = new Date(today);
    
    switch(period) {
        case 'day':
            startDate = today;
            break;
        case 'week':
            startDate.setDate(today.getDate() - 7);
            break;
        case 'month':
            startDate.setDate(today.getDate() - 30);
            break;
        default:
            startDate.setDate(today.getDate() - 7);
    }
    
    return {
        start_date: formatDateForAPI(startDate),
        end_date: formatDateForAPI(today)
    };
}

// ==========================================
// DASHBOARD DATA LOADING
// ==========================================

async function loadDashboard(period = currentPeriod, startDate = null, endDate = null) {
    try {
        let url = '/admin/api/stats?period=' + period;
        
        if (period === 'custom' && startDate && endDate) {
            url += `&start_date=${startDate}&end_date=${endDate}`;
        }
        
        const response = await fetch(url);
        
        if (response.status === 401) {
            window.location.href = '/admin/login';
            return;
        }
        
        const data = await response.json();
        
        if (data.error) {
            console.error('API Error:', data.error);
            return;
        }
        
        // Update summary stats with Rs. currency
        const revenueEl = document.getElementById('totalRevenue');
        const ordersEl = document.getElementById('totalOrders');
        const avgOrderEl = document.getElementById('avgOrderValue');
        const revenuePeriodEl = document.getElementById('revenuePeriod');
        const ordersPeriodEl = document.getElementById('ordersPeriod');
        
        if (revenueEl) revenueEl.innerHTML = `Rs.${(data.summary?.revenue || 0).toLocaleString('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2})}`;
        if (ordersEl) ordersEl.innerHTML = data.summary?.orders || 0;
        if (avgOrderEl) avgOrderEl.innerHTML = `Rs.${(data.summary?.avg_order_value || 0).toLocaleString('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2})}`;
        
        // Update period labels
        const startDateDisplay = data.summary?.start_date ? new Date(data.summary.start_date).toLocaleDateString('en-IN') : 'N/A';
        const endDateDisplay = data.summary?.end_date ? new Date(data.summary.end_date).toLocaleDateString('en-IN') : 'N/A';
        if (revenuePeriodEl) revenuePeriodEl.innerHTML = `${startDateDisplay} - ${endDateDisplay}`;
        if (ordersPeriodEl) ordersPeriodEl.innerHTML = `${startDateDisplay} - ${endDateDisplay}`;
        
        // Update bot stats
        const totalChatsEl = document.getElementById('totalChats');
        const totalCustomersEl = document.getElementById('totalCustomers');
        const botAccuracyEl = document.getElementById('botAccuracy');
        
        if (totalChatsEl) totalChatsEl.innerHTML = formatNumber(data.bot_stats?.total_chats || 0);
        if (totalCustomersEl) totalCustomersEl.innerHTML = formatNumber(data.total_customers || 0);
        
        const accuracy = data.bot_stats?.avg_confidence ? (data.bot_stats.avg_confidence * 100).toFixed(1) : 'N/A';
        if (botAccuracyEl) botAccuracyEl.innerHTML = accuracy === 'N/A' ? 'N/A' : accuracy + '%';
        
        // Update top items
        updateTopItems(data.top_items);
        
        // Update tier stats
        updateTierStats(data.tier_stats);
        
        // Update chart
        updateChart(data.daily_chart);
        
        // Store orders for filtering
        allOrders = data.recent_orders || [];
        updateOrdersTable();
        
    } catch (error) {
        console.error('Error loading dashboard:', error);
    }
}

// ==========================================
// PERIOD BUTTON HANDLERS
// ==========================================

function setPeriod(period) {
    currentPeriod = period;
    
    // Update active button styling
    document.querySelectorAll('.period-btn').forEach(btn => {
        btn.classList.remove('active');
        if (btn.dataset.period === period) {
            btn.classList.add('active');
        }
    });
    
    // Clear date inputs if using preset periods
    if (period !== 'custom') {
        const startDateInput = document.getElementById('startDate');
        const endDateInput = document.getElementById('endDate');
        if (startDateInput) startDateInput.value = '';
        if (endDateInput) endDateInput.value = '';
    }
    
    loadDashboard(period);
}

function applyCustomDate() {
    const startDateInput = document.getElementById('startDate');
    const endDateInput = document.getElementById('endDate');
    
    const startDate = startDateInput ? startDateInput.value : '';
    const endDate = endDateInput ? endDateInput.value : '';
    
    if (!startDate || !endDate) {
        alert('Please select both start and end dates');
        return;
    }
    
    if (new Date(startDate) > new Date(endDate)) {
        alert('Start date cannot be after end date');
        return;
    }
    
    currentPeriod = 'custom';
    
    // Update active button styling
    document.querySelectorAll('.period-btn').forEach(btn => {
        btn.classList.remove('active');
    });
    
    loadDashboard('custom', startDate, endDate);
}

// ==========================================
// UI UPDATE FUNCTIONS
// ==========================================

function formatNumber(num) {
    if (num >= 1000) {
        return (num / 1000).toFixed(1) + 'k';
    }
    return num.toString();
}

function formatItemName(itemName) {
    if (!itemName) return '';
    return itemName.replace(/_/g, ' ').replace(/\b\w/g, l => l.toUpperCase());
}

function formatDate(dateString) {
    if (!dateString) return '';
    const date = new Date(dateString);
    return date.toLocaleDateString('en-IN', { 
        year: 'numeric', 
        month: 'short', 
        day: 'numeric'
    });
}

function updateTopItems(topItems) {
    const topItemsDiv = document.getElementById('topItems');
    if (!topItemsDiv) return;
    
    if (!topItems || topItems.length === 0) {
        topItemsDiv.innerHTML = '<p class="loading">No data yet</p>';
        return;
    }
    
    topItemsDiv.innerHTML = topItems.map(item => `
        <p>
            <span><i class="fas fa-cookie-bite"></i> ${formatItemName(item.item_name)}</span>
            <strong>${item.total_sold} sold</strong>
        </p>
    `).join('');
}

function updateTierStats(tierStats) {
    const tierDiv = document.getElementById('tierStats');
    if (!tierDiv) return;
    
    if (!tierStats || tierStats.length === 0) {
        tierDiv.innerHTML = '<p class="loading">No data yet</p>';
        return;
    }
    
    const tierOrder = { 'Platinum': 1, 'Gold': 2, 'Silver': 3, 'Bronze': 4 };
    const sortedTiers = [...tierStats].sort((a, b) => (tierOrder[a.current_tier] || 5) - (tierOrder[b.current_tier] || 5));
    
    const tierIcons = {
        'Platinum': '👑',
        'Gold': '⭐',
        'Silver': '✨',
        'Bronze': '🌟'
    };
    
    tierDiv.innerHTML = sortedTiers.map(tier => `
        <p>
            <span>${tierIcons[tier.current_tier] || '📊'} ${tier.current_tier}</span>
            <strong>${tier.count} customers</strong>
        </p>
    `).join('');
}

function updateChart(dailyStats) {
    const chartCanvas = document.getElementById('revenueChart');
    if (!chartCanvas) return;
    
    if (!dailyStats || dailyStats.length === 0) {
        if (revenueChart) revenueChart.destroy();
        return;
    }
    
    const ctx = chartCanvas.getContext('2d');
    if (revenueChart) revenueChart.destroy();
    
    revenueChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels: dailyStats.map(d => d.day),
            datasets: [
                {
                    label: 'Revenue (Rs.)',
                    data: dailyStats.map(d => d.revenue),
                    borderColor: '#8B4513',
                    backgroundColor: 'rgba(139, 69, 19, 0.1)',
                    tension: 0.4,
                    fill: true,
                    pointBackgroundColor: '#8B4513',
                    pointBorderColor: '#fff',
                    pointRadius: 4,
                    pointHoverRadius: 6,
                    yAxisID: 'y'
                },
                {
                    label: 'Orders',
                    data: dailyStats.map(d => d.orders),
                    borderColor: '#4CAF50',
                    backgroundColor: 'rgba(76, 175, 80, 0.1)',
                    tension: 0.4,
                    fill: true,
                    pointBackgroundColor: '#4CAF50',
                    pointBorderColor: '#fff',
                    pointRadius: 4,
                    pointHoverRadius: 6,
                    yAxisID: 'y1'
                }
            ]
        },
        options: {
            responsive: true,
            maintainAspectRatio: true,
            interaction: {
                mode: 'index',
                intersect: false
            },
            plugins: {
                legend: {
                    position: 'top',
                },
                tooltip: {
                    callbacks: {
                        label: function(context) {
                            let label = context.dataset.label || '';
                            let value = context.raw;
                            if (context.dataset.label === 'Revenue (Rs.)') {
                                value = `Rs.${value.toLocaleString('en-IN', {minimumFractionDigits: 2})}`;
                            }
                            return label + ': ' + value;
                        }
                    }
                }
            },
            scales: {
                y: {
                    beginAtZero: true,
                    title: {
                        display: true,
                        text: 'Revenue (Rs.)'
                    },
                    ticks: {
                        callback: function(value) {
                            return 'Rs.' + value.toLocaleString('en-IN');
                        }
                    }
                },
                y1: {
                    position: 'right',
                    beginAtZero: true,
                    title: {
                        display: true,
                        text: 'Orders'
                    },
                    grid: {
                        drawOnChartArea: false
                    }
                }
            }
        }
    });
}

// ==========================================
// ORDERS TABLE FUNCTIONS
// ==========================================

function updateOrdersTable() {
    const ordersList = document.getElementById('ordersList');
    if (!ordersList) return;
    
    let filteredOrders = allOrders;
    if (currentFilter !== 'all') {
        filteredOrders = allOrders.filter(order => order.order_status === currentFilter);
    }
    
    if (!filteredOrders || filteredOrders.length === 0) {
        ordersList.innerHTML = '<tr><td colspan="6" style="text-align:center">No orders found</td></tr>';
        return;
    }
    
    ordersList.innerHTML = filteredOrders.map(order => `
        <tr>
            <td>#${order.id}</td>
            <td>${escapeHtml(order.customer_name)}</td>
            <td>Rs.${parseFloat(order.total).toLocaleString('en-IN', {minimumFractionDigits: 2})}</td>
            <td>${formatDate(order.date)}</td>
            <td><span class="status-${order.order_status}">${order.order_status}</span></td>
            <td>
                <button class="action-btn view" onclick="viewOrder(${order.id})">
                    <i class="fas fa-eye"></i> View
                </button>
                ${order.order_status === 'pending' ? `
                <button class="action-btn deliver" onclick="updateStatus(${order.id}, 'delivered')">
                    <i class="fas fa-check"></i> Deliver
                </button>
                ` : ''}
                <button class="action-btn bill" onclick="downloadBill(${order.id})">
                    <i class="fas fa-download"></i> Bill PDF
                </button>
            </td>
        </tr>
    `).join('');
}

async function updateStatus(orderId, status) {
    if (!confirm(`Mark order #${orderId} as ${status}?`)) return;
    
    try {
        const response = await fetch(`/admin/api/orders/${orderId}/status`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ status: status })
        });
        
        const data = await response.json();
        
        if (data.success) {
            showNotification(`✅ Order #${orderId} marked as ${status}!`, 'success');
            loadDashboard(currentPeriod);
        } else {
            showNotification('❌ Failed to update status', 'error');
        }
    } catch (error) {
        console.error('Update status error:', error);
        showNotification('❌ Error updating status', 'error');
    }
}

async function viewOrder(orderId) {
    try {
        const response = await fetch(`/admin/api/orders/${orderId}/bill`);
        const data = await response.json();
        
        if (data.error) {
            showNotification(data.error, 'error');
            return;
        }
        
        let itemsHtml = `
            <table class="order-items-table">
                <thead>
                    <tr><th>Item</th><th>Quantity</th><th>Price</th><th>Total</th></tr>
                </thead>
                <tbody>
        `;
        
        data.items.forEach(item => {
            itemsHtml += `
                <tr>
                    <td>${formatItemName(item.item_name)}</td>
                    <td>${item.quantity}</td>
                    <td>Rs.${parseFloat(item.price).toLocaleString('en-IN', {minimumFractionDigits: 2})}</td>
                    <td>Rs.${(item.quantity * item.price).toLocaleString('en-IN', {minimumFractionDigits: 2})}</td>
                </tr>
            `;
        });
        
        itemsHtml += '</tbody></table>';
        
        const modalBody = document.getElementById('orderModalBody');
        if (modalBody) {
            modalBody.innerHTML = `
                <div class="bill-details">
                    <p><strong>Order ID:</strong> #${data.order.id}</p>
                    <p><strong>Customer:</strong> ${escapeHtml(data.order.customer_name)}</p>
                    <p><strong>Email:</strong> ${escapeHtml(data.order.email)}</p>
                    <p><strong>Phone:</strong> ${escapeHtml(data.order.phone)}</p>
                    <p><strong>Address:</strong> ${escapeHtml(data.order.address)}</p>
                    <p><strong>Date:</strong> ${formatDate(data.order.date)}</p>
                    <p><strong>Status:</strong> <span class="status-${data.order.order_status}">${data.order.order_status}</span></p>
                    
                    <h4 style="margin: 15px 0 10px 0;">Order Items:</h4>
                    ${itemsHtml}
                    
                    <h3 style="margin-top: 15px;">Grand Total: Rs.${parseFloat(data.order.total).toLocaleString('en-IN', {minimumFractionDigits: 2})}</h3>
                    
                    ${data.order.order_status === 'pending' ? `
                    <button class="action-btn deliver" onclick="updateStatus(${orderId}, 'delivered'); closeModal();" style="margin-top:15px;">
                        <i class="fas fa-check"></i> Mark as Delivered
                    </button>
                    ` : ''}
                    <button class="action-btn bill" onclick="downloadBill(${orderId})" style="margin-top:15px; margin-left:10px;">
                        <i class="fas fa-download"></i> Download Bill PDF
                    </button>
                </div>
            `;
        }
        
        const modal = document.getElementById('orderModal');
        if (modal) {
            modal.style.display = 'flex';
        }
    } catch (error) {
        console.error('View order error:', error);
        showNotification('❌ Error loading order details', 'error');
    }
}

function downloadBill(orderId) {
    window.open(`/generate_bill_pdf/${orderId}`, '_blank');
}

function closeModal() {
    const modal = document.getElementById('orderModal');
    if (modal) {
        modal.style.display = 'none';
    }
}

// ==========================================
// EXPORT FUNCTIONS
// ==========================================

function exportData(type, format) {
    window.location.href = `/admin/api/export/${type}/${format}`;
}

// ==========================================
// NOTIFICATION FUNCTION
// ==========================================

function showNotification(message, type) {
    // Remove existing notification
    const existing = document.querySelector('.notification');
    if (existing) existing.remove();
    
    const notification = document.createElement('div');
    notification.className = `notification notification-${type}`;
    notification.innerHTML = `
        <i class="fas ${type === 'success' ? 'fa-check-circle' : 'fa-exclamation-circle'}"></i>
        <span>${message}</span>
    `;
    
    notification.style.cssText = `
        position: fixed;
        bottom: 20px;
        right: 20px;
        padding: 12px 20px;
        background: ${type === 'success' ? '#4CAF50' : '#f44336'};
        color: white;
        border-radius: 8px;
        z-index: 10000;
        animation: slideIn 0.3s ease;
        display: flex;
        align-items: center;
        gap: 10px;
        box-shadow: 0 2px 10px rgba(0,0,0,0.2);
    `;
    
    document.body.appendChild(notification);
    
    setTimeout(() => {
        notification.remove();
    }, 3000);
}

// Add animation styles if not already present
if (!document.querySelector('#admin-notification-styles')) {
    const style = document.createElement('style');
    style.id = 'admin-notification-styles';
    style.textContent = `
        @keyframes slideIn {
            from { transform: translateX(100%); opacity: 0; }
            to { transform: translateX(0); opacity: 1; }
        }
    `;
    document.head.appendChild(style);
}

// ==========================================
// ESCAPE HTML HELPER
// ==========================================

function escapeHtml(text) {
    if (!text) return '';
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// ==========================================
// EVENT LISTENERS & INITIALIZATION
// ==========================================

document.addEventListener('DOMContentLoaded', function() {
    console.log("Admin dashboard loaded");
    
    // Set default date inputs to last 7 days
    const today = new Date();
    const weekAgo = new Date(today);
    weekAgo.setDate(today.getDate() - 7);
    
    const startDateInput = document.getElementById('startDate');
    const endDateInput = document.getElementById('endDate');
    
    if (startDateInput) {
        startDateInput.value = formatDateForAPI(weekAgo);
    }
    if (endDateInput) {
        endDateInput.value = formatDateForAPI(today);
    }
    
    // Period buttons
    document.querySelectorAll('.period-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            const period = btn.dataset.period;
            setPeriod(period);
        });
    });
    
    // Filter buttons
    document.querySelectorAll('.filter-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.filter-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            currentFilter = btn.dataset.filter;
            updateOrdersTable();
        });
    });
    
    // Load initial data
    loadDashboard('week');
    loadRLData();
    
    // Auto-refresh every 30 seconds
    setInterval(() => {
        loadDashboard(currentPeriod);
        loadRLData();
    }, 30000);
});


// ==========================================
// Q-LEARNING / REINFORCEMENT SIGNAL VISUALIZATION
// ==========================================

async function loadRLData() {
    try {
        const [historyRes, qtableRes] = await Promise.all([
            fetch('/admin/api/q-learning/reward-history?limit=50'),
            fetch('/admin/api/q-learning/q-table?limit=30')
        ]);
        const historyData = await historyRes.json();
        const qtableData = await qtableRes.json();

        renderRewardChart(historyData.history || []);
        renderRewardHistoryTable(historyData.history || []);
        renderQTable(qtableData.q_table || []);
    } catch (e) {
        console.error('Failed to load RL data:', e);
        document.getElementById('rewardHistoryBody').innerHTML =
            '<tr><td colspan="6" style="text-align:center">No reward events yet — place an order, chat a bit, or submit feedback, then hit Refresh.</td></tr>';
        document.getElementById('qTableBody').innerHTML =
            '<tr><td colspan="3" style="text-align:center">No Q-table data yet.</td></tr>';
    }
}

function renderRewardChart(history) {
    const ctx = document.getElementById('rewardChart');
    if (!ctx) return;

    const labels = history.map((h, i) => `#${i + 1}`);
    const qValues = history.map(h => h.q_value);
    const rewards = history.map(h => h.reward);

    if (rewardChart) rewardChart.destroy();

    if (history.length === 0) {
        return;
    }

    rewardChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels: labels,
            datasets: [
                {
                    label: 'Q-Value after event',
                    data: qValues,
                    borderColor: '#8B4513',
                    backgroundColor: 'rgba(139,69,19,0.1)',
                    tension: 0.2,
                    fill: true,
                    pointRadius: 3
                },
                {
                    label: 'Raw reward received',
                    data: rewards,
                    borderColor: '#2196F3',
                    borderDash: [5, 5],
                    pointRadius: 2,
                    fill: false
                }
            ]
        },
        options: {
            responsive: true,
            plugins: { legend: { display: true, position: 'top' } },
            scales: {
                y: { title: { display: true, text: 'Value' } },
                x: { title: { display: true, text: 'Reward event (chronological)' } }
            }
        }
    });
}

function renderQTable(rows) {
    const tbody = document.getElementById('qTableBody');
    if (!tbody) return;
    if (!rows.length) {
        tbody.innerHTML = '<tr><td colspan="3" style="text-align:center">No Q-table data yet — interact with the bot first.</td></tr>';
        return;
    }
    tbody.innerHTML = rows.map(r => `
        <tr>
            <td>${r.state}</td>
            <td><span class="status-${r.action === 'order_completed' ? 'delivered' : 'pending'}">${r.action}</span></td>
            <td style="font-weight:600; color:${r.q_value >= 0 ? '#4CAF50' : '#f44336'}">${r.q_value.toFixed(3)}</td>
        </tr>
    `).join('');
}

function renderRewardHistoryTable(history) {
    const tbody = document.getElementById('rewardHistoryBody');
    if (!tbody) return;
    if (!history.length) {
        tbody.innerHTML = '<tr><td colspan="6" style="text-align:center">No reward events yet.</td></tr>';
        return;
    }
    const recent = [...history].reverse(); // most recent first for the table
    tbody.innerHTML = recent.map(h => `
        <tr>
            <td>${new Date(h.created_at).toLocaleString()}</td>
            <td>${h.source}</td>
            <td>${h.state_repr}</td>
            <td>${h.action}</td>
            <td style="font-weight:600; color:${h.reward >= 0 ? '#4CAF50' : '#f44336'}">${h.reward > 0 ? '+' : ''}${h.reward}</td>
            <td>${Number(h.q_value).toFixed(3)}</td>
        </tr>
    `).join('');
}