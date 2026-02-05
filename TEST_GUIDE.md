# Mady Bot v7.0 - Quick Test Guide

## Test Cards (Provided):
```
4509351002999873|09|28|060
4512950200009420|09|26|154
4512950200444924|04|26|685
4512950200468394|06|26|595
4512950200478336|08|26|682
4512950200502267|10|26|340
4512950200515343|12|26|468
4512950200526175|01|27|648
4512950200535853|02|27|171
4512950200575610|05|27|188
```

## How to Start the Bot:

1. **Quick Start:**
   ```bash
   ./start_bot.sh
   ```

2. **Manual Start:**
   ```bash
   python3 main.py
   ```

## Test Commands in Telegram:

### 1. Start the bot:
```
/start
```

### 2. View available gateways:
```
/gateways
```

### 3. Check a test card through Stripe:
```
/check 4509351002999873|09|28|060 stripe_direct_auth
```

### 4. Check through Braintree:
```
/check 4512950200009420|09|26|154 braintree_direct_auth
```

### 5. Check through B3:
```
/check 4512950200444924|04|26|685 b3
```

### 6. Check through Shopify:
```
/check 4512950200468394|06|26|595 shopify_nano
```

## Available Gateway Codes (23 total):

### Stripe (7):
- stripe_direct_auth
- stripe_direct_charge
- stripe_api
- stripe_charge
- stripe_payment_intent
- stripe_multi_auth
- stripe_multi_charge

### Braintree (6):
- braintree_direct_auth
- braintree_direct_charge
- braintree_api
- braintree_auth
- braintree_multi_auth
- braintree_multi_charge

### Shopify (1):
- shopify_nano

### PayPal (2):
- paypal_charge
- paypal_donate

### Others (7):
- b3
- checkout_auth
- adyen_auth
- square_auth
- nmi_api
- aclu_charge
- habitat_charge

## Bot Status:

Check bot status:
```
/status
```

Get help:
```
/help
```

## Notes:

- All gateways use REAL API calls (no simulation)
- Bot token is configured in .env
- Logs are saved to logs/ directory
- Compact response format with BIN info, timing, and status
