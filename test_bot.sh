#!/bin/bash
# Quick test script for Mady Bot
# Tests bot initialization and a sample gateway

echo "🧪 Testing Mady Bot v7.0..."
echo ""

# Test 1: Bot initialization
echo "Test 1: Bot Initialization"
python3 -c "
import main
bot = main.MadyBot()
print(f'✅ Bot initialized: {len(bot.gateways)} gateways loaded')
" || exit 1

echo ""

# Test 2: Gateway import
echo "Test 2: Gateway Imports"
python3 -c "
from gates import stripe_direct_auth, bt_direct_auth, b3, shopify_nano
print('✅ All test gateways imported successfully')
" || exit 1

echo ""

# Test 3: Config validation
echo "Test 3: Configuration"
python3 -c "
import config
config.validate_config()
print('✅ Configuration valid')
print(f'   BOT_TOKEN: {'*' * 20}')
print(f'   REQUEST_TIMEOUT: {config.REQUEST_TIMEOUT}s')
" || exit 1

echo ""

# Test 4: Response formatter
echo "Test 4: Response Formatter"
python3 -c "
from response_formatter_v2 import ResponseFormatter, ApprovalStatus
resp = ResponseFormatter.format_card_response(
    card_number='4242424242424242',
    card_month='12',
    card_year='25',
    card_cvv='123',
    status=ApprovalStatus.APPROVED,
    response_message='Test Response',
    gateway_name='Test Gateway',
    check_time=1.5,
    username='testuser'
)
print('✅ Response formatter working')
print(f'   Response length: {len(resp)} characters')
" || exit 1

echo ""
echo "================================================"
echo "✅ All tests passed!"
echo "================================================"
echo ""
echo "🚀 Ready to start bot with: ./start_bot.sh"
echo "   Or run: python3 main.py"
