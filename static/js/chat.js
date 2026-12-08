// ==========================================
// BAKERY CHATBOT - COMPLETE JAVASCRIPT
// ==========================================

// DOM Elements
const chatMessages = document.getElementById('chatMessages');
const messageInput = document.getElementById('messageInput');
const loadingOverlay = document.getElementById('loadingOverlay');

// ==========================================
// UI HELPER FUNCTIONS
// ==========================================

function removeActiveClass() {
    document.querySelectorAll('.quick-btn').forEach(btn => btn.classList.remove('active'));
}

function setActiveButton(action) {
    removeActiveClass();
    const btn = document.querySelector(`.quick-btn[data-action="${action}"]`);
    if (btn) btn.classList.add('active');
}

function closeModal() {
    document.getElementById('checkoutModal').style.display = 'none';
}

function showCheckoutModal() {
    const modal = document.getElementById('checkoutModal');
    modal.style.display = 'flex';
    modal.style.alignItems = 'center';
    modal.style.justifyContent = 'center';
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

function formatCurrency(amount) {
    return `Rs.${amount.toFixed(2)}`;
}

function getCurrentTime() {
    return new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

// ==========================================
// MESSAGE HANDLING
// ==========================================

function addMessage(sender, text) {
    const messageDiv = document.createElement('div');
    messageDiv.className = sender === 'user' ? 'user-message' : 'bot-message';
    const time = getCurrentTime();
    
    let formattedText = escapeHtml(text);
    formattedText = formattedText.replace(/\n/g, '<br>');
    
    if (sender === 'user') {
        messageDiv.innerHTML = `
            <div class="message-content user-content">
                <div class="message-text">${formattedText}</div>
                <div class="message-time">${time}</div>
            </div>
            <div class="message-avatar user-avatar">
                <i class="fas fa-user"></i>
            </div>
        `;
    } else {
        messageDiv.innerHTML = `
            <div class="message-avatar">
                <i class="fas fa-robot"></i>
            </div>
            <div class="message-content">
                <div class="message-text">${formattedText}</div>
                <div class="message-time">${time}</div>
            </div>
        `;
    }
    
    chatMessages.appendChild(messageDiv);
    chatMessages.scrollTop = chatMessages.scrollHeight;
}

function setWelcomeMessage() {
    const welcomeText = "🍰 **Welcome to our premium bakery!** 🍰\n\n" +
        "✨ **Today's Special Offers:**\n" +
        "• Buy 3 pastries → Get 1 FREE!\n" +
        "• 15% OFF on all croissants!\n" +
        "• 10% OFF on orders above Rs.50!\n\n" +
        "🔥 **Our Bestsellers:** 🔥\n" +
        "• Chocolate Cake - Rs.600\n" +
        "• Butter Croissant - Rs.200\n" +
        "• Brownie - Rs.180\n\n" +
        "💡 **Try these:**\n" +
        "• Type '2 chocolate cake' to order\n" +
        "• Type 'menu' to see all items\n" +
        "• Type 'cart' to view your cart\n" +
        "• Type 'checkout' to place order\n\n" +
        "Start ordering now! 🎉";
    
    if (chatMessages.children.length === 0) {
        addMessage('bot', welcomeText);
    }
}

// ==========================================
// API CALLS
// ==========================================

async function sendMessage() {
    const message = messageInput.value.trim();
    if (!message) return;
    
    addMessage('user', message);
    messageInput.value = '';
    loadingOverlay.style.display = 'flex';
    
    try {
        const response = await fetch('/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message: message })
        });
        
        const data = await response.json();
        loadingOverlay.style.display = 'none';
        addMessage('bot', data.reply);
        
        await loadOrderSummary();
        
        if (message.toLowerCase() === 'checkout') {
            showCheckoutModal();
        }
    } catch (error) {
        loadingOverlay.style.display = 'none';
        addMessage('bot', '❌ Network error. Please try again.');
        console.error('Send message error:', error);
    }
}

function sendQuick(text) {
    messageInput.value = text;
    
    if (text === 'show cart') {
        showCartAsMessage();
    } else if (text === 'bill') {
        showBillAsMessage();
    } else {
        sendMessage();
    }
}

// ==========================================
// CART FUNCTIONS
// ==========================================

async function loadOrderSummary() {
    try {
        const response = await fetch('/get_cart');
        const data = await response.json();
        const cartPreview = document.getElementById('cartPreview');
        
        if (!cartPreview) return;
        
        if (!data.cart || data.cart.length === 0) {
            cartPreview.innerHTML = '<p class="empty-cart">✨ No items in cart<br>Type "menu" to start!</p>';
        } else {
            let html = '';
            data.cart.forEach(item => {
                html += `<div class="cart-item">
                    <strong>${item.name}</strong><br>
                    📦 ${item.qty} x Rs.${item.price} = <strong>Rs.${item.total}</strong>
                </div>`;
            });
            
            if (data.discount > 0) {
                html += `<div class="discount-item">
                    🎉 <strong>You Saved!</strong> 🎉<br>
                    -${formatCurrency(data.discount)}
                </div>`;
            }
            
            html += `<div class="cart-item" style="margin-top: 10px; background: rgba(255,215,0,0.2);">
                <strong>💰 TOTAL: ${formatCurrency(data.total)}</strong>
            </div>`;
            
            cartPreview.innerHTML = html;
        }
    } catch (error) {
        console.error('Error loading cart:', error);
        const cartPreview = document.getElementById('cartPreview');
        if (cartPreview) {
            cartPreview.innerHTML = '<p class="empty-cart">⚠️ Error loading cart</p>';
        }
    }
}

async function showCartAsMessage() {
    try {
        const response = await fetch('/get_cart');
        const data = await response.json();
        
        if (!data.cart || data.cart.length === 0) {
            addMessage('bot', '🛒 Your cart is empty!\n\nType "menu" to see our delicious items and start ordering! 🍰');
        } else {
            let cartMessage = '🛒 YOUR SHOPPING CART 🛒\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n';
            
            data.cart.forEach(item => {
                cartMessage += `🍰 ${item.name}\n   Quantity: ${item.qty} x Rs.${item.price} = Rs.${item.total}\n\n`;
            });
            
            cartMessage += '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n';
            
            if (data.discount > 0) {
                cartMessage += `🎉 DISCOUNTS APPLIED:\n${data.discount_message}`;
                cartMessage += '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n';
            }
            
            cartMessage += `💰 Subtotal: ${formatCurrency(data.subtotal)}\n`;
            if (data.discount > 0) cartMessage += `🎁 Discount: -${formatCurrency(data.discount)}\n`;
            cartMessage += `📊 Tax (8%): ${formatCurrency(data.tax)}\n`;
            cartMessage += `💎 TOTAL: ${formatCurrency(data.total)}\n\n`;
            cartMessage += '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n';
            cartMessage += '💡 Type "checkout" to place your order and earn loyalty points! ✨';
            
            addMessage('bot', cartMessage);
        }
    } catch (error) {
        addMessage('bot', '❌ Error loading cart. Please try again.');
        console.error('Show cart error:', error);
    }
}

async function showBillAsMessage() {
    try {
        const response = await fetch('/get_cart');
        const data = await response.json();
        
        if (!data.cart || data.cart.length === 0) {
            addMessage('bot', '💰 Your cart is empty!\n\nAdd some items first to see your bill. Type "menu" to start ordering! 🍰');
        } else {
            let billMessage = '💰 YOUR BILL 💰\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\nORDER SUMMARY:\n\n';
            
            data.cart.forEach(item => {
                billMessage += `   • ${item.name}\n     ${item.qty} x Rs.${item.price} = Rs.${item.total}\n\n`;
            });
            
            billMessage += '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n';
            billMessage += `Subtotal: ${formatCurrency(data.subtotal)}\n`;
            if (data.discount > 0) {
                billMessage += `Discount: -${formatCurrency(data.discount)}\n   (Applied automatically! 🎉)\n`;
            }
            billMessage += `Tax (8%): ${formatCurrency(data.tax)}\n`;
            billMessage += `GRAND TOTAL: ${formatCurrency(data.total)}\n\n`;
            billMessage += '━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n';
            billMessage += '💡 Ready to order? Type "checkout" to complete your purchase!\n✨ You\'ll earn loyalty points on this order!';
            
            addMessage('bot', billMessage);
        }
    } catch (error) {
        addMessage('bot', '❌ Error loading bill. Please try again.');
        console.error('Show bill error:', error);
    }
}

async function clearCart() {
    loadingOverlay.style.display = 'flex';
    try {
        const response = await fetch('/clear_cart', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' }
        });
        const data = await response.json();
        loadingOverlay.style.display = 'none';
        addMessage('bot', data.reply);
        await loadOrderSummary();
    } catch (error) {
        loadingOverlay.style.display = 'none';
        addMessage('bot', '❌ Error clearing cart');
        console.error('Clear cart error:', error);
    }
}

