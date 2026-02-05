"""
Shared HTTP utility functions for all gateway modules.
Provides standardized request handling, proxy parsing, and session management.
"""

import requests
import urllib3
from typing import Optional, Dict, Any
import random

# Disable SSL warnings for testing environments
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Global timeout and retry constants
REQUEST_TIMEOUT = 30
RETRY_ATTEMPTS = 3

# Common user agents for rotation
USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.2 Safari/605.1.15',
]


def http_request(method: str, url: str, session: Optional[requests.Session] = None,
                **kwargs) -> requests.Response:
    """
    Standardized HTTP request with timeout and SSL handling.

    Args:
        method: HTTP method (GET, POST, etc.)
        url: Target URL
        session: Optional requests Session object
        **kwargs: Additional arguments passed to requests

    Returns:
        requests.Response object
    """
    kwargs.setdefault('timeout', REQUEST_TIMEOUT)
    kwargs.setdefault('verify', False)

    # Add random user agent if headers not provided
    if 'headers' not in kwargs:
        kwargs['headers'] = {}
    if 'User-Agent' not in kwargs['headers']:
        kwargs['headers']['User-Agent'] = random.choice(USER_AGENTS)

    if session:
        return session.request(method, url, **kwargs)
    return requests.request(method, url, **kwargs)


def parse_proxy(proxy_str: Optional[str]) -> Optional[Dict[str, str]]:
    """
    Parse proxy string into requests-compatible dict.

    Supports formats:
    - IP:PORT -> {"http": "http://IP:PORT", "https": "http://IP:PORT"}
    - IP:PORT:USER:PASS -> {"http": "http://USER:PASS@IP:PORT", "https": "http://USER:PASS@IP:PORT"}
    - Full URL format -> {"http": "...", "https": "..."}

    Args:
        proxy_str: Proxy string in supported format

    Returns:
        Dict with http/https proxy URLs or None
    """
    if not proxy_str:
        return None

    # If already a full proxy URL
    if proxy_str.startswith('http://') or proxy_str.startswith('https://'):
        return {
            'http': proxy_str,
            'https': proxy_str
        }

    parts = proxy_str.split(':')

    if len(parts) == 2:
        # IP:PORT format
        ip, port = parts
        proxy_url = f"http://{ip}:{port}"
    elif len(parts) == 4:
        # IP:PORT:USER:PASS format
        ip, port, user, password = parts
        proxy_url = f"http://{user}:{password}@{ip}:{port}"
    else:
        # Invalid format
        return None

    return {
        'http': proxy_url,
        'https': proxy_url
    }


def get_random_headers(include_referer: bool = False) -> Dict[str, str]:
    """
    Generate random browser headers for stealth.

    Args:
        include_referer: Whether to include a referer header

    Returns:
        Dict of HTTP headers
    """
    headers = {
        'User-Agent': random.choice(USER_AGENTS),
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
        'Accept-Language': 'en-US,en;q=0.5',
        'Accept-Encoding': 'gzip, deflate, br',
        'Connection': 'keep-alive',
        'Upgrade-Insecure-Requests': '1',
        'Sec-Fetch-Dest': 'document',
        'Sec-Fetch-Mode': 'navigate',
        'Sec-Fetch-Site': 'none',
    }

    if include_referer:
        headers['Referer'] = 'https://www.google.com/'

    return headers


def create_session(proxy: Optional[str] = None) -> requests.Session:
    """
    Create a requests Session with standardized settings.

    Args:
        proxy: Optional proxy string

    Returns:
        Configured requests.Session object
    """
    session = requests.Session()
    session.verify = False
    session.headers.update(get_random_headers())

    if proxy:
        proxy_dict = parse_proxy(proxy)
        if proxy_dict:
            session.proxies.update(proxy_dict)

    return session
