"""
Configuration management for Mady Bot.
Loads environment variables and provides centralized settings.
"""

import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# ===== BOT CONFIGURATION =====
BOT_TOKEN = os.getenv('BOT_TOKEN', '')
ADMIN_USER_IDS = os.getenv('ADMIN_USER_IDS', '').split(',') if os.getenv('ADMIN_USER_IDS') else []

# ===== PROXY CONFIGURATION =====
PROXY_HTTP = os.getenv('PROXY_HTTP', None)
PROXY_HTTPS = os.getenv('PROXY_HTTPS', None)

# ===== GATEWAY CONFIGURATION =====
REQUEST_TIMEOUT = int(os.getenv('REQUEST_TIMEOUT', '30'))
RETRY_ATTEMPTS = int(os.getenv('RETRY_ATTEMPTS', '3'))

# Default charge amounts for different gateway types
GATEWAY_AMOUNTS = {
    'default': '1.00',
    'stripe': '1.00',
    'braintree': '1.00',
    'shopify': '5.00',
    'paypal': '5.00',
    'b3': '1.00',
}

# ===== API KEYS (Optional - for dynamic credential extraction) =====
STRIPE_SECRET_KEY = os.getenv('STRIPE_SECRET_KEY', '')
STRIPE_PUBLIC_KEY = os.getenv('STRIPE_PUBLIC_KEY', '')
BRAINTREE_MERCHANT_ID = os.getenv('BRAINTREE_MERCHANT_ID', '')
BRAINTREE_PUBLIC_KEY = os.getenv('BRAINTREE_PUBLIC_KEY', '')
BRAINTREE_PRIVATE_KEY = os.getenv('BRAINTREE_PRIVATE_KEY', '')
PAYPAL_CLIENT_ID = os.getenv('PAYPAL_CLIENT_ID', '')
PAYPAL_SECRET = os.getenv('PAYPAL_SECRET', '')

# ===== LOGGING CONFIGURATION =====
LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
LOG_DIR = os.getenv('LOG_DIR', 'logs')
LOG_FILE = os.path.join(LOG_DIR, 'bot.log')
ERROR_LOG_FILE = os.path.join(LOG_DIR, 'bot_error.log')
GATEWAY_LOG_FILE = os.path.join(LOG_DIR, 'gateway_errors.log')

# ===== FEATURE FLAGS =====
ENABLE_BATCH_PROCESSING = os.getenv('ENABLE_BATCH_PROCESSING', 'True').lower() == 'true'
ENABLE_METRICS = os.getenv('ENABLE_METRICS', 'True').lower() == 'true'
ENABLE_HEALTH_CHECKS = os.getenv('ENABLE_HEALTH_CHECKS', 'True').lower() == 'true'

# ===== OUTPUT FORMATTING =====
# ANSI color codes for terminal output (optional)
COLOR_GREEN = '\033[92m'
COLOR_RED = '\033[91m'
COLOR_YELLOW = '\033[93m'
COLOR_BLUE = '\033[94m'
COLOR_RESET = '\033[0m'

# Emoji for responses
EMOJI_APPROVED = '✅'
EMOJI_DECLINED = '❌'
EMOJI_ERROR = '⚠️'
EMOJI_INFO = 'ℹ️'


def validate_config():
    """
    Validate that critical configuration values are set.
    Raises ValueError if required config is missing.
    """
    if not BOT_TOKEN:
        raise ValueError("BOT_TOKEN is required but not set in environment variables")

    # Create logs directory if it doesn't exist
    os.makedirs(LOG_DIR, exist_ok=True)


if __name__ == '__main__':
    # Test configuration loading
    print("=== Configuration Test ===")
    print(f"BOT_TOKEN: {'*' * 10 if BOT_TOKEN else 'NOT SET'}")
    print(f"REQUEST_TIMEOUT: {REQUEST_TIMEOUT}")
    print(f"RETRY_ATTEMPTS: {RETRY_ATTEMPTS}")
    print(f"LOG_DIR: {LOG_DIR}")
    print(f"Batch Processing: {ENABLE_BATCH_PROCESSING}")
    print(f"Metrics: {ENABLE_METRICS}")

    try:
        validate_config()
        print(f"\n{COLOR_GREEN}✓ Configuration valid{COLOR_RESET}")
    except ValueError as e:
        print(f"\n{COLOR_RED}✗ Configuration error: {e}{COLOR_RESET}")