// ==========================================
// MODAL FUNCTIONS
// ==========================================

function showFeedbackModal() {
    const modal = document.getElementById('feedbackModal');
    if (modal) {
        modal.style.display = 'flex';
        modal.style.alignItems = 'center';
        modal.style.justifyContent = 'center';
    }
}

function closeFeedbackModal() {
    const modal = document.getElementById('feedbackModal');
    if (modal) {
        modal.style.display = 'none';
    }
}

// ==========================================
// SIDEBAR TOGGLE FUNCTIONS
// ==========================================

function toggleSidebar() {
    const sidebar = document.getElementById('sidebar');
    const outsideBtn = document.getElementById('sidebarToggleOutside');
    
    if (!sidebar) return;
    
    // Toggle collapsed class
    sidebar.classList.toggle('collapsed');
    const isCollapsed = sidebar.classList.contains('collapsed');
    
    // Show/hide outside button manually (backup for CSS selector)
    if (outsideBtn) {
        if (isCollapsed) {
            outsideBtn.style.display = 'flex';
        } else {
            outsideBtn.style.display = 'none';
        }
    }
    
    // Save preference
    localStorage.setItem('sidebarCollapsed', isCollapsed);
}

function loadSidebarState() {
    const saved = localStorage.getItem('sidebarCollapsed');
    const sidebar = document.getElementById('sidebar');
    const outsideBtn = document.getElementById('sidebarToggleOutside');
    
    if (saved === 'true' && sidebar) {
        sidebar.classList.add('collapsed');
        if (outsideBtn) {
            outsideBtn.style.display = 'flex';
        }
    } else if (sidebar) {
        sidebar.classList.remove('collapsed');
        if (outsideBtn) {
            outsideBtn.style.display = 'none';
        }
    }
}

