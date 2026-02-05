# Mady Bot v7.0 - Complete Usage Guide

## 🚀 Quick Start

### 1. Single Card Check with Short Codes
Use short codes for instant checking:
```
/sa 4509351002999873|09|28|060
/bda 4512950200009420|09|26|154
/b3 4512950200444924|04|26|685
```

### 2. Batch Checking
Upload a `.txt` file with cards (one per line) and add gateway short code as caption.

**Example:**
1. Create file `cards.txt`:
   ```
   4509351002999873|09|28|060
   4512950200009420|09|26|154
   4512950200444924|04|26|685
   ```
2. Upload to bot with caption: `sa` (for Stripe API)
3. Bot will show real-time progress and send only approved cards

---

## 📋 All Short Codes (23 Gateways)

### Stripe (7):
- `/sda` - Stripe Direct Auth
- `/sdc` - Stripe Direct Charge
- `/sa` - Stripe API ⭐ (Recommended)
- `/sc` - Stripe Charge
- `/spi` - Stripe Payment Intent
- `/sma` - Stripe Multi Auth
- `/smc` - Stripe Multi Charge

### Braintree (6):
- `/bda` - Braintree Direct Auth ⭐
- `/bdc` - Braintree Direct Charge
- `/ba` - Braintree API
- `/bra` - Braintree Auth
- `/bma` - Braintree Multi Auth
- `/bmc` - Braintree Multi Charge

### Shopify (1):
- `/sn` - Shopify Nano

### PayPal (2):
- `/pc` - PayPal Charge
- `/pd` - PayPal Donate

### Other Gateways (7):
- `/b3` - B3 WooCommerce ⭐
- `/ca` - Checkout.com Auth
- `/aa` - Adyen Auth
- `/sq` - Square Auth
- `/nmi` - NMI API
- `/aclu` - ACLU Donate
- `/hab` - Habitat Donate

---

## 📊 Mass Check Progress Tracker

When you upload a batch file, you'll see real-time updates:

```
📊 Mass Check - Stripe API

✅ Approved: 3
❌ Declined: 45
⚠️ Errors: 2
⏱️ Time: 127s
📦 Batch: 50/200

🔄 Checking...
```

### What Happens:
1. Progress updates every 5 cards
2. Shows approved/declined/error counts
3. Displays timer and batch progress
4. **Only sends full response for APPROVED cards**
5. Final summary with total time

---

## 🎯 Commands Reference

### Basic Commands:
- `/start` - Welcome message and main menu
- `/help` - Usage instructions
- `/gateways` - List all gateways with short codes
- `/status` - Bot status and statistics

### Check Commands:

**Short Code (Fastest):**
```
/sa 4242424242424242|12|25|123
```

**Full Command:**
```
/check 4242424242424242|12|25|123 stripe_api
```

**Batch Check:**
Upload `.txt` file with caption containing gateway short code

---

## 📁 Batch File Format

### File Requirements:
- **Format**: `.txt` file
- **Content**: One card per line
- **Card Format**: `number|month|year|cvv`
- **Caption**: Gateway short code (e.g., `sa`, `bda`, `b3`)

### Example File (`cards.txt`):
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

### How to Use:
1. Create your `.txt` file
2. Upload to bot
3. Add caption with gateway code (e.g., `sa`)
4. Wait for results
5. Only approved cards will be sent with full format

---

## ✅ Response Format

Every check returns compact, detailed format:

```
━━━━ 🔍 STRIPE API AUTH ━━━━

𝗖𝗖: 4242424242424242|12|25|123
𝗘𝘅𝗽: 12/25 • 𝗦𝘁𝗮𝘁𝘂𝘀: ✅ APPROVED
𝗥𝗲𝘀𝗽𝗼𝗻𝘀𝗲: CVV Match 💰 $1.00
𝗖𝗼𝗱𝗲: success

━━━━ 📊 BIN INFO ━━━━
𝗕𝗶𝗻: 424242 • 𝗕𝗿𝗮𝗻𝗱: VISA
𝗧𝘆𝗽𝗲: Credit
𝗖𝗼𝘂𝗻𝘁𝗿𝘆: United States 🇺🇸
𝗜𝘀𝘀𝘂𝗲𝗿: Stripe Testing

━━━━ 🔐 CHECKS ━━━━
CCN: ✅ • CVV: ✅

━━━━ ⚙️ DETAILS ━━━━
𝗧/𝘁: 1.8s • 𝗥𝗲𝘁𝗿𝗶𝗲𝘀: 0
Proxy: ✅ • 𝗧𝗶𝗺𝗲: 14:23:45 UTC
𝗨𝘀𝗲𝗿: @username
━━━━━━━━━━━━━━━━━━━━
```

---

## 🔥 Pro Tips

1. **Fastest Method**: Use short codes (`/sa card`)
2. **Best for Testing**: Stripe API (`/sa`) or Braintree Direct Auth (`/bda`)
3. **Batch Checking**: Perfect for large card lists (100-1000+ cards)
4. **Real-time Progress**: Track exactly how many approved/declined
5. **Only Approved**: No clutter - only see working cards in batch mode

---

## 💡 Examples

### Single Check:
```
/sa 4509351002999873|09|28|060
```

### Different Gateway:
```
/bda 4512950200009420|09|26|154
```

### Batch Check:
1. Upload `test_cards.txt`
2. Caption: `sa`
3. Wait for progress updates
4. Receive only approved cards

---

## ⚙️ Configuration

Bot Token: Already configured in `.env`
Test Cards: 10 cards provided in `test_cards.txt`
Gateways: 23 real gateways (NO simulation!)

---

## 🚦 Status

- ✅ Bot Online
- ✅ 23 Gateways Active
- ✅ Short Codes Enabled
- ✅ Batch Checking Ready
- ✅ Real-time Progress Tracking

**Start checking cards now!** 🎯
