// ==========================================
// ADMIN LOGIN PAGE JAVASCRIPT
// ==========================================

const loginForm = document.getElementById('loginForm');
const passwordInput = document.getElementById('password');
const loginBtn = document.getElementById('loginBtn');
const errorMessage = document.getElementById('errorMessage');

// Check if already logged in
async function checkExistingSession() {
    try {
        const response = await fetch('/admin/api/stats');
        if (response.status === 200) {
            // Already logged in, redirect to dashboard
            window.location.href = '/admin/dashboard';
        }
    } catch(e) {
        // Not logged in, stay on login page
        console.log('Not authenticated');
    }
}

// Handle login form submission
loginForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    
    const password = passwordInput.value.trim();
    
    if (!password) {
        showError('Please enter the admin password');
        return;
    }
    
    // Show loading state
    loginBtn.classList.add('loading');
    loginBtn.innerHTML = '<i class="fas fa-spinner"></i><span>Logging in...</span>';
    hideError();
    
    try {
        const response = await fetch('/admin/login', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ password: password })
        });
        
        const data = await response.json();
        
        if (data.success) {
            // Login successful - redirect to dashboard
            window.location.href = '/admin/dashboard';
        } else {
            // Login failed
            showError('Invalid password! Default password: bakery123');
            loginBtn.classList.remove('loading');
            loginBtn.innerHTML = '<i class="fas fa-sign-in-alt"></i><span>Login to Dashboard</span>';
            passwordInput.value = '';
            passwordInput.focus();
        }
    } catch(error) {
        console.error('Login error:', error);
        showError('Network error. Please try again.');
        loginBtn.classList.remove('loading');
        loginBtn.innerHTML = '<i class="fas fa-sign-in-alt"></i><span>Login to Dashboard</span>';
    }
});

function showError(message) {
    errorMessage.style.display = 'flex';
    errorMessage.querySelector('span').textContent = message;
}

function hideError() {
    errorMessage.style.display = 'none';
}

// Allow Enter key to submit
passwordInput.addEventListener('keypress', (e) => {
    if (e.key === 'Enter') {
        loginForm.dispatchEvent(new Event('submit'));
    }
});

// Check existing session on page load
checkExistingSession();