// ==========================================
// CHECKOUT FORM HANDLER
// ==========================================

const checkoutForm = document.getElementById('checkoutForm');
if (checkoutForm) {
    checkoutForm.addEventListener('submit', async function(e) {
        e.preventDefault();
        
        const name = document.getElementById('customerName').value;
        const email = document.getElementById('customerEmail').value;
        const phone = document.getElementById('phoneNumber').value;
        const address = document.getElementById('deliveryAddress').value;
        
        if (!name || !email || !phone || !address) {
            alert('❌ Please fill all fields');
            return;
        }
        
        loadingOverlay.style.display = 'flex';
        document.getElementById('checkoutModal').style.display = 'none';
        
        try {
            const response = await fetch('/checkout', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ name, email, phone, address })
            });
            
            const data = await response.json();
            loadingOverlay.style.display = 'none';
            addMessage('bot', data.reply);
            await loadOrderSummary();
            
            document.getElementById('customerName').value = '';
            document.getElementById('customerEmail').value = '';
            document.getElementById('phoneNumber').value = '';
            document.getElementById('deliveryAddress').value = '';
            document.getElementById('loyaltyInfo').style.display = 'none';
        } catch (error) {
            loadingOverlay.style.display = 'none';
            addMessage('bot', '❌ Checkout failed. Please try again.');
            console.error('Checkout error:', error);
        }
    });
}

// ==========================================
// LOYALTY CHECK
// ==========================================

