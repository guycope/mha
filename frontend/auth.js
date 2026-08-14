/**
 * Auth utility functions for frontend pages.
 * Include this script in any page that requires authentication.
 */

// Check if user is authenticated
function isAuthenticated() {
    return !!localStorage.getItem('auth_token');
}

// Get the auth token
function getAuthToken() {
    return localStorage.getItem('auth_token');
}

// Get the current user
function getCurrentUser() {
    const userStr = localStorage.getItem('user');
    return userStr ? JSON.parse(userStr) : null;
}

// Logout
function logout() {
    localStorage.removeItem('auth_token');
    localStorage.removeItem('user');
    window.location.href = '/login';
}

// Redirect to login if not authenticated
function requireAuth() {
    if (!isAuthenticated()) {
        window.location.href = '/login';
        return false;
    }
    return true;
}

// Fetch wrapper that includes auth token
async function authFetch(url, options = {}) {
    const token = getAuthToken();
    if (!token) {
        window.location.href = '/login';
        return null;
    }
    
    options.headers = options.headers || {};
    options.headers['Authorization'] = `Bearer ${token}`;
    
    const response = await fetch(url, options);
    
    // If 401, token is invalid/expired
    if (response.status === 401) {
        logout();
        return null;
    }
    
    return response;
}

// Render user profile dropdown in header
function renderUserDropdown(containerId) {
    const container = document.getElementById(containerId);
    if (!container) return;
    
    const user = getCurrentUser();
    if (!user) {
        container.innerHTML = '<a href="/login" class="text-gray-400 hover:text-white text-sm">Login</a>';
        return;
    }
    
    const tierLabels = {
        'free_basic': 'Free',
        'free_premium': 'Free+',
        'paid_tier1': 'Tier 1',
        'paid_tier2': 'Tier 2',
        'paid_tier3': 'Tier 3'
    };
    
    container.innerHTML = `
        <div class="relative">
            <button onclick="toggleUserMenu()" class="flex items-center gap-2 text-gray-300 hover:text-white">
                <span class="text-sm">${user.username}</span>
                <span class="text-xs px-2 py-0.5 rounded-full bg-gray-700">${tierLabels[user.tier] || user.tier}</span>
                <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M19 9l-7 7-7-7"></path>
                </svg>
            </button>
            <div id="user-menu" class="hidden absolute right-0 mt-2 w-48 bg-gray-800 rounded-lg shadow-xl border border-gray-700 py-1 z-50">
                <div class="px-4 py-2 border-b border-gray-700">
                    <div class="text-sm font-medium">${user.username}</div>
                    <div class="text-xs text-gray-400">${user.email}</div>
                    <div class="text-xs text-yellow-400 mt-1">${tierLabels[user.tier] || user.tier}</div>
                </div>
                <a href="/profile" class="block px-4 py-2 text-sm text-gray-300 hover:bg-gray-700">Profile</a>
                ${user.role === 'admin' ? '<a href="/admin" class="block px-4 py-2 text-sm text-gray-300 hover:bg-gray-700">Admin Panel</a>' : ''}
                ${user.role === 'admin' ? '<a href="/models" class="block px-4 py-2 text-sm text-gray-300 hover:bg-gray-700">🤖 Manage Models</a>' : ''}
                <button onclick="logout()" class="w-full text-left px-4 py-2 text-sm text-red-400 hover:bg-gray-700">Logout</button>
            </div>
        </div>
    `;
}

function toggleUserMenu() {
    document.getElementById('user-menu').classList.toggle('hidden');
}

// Close dropdown when clicking outside
document.addEventListener('click', (e) => {
    const menu = document.getElementById('user-menu');
    if (menu && !e.target.closest('.relative')) {
        menu.classList.add('hidden');
    }
});

// Tier limits configuration (mirrors backend)
const TIER_LIMITS = {
    'free_basic': { max_chatbots: 1, max_characters: 2, max_scenarios: 1, max_messages_per_day: 100 },
    'free_premium': { max_chatbots: 2, max_characters: 5, max_scenarios: 3, max_messages_per_day: 500 },
    'paid_tier1': { max_chatbots: 5, max_characters: 20, max_scenarios: 10, max_messages_per_day: -1 },
    'paid_tier2': { max_chatbots: 10, max_characters: 50, max_scenarios: 25, max_messages_per_day: -1 },
    'paid_tier3': { max_chatbots: -1, max_characters: -1, max_scenarios: -1, max_messages_per_day: -1 },
};

// Get tier limits for current user
function getTierLimits() {
    const user = getCurrentUser();
    if (!user) return TIER_LIMITS['free_basic'];
    return TIER_LIMITS[user.tier] || TIER_LIMITS['free_basic'];
}

// Check if user can create more of a resource
function canCreate(resourceType) {
    const limits = getTierLimits();
    const key = `max_${resourceType}s`;
    const max = limits[key];
    if (max === -1) return true; // unlimited
    // We'd need to check actual count, but for now just return true
    // The backend will enforce the actual limit
    return true;
}

// Show tier limit warning
function showTierLimitWarning(resourceType) {
    const user = getCurrentUser();
    const limits = getTierLimits();
    const key = `max_${resourceType}s`;
    const max = limits[key];
    const tierLabels = {
        'free_basic': 'Free Basic',
        'free_premium': 'Free Premium',
        'paid_tier1': 'Paid Tier 1',
        'paid_tier2': 'Paid Tier 2',
        'paid_tier3': 'Paid Tier 3'
    };
    
    if (max === -1) return; // unlimited, no warning
    
    alert(`You've reached your ${tierLabels[user.tier]} limit of ${max} ${resourceType}(s). Upgrade your tier for more!`);
}