const customerEmail = document.getElementById('customerEmail');
if (customerEmail) {
    customerEmail.addEventListener('blur', async function() {
        const email = this.value;
        if (email) {
            try {
                const response = await fetch('/check_loyalty', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ email: email })
                });
                const data = await response.json();
                
                const loyaltyInfo = document.getElementById('loyaltyInfo');
                const loyaltyText = document.getElementById('loyaltyText');
                
                if (loyaltyInfo && loyaltyText) {
                    if (data.found) {
                        loyaltyInfo.style.display = 'block';
                        loyaltyText.innerHTML = `⭐ Welcome back ${data.name}! ⭐\n\n🏆 Tier: ${data.tier}\n📊 Points: ${data.points}\n📦 Orders: ${data.orders}\n💰 Spent: ${formatCurrency(data.spent)}`;
                        
                        const customerNameInput = document.getElementById('customerName');
                        if (data.name && customerNameInput && !customerNameInput.value) {
                            customerNameInput.value = data.name;
                        }
                    } else if (email) {
                        loyaltyInfo.style.display = 'block';
                        loyaltyText.innerHTML = `✨ New Customer! ✨\n\n🎁 You'll earn 1 loyalty point per order!\n⭐ 3 orders = Silver tier (5% off)\n⭐ 5 orders = Gold tier (10% off)\n⭐ 10 orders = Platinum tier (15% off)`;
                    }
                }
            } catch (error) {
                console.error('Error checking loyalty:', error);
            }
        }
    });
}

// ==========================================
// FEEDBACK FORM HANDLER
// ==========================================

const feedbackForm = document.getElementById('feedbackForm');
if (feedbackForm) {
    feedbackForm.addEventListener('submit', async function(e) {
        e.preventDefault();
        
        let rating = null;
        const ratingInputs = document.querySelectorAll('input[name="rating"]');
        for (let input of ratingInputs) {
            if (input.checked) {
                rating = parseInt(input.value);
                break;
            }
        }
        
        if (!rating) {
            alert('❌ Please select a rating');
            return;
        }
        
        const comment = document.getElementById('feedbackComment').value;
        loadingOverlay.style.display = 'flex';
        
        try {
            const response = await fetch('/feedback', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ rating: rating, comment: comment })
            });
            
            const data = await response.json();
            loadingOverlay.style.display = 'none';
            addMessage('bot', data.reply);
            closeFeedbackModal();
            
            ratingInputs.forEach(input => input.checked = false);
            const feedbackComment = document.getElementById('feedbackComment');
            if (feedbackComment) feedbackComment.value = '';
        } catch (error) {
            loadingOverlay.style.display = 'none';
            addMessage('bot', '❌ Failed to submit feedback. Please try again.');
            console.error('Feedback error:', error);
        }
    });
}

// ==========================================
// SUBMIT FEEDBACK FUNCTION
// ==========================================

async function submitFeedback() {
    let rating = null;
    const ratingInputs = document.querySelectorAll('input[name="rating"]');
    for (let input of ratingInputs) {
        if (input.checked) {
            rating = parseInt(input.value);
            break;
        }
    }
    
    if (!rating) {
        alert('❌ Please select a rating');
        return;
    }
    
    const comment = document.getElementById('feedbackComment').value;
    loadingOverlay.style.display = 'flex';
    
    try {
        const response = await fetch('/feedback', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ rating: rating, comment: comment })
        });
        
        const data = await response.json();
        loadingOverlay.style.display = 'none';
        addMessage('bot', data.reply);
        closeFeedbackModal();
        
        ratingInputs.forEach(input => input.checked = false);
        document.getElementById('feedbackComment').value = '';
    } catch (error) {
        loadingOverlay.style.display = 'none';
        addMessage('bot', '❌ Failed to submit feedback. Please try again.');
    }
}

// ==========================================
// EVENT LISTENERS & INITIALIZATION
// ==========================================

if (messageInput) {
    messageInput.addEventListener('keypress', function(e) {
        if (e.key === 'Enter') sendMessage();
    });
}

document.addEventListener('DOMContentLoaded', function() {
    console.log("DOM fully loaded");
    
    // Load sidebar state
    loadSidebarState();
    
    // Load cart
    loadOrderSummary();
    
    // Set welcome message
    setWelcomeMessage();
    
    // Initialize feedback form
    const feedbackForm = document.getElementById('feedbackForm');
    if (feedbackForm) {
        feedbackForm.addEventListener('submit', function(e) {
            e.preventDefault();
            submitFeedback();
        });
    }
    
    // Auto refresh cart every 5 seconds
    setInterval(loadOrderSummary, 5000);
});