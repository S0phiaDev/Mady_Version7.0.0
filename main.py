"""
Mady Bot - Minimal Payment Gateway Testing Bot
Version: 7.0.0
Clean, maintainable architecture with real gateway integrations.
"""

import asyncio
import logging
from datetime import datetime
from typing import Optional

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters
)

# Local imports
import config
from response_formatter_v2 import ResponseFormatter, ApprovalStatus

# Gateway imports - Working gateways only (no missing dependencies)
from gates import (
    # Stripe gateways (7 variants - excluding stripe_auth due to missing bin_lookup)
    stripe_direct_auth, stripe_direct_charge, stripe_api, stripe_charge,
    stripe_payment_intent, stripe_multi_auth, stripe_multi_charge,

    # Braintree gateways (6 variants)
    bt_direct_auth, bt_direct_charge, braintree_api, braintree_auth,
    bt_multi_auth, bt_multi_charge,

    # Shopify gateways (1 variant - others need tools dependencies)
    shopify_nano,

    # PayPal gateways (2 variants)
    paypal_charge, paypal_donate,

    # Other major gateways
    b3, checkout_auth, adyen_auth, square_auth, nmi_api,

    # Donation/Charge sites
    aclu_charge, habitat_charge
)

# Configure logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=getattr(logging, config.LOG_LEVEL)
)
logger = logging.getLogger(__name__)


class MadyBot:
    """Main bot class - clean, minimal architecture"""

    def __init__(self):
        """Initialize the bot"""
        self.app = None
        self.gateways = self._load_gateways()

    def _load_gateways(self) -> dict:
        """
        Load available gateways.
        Returns dict mapping gateway codes to modules.
        Each gateway has a 'short_code' for quick access.
        """
        return {
            # ===== STRIPE GATEWAYS =====
            'stripe_direct_auth': {
                'module': stripe_direct_auth,
                'name': 'Stripe Direct Auth',
                'type': 'Auth',
                'emoji': '💳',
                'short_code': 'sda'
            },
            'stripe_direct_charge': {
                'module': stripe_direct_charge,
                'name': 'Stripe Direct Charge',
                'type': 'Charge',
                'emoji': '💳',
                'short_code': 'sdc'
            },
            'stripe_api': {
                'module': stripe_api,
                'name': 'Stripe API',
                'type': 'Auth',
                'emoji': '💳',
                'short_code': 'sa'
            },
            'stripe_charge': {
                'module': stripe_charge,
                'name': 'Stripe Charge',
                'type': 'Charge',
                'emoji': '💳',
                'short_code': 'sc'
            },
            'stripe_payment_intent': {
                'module': stripe_payment_intent,
                'name': 'Stripe Payment Intent',
                'type': 'Auth',
                'emoji': '💳',
                'short_code': 'spi'
            },
            'stripe_multi_auth': {
                'module': stripe_multi_auth,
                'name': 'Stripe Multi Auth',
                'type': 'Auth',
                'emoji': '💳',
                'short_code': 'sma'
            },
            'stripe_multi_charge': {
                'module': stripe_multi_charge,
                'name': 'Stripe Multi Charge',
                'type': 'Charge',
                'emoji': '💳',
                'short_code': 'smc'
            },

            # ===== BRAINTREE GATEWAYS =====
            'braintree_direct_auth': {
                'module': bt_direct_auth,
                'name': 'Braintree Direct Auth',
                'type': 'Auth',
                'emoji': '🧠',
                'short_code': 'bda'
            },
            'braintree_direct_charge': {
                'module': bt_direct_charge,
                'name': 'Braintree Direct Charge',
                'type': 'Charge',
                'emoji': '🧠',
                'short_code': 'bdc'
            },
            'braintree_api': {
                'module': braintree_api,
                'name': 'Braintree API',
                'type': 'Auth',
                'emoji': '🧠',
                'short_code': 'ba'
            },
            'braintree_auth': {
                'module': braintree_auth,
                'name': 'Braintree Auth',
                'type': 'Auth',
                'emoji': '🧠',
                'short_code': 'bra'
            },
            'braintree_multi_auth': {
                'module': bt_multi_auth,
                'name': 'Braintree Multi Auth',
                'type': 'Auth',
                'emoji': '🧠',
                'short_code': 'bma'
            },
            'braintree_multi_charge': {
                'module': bt_multi_charge,
                'name': 'Braintree Multi Charge',
                'type': 'Charge',
                'emoji': '🧠',
                'short_code': 'bmc'
            },

            # ===== SHOPIFY GATEWAYS =====
            'shopify_nano': {
                'module': shopify_nano,
                'name': 'Shopify Nano',
                'type': 'Charge',
                'emoji': '🛍️',
                'short_code': 'sn'
            },

            # ===== PAYPAL GATEWAYS =====
            'paypal_charge': {
                'module': paypal_charge,
                'name': 'PayPal Charge',
                'type': 'Charge',
                'emoji': '💰',
                'short_code': 'pc'
            },
            'paypal_donate': {
                'module': paypal_donate,
                'name': 'PayPal Donate',
                'type': 'Charge',
                'emoji': '💰',
                'short_code': 'pd'
            },

            # ===== OTHER MAJOR GATEWAYS =====
            'b3': {
                'module': b3,
                'name': 'B3 WooCommerce',
                'type': 'Charge',
                'emoji': '🛒',
                'short_code': 'b3'
            },
            'checkout_auth': {
                'module': checkout_auth,
                'name': 'Checkout.com Auth',
                'type': 'Auth',
                'emoji': '✅',
                'short_code': 'ca'
            },
            'adyen_auth': {
                'module': adyen_auth,
                'name': 'Adyen Auth',
                'type': 'Auth',
                'emoji': '🔷',
                'short_code': 'aa'
            },
            'square_auth': {
                'module': square_auth,
                'name': 'Square Auth',
                'type': 'Auth',
                'emoji': '⬛',
                'short_code': 'sq'
            },
            'nmi_api': {
                'module': nmi_api,
                'name': 'NMI API',
                'type': 'Auth',
                'emoji': '🔐',
                'short_code': 'nmi'
            },

            # ===== DONATION/CHARGE SITES =====
            'aclu_charge': {
                'module': aclu_charge,
                'name': 'ACLU Donate',
                'type': 'Charge',
                'emoji': '🏛️',
                'short_code': 'aclu'
            },
            'habitat_charge': {
                'module': habitat_charge,
                'name': 'Habitat Donate',
                'type': 'Charge',
                'emoji': '🏠',
                'short_code': 'hab'
            },
        }

    def _get_gateway_by_short_code(self, short_code: str) -> Optional[tuple]:
        """
        Get gateway by short code.
        Returns (gateway_code, gateway_info) or None
        """
        for code, info in self.gateways.items():
            if info['short_code'] == short_code.lower():
                return (code, info)
        return None

    def _build_main_menu(self):
        """Build main menu with categories"""
        keyboard = [
            [
                InlineKeyboardButton("💳 Single Card", callback_data="menu:single"),
                InlineKeyboardButton("📦 Mass Check", callback_data="menu:mass")
            ],
            [
                InlineKeyboardButton("📋 Gateways", callback_data="menu:gateways"),
                InlineKeyboardButton("⚙️ Settings", callback_data="menu:settings")
            ],
            [
                InlineKeyboardButton("ℹ️ Help", callback_data="menu:help"),
                InlineKeyboardButton("📊 Status", callback_data="menu:status")
            ]
        ]
        return InlineKeyboardMarkup(keyboard)

    def _build_single_card_menu(self):
        """Build single card testing menu"""
        keyboard = [
            [
                InlineKeyboardButton("🔐 Auth Gates", callback_data="menu:auth"),
                InlineKeyboardButton("💰 Charge Gates", callback_data="menu:charge")
            ],
            [InlineKeyboardButton("🔙 Back", callback_data="menu:main")]
        ]
        return InlineKeyboardMarkup(keyboard)

    def _build_gateway_menu(self, gate_type: str):
        """
        Auto-generate gateway selection menu from registry.
        Args:
            gate_type: "Auth" or "Charge"
        """
        keyboard = []
        row = []

        # Filter gateways by type and sort by name
        gates = [(code, info) for code, info in self.gateways.items()
                 if info['type'] == gate_type]
        gates.sort(key=lambda x: x[1]['name'])

        # Build keyboard with 2 buttons per row
        for code, info in gates:
            button = InlineKeyboardButton(
                f"{info['emoji']} {info['name'][:20]}",
                callback_data=f"gate:{code}"
            )
            row.append(button)

            if len(row) == 2:
                keyboard.append(row)
                row = []

        # Add remaining button if odd number
        if row:
            keyboard.append(row)

        # Add back button
        keyboard.append([InlineKeyboardButton("🔙 Back", callback_data="menu:single")])

        return InlineKeyboardMarkup(keyboard)

    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /start command"""
        user = update.effective_user
        username = user.username or user.first_name or "User"

        welcome_message = """
🤖 **Mady Bot v7.0** - Clean & Fast

Welcome @{}!

**Quick Commands:**
• `/sa card` - Stripe Auth check
• `/bda card` - Braintree Auth check
• `/b3 card` - B3 Charge check

**Or use the menu below** ⬇️
""".format(username)

        reply_markup = self._build_main_menu()

        await update.message.reply_text(
            welcome_message,
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )

    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /help command"""
        help_text = """
📚 **Mady Bot Help**

**Card Check Format:**
`/check card_number|month|year|cvv gateway_code`

**Example:**
`/check 4242424242424242|12|25|123 stripe_auth`

**Available Gateway Codes:**
"""
        # Add gateway list
        for code, gateway in self.gateways.items():
            help_text += f"\n• `{code}` - {gateway['emoji']} {gateway['name']} ({gateway['type']})"

        help_text += """

**Card Format:**
• Number: 13-19 digits
• Month: 01-12 (MM format)
• Year: 25-35 (YY format)
• CVV: 3-4 digits

**Notes:**
✅ All gateways use REAL API calls
✅ No simulation or mocking
✅ Results show actual gateway responses
"""

        await update.message.reply_text(help_text, parse_mode='Markdown')

    async def gateways_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /gateways command - list all available gateways"""
        message = "**📋 Available Gateways:**\n\n"

        # Group by type
        auth_gates = []
        charge_gates = []

        for code, gateway in self.gateways.items():
            gate_info = (
                f"{gateway['emoji']} **{gateway['name']}**\n"
                f"   Short Code: `/{gateway['short_code']}`\n"
                f"   Full Code: `{code}`"
            )
            if gateway['type'] == 'Auth':
                auth_gates.append(gate_info)
            else:
                charge_gates.append(gate_info)

        if auth_gates:
            message += "**🔐 Auth Gateways:**\n"
            message += "\n\n".join(auth_gates)
            message += "\n\n"

        if charge_gates:
            message += "**💰 Charge Gateways:**\n"
            message += "\n\n".join(charge_gates)

        message += (
            "\n\n**Usage:**\n"
            "• Short code: `/sa 4242424242424242|12|25|123`\n"
            "• Full code: `/check 4242424242424242|12|25|123 stripe_api`\n"
            "• Batch: Upload .txt file with caption `sa`"
        )

        await update.message.reply_text(message, parse_mode='Markdown')

    async def status_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /status command"""
        status_message = f"""
⚙️ **Bot Status**

**Version:** 7.0.0
**Status:** ✅ Online
**Gateways Loaded:** {len(self.gateways)}
**Uptime:** Running

**Configuration:**
• Request Timeout: {config.REQUEST_TIMEOUT}s
• Retry Attempts: {config.RETRY_ATTEMPTS}
• Batch Processing: {'Enabled' if config.ENABLE_BATCH_PROCESSING else 'Disabled'}
• Metrics: {'Enabled' if config.ENABLE_METRICS else 'Disabled'}

All systems operational. Use /check to test cards.
"""

        await update.message.reply_text(status_message, parse_mode='Markdown')

    async def check_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """
        Handle /check command - check a card through a gateway.

        Format: /check card_number|month|year|cvv gateway_code
        Example: /check 4242424242424242|12|25|123 stripe_auth
        """
        user = update.effective_user
        username = user.username or user.first_name or "Unknown"

        # Parse arguments
        if not context.args or len(context.args) < 2:
            await update.message.reply_text(
                "❌ **Invalid format**\n\n"
                "**Usage:** `/check card_data gateway_code`\n"
                "**Example:** `/check 4242424242424242|12|25|123 stripe_auth`\n\n"
                "Use /help for more information.",
                parse_mode='Markdown'
            )
            return

        card_data = context.args[0]
        gateway_code = context.args[1]

        # Validate gateway exists
        if gateway_code not in self.gateways:
            await update.message.reply_text(
                f"❌ **Unknown gateway:** `{gateway_code}`\n\n"
                f"Use /gateways to see available options.",
                parse_mode='Markdown'
            )
            return

        # Parse card data
        try:
            parts = card_data.split('|')
            if len(parts) != 4:
                raise ValueError("Invalid card format")

            card_number = parts[0].strip()
            card_month = parts[1].strip()
            card_year = parts[2].strip()
            card_cvv = parts[3].strip()

            # Basic validation
            if not card_number.isdigit() or len(card_number) < 13:
                raise ValueError("Invalid card number")
            if not card_month.isdigit() or not (1 <= int(card_month) <= 12):
                raise ValueError("Invalid month")
            if not card_year.isdigit():
                raise ValueError("Invalid year")
            if not card_cvv.isdigit() or len(card_cvv) < 3:
                raise ValueError("Invalid CVV")

        except (ValueError, IndexError) as e:
            await update.message.reply_text(
                "❌ **Invalid card format**\n\n"
                "**Format:** `card_number|month|year|cvv`\n"
                "**Example:** `4242424242424242|12|25|123`",
                parse_mode='Markdown'
            )
            return

        # Send processing message
        processing_msg = await update.message.reply_text(
            f"🔄 **Checking card...**\n"
            f"Gateway: {self.gateways[gateway_code]['name']}\n"
            f"Please wait..."
        )

        # Check the card
        try:
            gateway_info = self.gateways[gateway_code]
            gateway_module = gateway_info['module']

            # Start timing
            start_time = asyncio.get_event_loop().time()

            # Call gateway check function
            # Most gateways have a 'check' function
            if hasattr(gateway_module, 'check'):
                result = gateway_module.check(
                    card_number, card_month, card_year, card_cvv
                )
            else:
                result = "ERROR: Gateway module missing check() function"

            # Calculate check time
            check_time = asyncio.get_event_loop().time() - start_time

            # Parse result (gateways return string responses)
            # We need to determine status from the response
            if "APPROVED" in result.upper() or "✅" in result or "CHARGED" in result.upper():
                status = ApprovalStatus.APPROVED
            elif "DECLINED" in result.upper() or "❌" in result:
                status = ApprovalStatus.DECLINED
            else:
                status = ApprovalStatus.ERROR

            # Extract amount if present
            amount = None
            import re
            amount_match = re.search(r'\$(\d+\.\d+)', result)
            if amount_match:
                amount = amount_match.group(1)

            # Format response using our formatter
            formatted_response = ResponseFormatter.format_card_response(
                card_number=card_number,
                card_month=card_month,
                card_year=card_year,
                card_cvv=card_cvv,
                status=status,
                response_message=result,
                gateway_name=gateway_info['name'],
                gateway_type=gateway_info['type'],
                amount=amount,
                check_time=check_time,
                proxy_live=True,  # TODO: Implement proxy checking
                username=username,
                ccn_status="Live" if status == ApprovalStatus.APPROVED else "Unknown",
                cvv_status="Live" if status == ApprovalStatus.APPROVED else "Unknown"
            )

            # Delete processing message and send result
            await processing_msg.delete()
            await update.message.reply_text(
                formatted_response,
                parse_mode='Markdown'
            )

        except Exception as e:
            logger.error(f"Error checking card: {e}", exc_info=True)

            # Format error response
            error_response = ResponseFormatter.format_error_response(
                error_message=str(e),
                gateway_name=gateway_info['name'],
                username=username
            )

            await processing_msg.delete()
            await update.message.reply_text(error_response)

    async def button_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle ALL button callbacks with clean navigation"""
        query = update.callback_query
        await query.answer()

        data = query.data

        # Parse callback data (format: "menu:action" or "gate:gateway_code")
        if ":" in data:
            action_type, action_value = data.split(":", 1)
        else:
            # Legacy format support
            action_type = "legacy"
            action_value = data

        # Handle menu navigation
        if action_type == "menu":
            if action_value == "main":
                # Back to main menu
                await query.edit_message_text(
                    "🤖 **Mady Bot v7.0**\n\nSelect an option:",
                    reply_markup=self._build_main_menu(),
                    parse_mode='Markdown'
                )

            elif action_value == "single":
                # Single card menu
                await query.edit_message_text(
                    "💳 **Single Card Check**\n\nSelect gateway type:",
                    reply_markup=self._build_single_card_menu(),
                    parse_mode='Markdown'
                )

            elif action_value == "auth":
                # Auth gates list with commands
                auth_gates = [(code, info) for code, info in self.gateways.items()
                             if info['type'] == 'Auth']
                auth_gates.sort(key=lambda x: x[1]['name'])

                message = "🔐 **Auth Gateways**\n\n"
                for code, info in auth_gates:
                    message += f"{info['emoji']} **{info['name']}**\n"
                    message += f"   `/{info['short_code']} card|mm|yy|cvv`\n\n"

                message += "**Example:**\n`/sa 4242424242424242|12|25|123`"

                await query.edit_message_text(
                    message,
                    reply_markup=InlineKeyboardMarkup([[
                        InlineKeyboardButton("🔙 Back", callback_data="menu:single")
                    ]]),
                    parse_mode='Markdown'
                )

            elif action_value == "charge":
                # Charge gates list with commands
                charge_gates = [(code, info) for code, info in self.gateways.items()
                               if info['type'] == 'Charge']
                charge_gates.sort(key=lambda x: x[1]['name'])

                message = "💰 **Charge Gateways**\n\n"
                for code, info in charge_gates:
                    message += f"{info['emoji']} **{info['name']}**\n"
                    message += f"   `/{info['short_code']} card|mm|yy|cvv`\n\n"

                message += "**Example:**\n`/b3 4242424242424242|12|25|123`"

                await query.edit_message_text(
                    message,
                    reply_markup=InlineKeyboardMarkup([[
                        InlineKeyboardButton("🔙 Back", callback_data="menu:single")
                    ]]),
                    parse_mode='Markdown'
                )

            elif action_value == "mass":
                # Mass check info
                await query.edit_message_text(
                    "📦 **Mass Check**\n\n"
                    "**Two ways to batch check:**\n\n"
                    "**Method 1:** Upload .txt file with caption\n"
                    "• Upload file\n"
                    "• Add caption: `sa` (gateway short code)\n\n"
                    "**Method 2:** Reply to file (Recommended)\n"
                    "• Upload file (no caption needed)\n"
                    "• Reply to it with: `/sa`\n\n"
                    "**File Format:**\n"
                    "`card|month|year|cvv` (one per line)\n"
                    "**Example:** `4242424242424242|12|25|123`",
                    reply_markup=InlineKeyboardMarkup([[
                        InlineKeyboardButton("🔙 Back", callback_data="menu:main")
                    ]]),
                    parse_mode='Markdown'
                )

            elif action_value == "gateways":
                # Show gateways list
                await self.gateways_command(update, context)

            elif action_value == "help":
                # Show help
                await self.help_command(update, context)

            elif action_value == "status":
                # Show status
                await self.status_command(update, context)

            elif action_value == "settings":
                # Settings page (placeholder)
                await query.edit_message_text(
                    "⚙️ **Settings**\n\n"
                    "• Proxy: Not configured\n"
                    "• Timeout: 30s\n"
                    "• Metrics: Enabled\n\n"
                    "_Settings customization coming soon..._",
                    reply_markup=InlineKeyboardMarkup([[
                        InlineKeyboardButton("🔙 Back", callback_data="menu:main")
                    ]]),
                    parse_mode='Markdown'
                )

        # Legacy support for old callback format
        elif action_type == "legacy":
            if data == "menu_check":
                await query.edit_message_text(
                    "💳 **Check Card**\n\n"
                    "Use: `/sa 4242424242424242|12|25|123`\n"
                    "Or tap menu button below:",
                    reply_markup=self._build_single_card_menu(),
                    parse_mode='Markdown'
                )
            elif data == "menu_gateways":
                await self.gateways_command(update, context)
            elif data == "menu_help":
                await self.help_command(update, context)
            elif data == "menu_status":
                await self.status_command(update, context)

    async def error_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle errors"""
        logger.error(f"Update {update} caused error {context.error}")

        if update and update.effective_message:
            await update.effective_message.reply_text(
                "⚠️ An error occurred while processing your request. "
                "Please try again or contact support."
            )

    async def short_code_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """
        Handle short code commands like /sa, /bda, etc.
        Usage:
        - Single card: /sa 4242424242424242|12|25|123
        - Batch: Reply to .txt file with /sa
        """
        # Get the command used (e.g., "sa" from "/sa")
        command = update.message.text.split()[0][1:]  # Remove the '/'

        # Find gateway by short code
        gateway_result = self._get_gateway_by_short_code(command)
        if not gateway_result:
            await update.message.reply_text(
                f"❌ Unknown short code: `{command}`\n\n"
                f"Use /gateways to see all available gateways and their short codes.",
                parse_mode='Markdown'
            )
            return

        gateway_code, gateway_info = gateway_result

        # Check if this is a reply to a document (batch checking)
        if update.message.reply_to_message and update.message.reply_to_message.document:
            document = update.message.reply_to_message.document

            # Check if it's a .txt file
            if not document.file_name.endswith('.txt'):
                await update.message.reply_text(
                    "❌ **Invalid file type**\n\n"
                    "Please reply to a `.txt` file with cards.",
                    parse_mode='Markdown'
                )
                return

            # Download and process the file
            user = update.effective_user
            username = user.username or user.first_name or "Unknown"

            try:
                file = await document.get_file()
                file_path = f"/tmp/{document.file_name}"
                await file.download_to_drive(file_path)

                # Read cards from file
                with open(file_path, 'r') as f:
                    cards = [line.strip() for line in f.readlines() if line.strip()]

                if not cards:
                    await update.message.reply_text("❌ **Empty file**\n\nNo cards found in file.")
                    return

                # Start batch checking
                await self.batch_check_cards(
                    update=update,
                    cards=cards,
                    gateway_code=gateway_code,
                    gateway_info=gateway_info,
                    username=username
                )
                return

            except Exception as e:
                logger.error(f"Error processing file: {e}", exc_info=True)
                await update.message.reply_text(
                    f"❌ **Error processing file**\n\n{str(e)}"
                )
                return

        # Single card check - get card data from arguments
        if not context.args or len(context.args) < 1:
            await update.message.reply_text(
                f"❌ **Invalid format**\n\n"
                f"**Single card:** `/{command} card_number|month|year|cvv`\n"
                f"**Batch check:** Reply to .txt file with `/{command}`\n\n"
                f"**Example:** `/{command} 4242424242424242|12|25|123`",
                parse_mode='Markdown'
            )
            return

        card_data = context.args[0]

        # Redirect to check command logic
        # Parse card data
        try:
            parts = card_data.split('|')
            if len(parts) != 4:
                raise ValueError("Invalid card format")

            card_number = parts[0].strip()
            card_month = parts[1].strip()
            card_year = parts[2].strip()
            card_cvv = parts[3].strip()

            # Basic validation
            if not card_number.isdigit() or len(card_number) < 13:
                raise ValueError("Invalid card number")
            if not card_month.isdigit() or not (1 <= int(card_month) <= 12):
                raise ValueError("Invalid month")
            if not card_year.isdigit():
                raise ValueError("Invalid year")
            if not card_cvv.isdigit() or len(card_cvv) < 3:
                raise ValueError("Invalid CVV")

        except (ValueError, IndexError) as e:
            await update.message.reply_text(
                "❌ **Invalid card format**\n\n"
                "**Format:** `card_number|month|year|cvv`\n"
                "**Example:** `4242424242424242|12|25|123`",
                parse_mode='Markdown'
            )
            return

        user = update.effective_user
        username = user.username or user.first_name or "Unknown"

        # Send processing message
        processing_msg = await update.message.reply_text(
            f"🔄 **Checking card...**\n"
            f"Gateway: {gateway_info['name']}\n"
            f"Please wait..."
        )

        # Check the card (same logic as check_command)
        try:
            gateway_module = gateway_info['module']

            # Start timing
            start_time = asyncio.get_event_loop().time()

            # Call gateway check function
            if hasattr(gateway_module, 'check'):
                result = gateway_module.check(
                    card_number, card_month, card_year, card_cvv
                )
            else:
                result = "ERROR: Gateway module missing check() function"

            # Calculate check time
            check_time = asyncio.get_event_loop().time() - start_time

            # Parse result
            if "APPROVED" in result.upper() or "✅" in result or "CHARGED" in result.upper():
                status = ApprovalStatus.APPROVED
            elif "DECLINED" in result.upper() or "❌" in result:
                status = ApprovalStatus.DECLINED
            else:
                status = ApprovalStatus.ERROR

            # Extract amount if present
            amount = None
            import re
            amount_match = re.search(r'\$(\d+\.\d+)', result)
            if amount_match:
                amount = amount_match.group(1)

            # Format response
            formatted_response = ResponseFormatter.format_card_response(
                card_number=card_number,
                card_month=card_month,
                card_year=card_year,
                card_cvv=card_cvv,
                status=status,
                response_message=result,
                gateway_name=gateway_info['name'],
                gateway_type=gateway_info['type'],
                amount=amount,
                check_time=check_time,
                proxy_live=True,
                username=username,
                ccn_status="Live" if status == ApprovalStatus.APPROVED else "Unknown",
                cvv_status="Live" if status == ApprovalStatus.APPROVED else "Unknown"
            )

            # Delete processing message and send result
            await processing_msg.delete()
            await update.message.reply_text(
                formatted_response,
                parse_mode='Markdown'
            )

        except Exception as e:
            logger.error(f"Error checking card: {e}", exc_info=True)

            error_response = ResponseFormatter.format_error_response(
                error_message=str(e),
                gateway_name=gateway_info['name'],
                username=username
            )

            await processing_msg.delete()
            await update.message.reply_text(error_response)

    async def file_upload_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """
        Handle .txt file uploads for batch checking.
        File format: one card per line in format card_number|month|year|cvv
        Caption should specify gateway short code, e.g., "sa" for Stripe API
        """
        user = update.effective_user
        username = user.username or user.first_name or "Unknown"

        # Get the file
        document = update.message.document

        # Check if it's a .txt file
        if not document.file_name.endswith('.txt'):
            await update.message.reply_text(
                "❌ **Invalid file type**\n\n"
                "Please upload a `.txt` file with cards.\n\n"
                "**Format:** One card per line\n"
                "`4242424242424242|12|25|123`",
                parse_mode='Markdown'
            )
            return

        # Get gateway from caption (e.g., user sends file with caption "sa")
        caption = update.message.caption or ""
        gateway_code = caption.strip().lower()

        # Try to find by short code first
        gateway_result = self._get_gateway_by_short_code(gateway_code)
        if not gateway_result:
            # Try direct gateway code
            if gateway_code in self.gateways:
                gateway_result = (gateway_code, self.gateways[gateway_code])
            else:
                await update.message.reply_text(
                    f"❌ **Gateway not specified or invalid**\n\n"
                    f"Please add a gateway short code as caption.\n\n"
                    f"**Example:** Upload file with caption `sa` for Stripe API\n\n"
                    f"Use /gateways to see all short codes.",
                    parse_mode='Markdown'
                )
                return

        gateway_code, gateway_info = gateway_result

        # Download the file
        try:
            file = await document.get_file()
            file_path = f"/tmp/{document.file_name}"
            await file.download_to_drive(file_path)

            # Read cards from file
            with open(file_path, 'r') as f:
                cards = [line.strip() for line in f.readlines() if line.strip()]

            if not cards:
                await update.message.reply_text("❌ **Empty file**\n\nNo cards found in file.")
                return

            # Start batch checking
            await self.batch_check_cards(
                update=update,
                cards=cards,
                gateway_code=gateway_code,
                gateway_info=gateway_info,
                username=username
            )

        except Exception as e:
            logger.error(f"Error processing file: {e}", exc_info=True)
            await update.message.reply_text(
                f"❌ **Error processing file**\n\n{str(e)}"
            )

    async def batch_check_cards(
        self,
        update: Update,
        cards: list,
        gateway_code: str,
        gateway_info: dict,
        username: str
    ):
        """
        Batch check multiple cards and show real-time progress.
        Only shows approved cards in full format.
        """
        total_cards = len(cards)
        approved_cards = []
        declined_count = 0
        error_count = 0

        # Start timing
        start_time = datetime.now()

        # Create progress message
        progress_msg = await update.message.reply_text(
            f"📊 **Mass Check - {gateway_info['name']}**\n\n"
            f"✅ Approved: 0\n"
            f"❌ Declined: 0\n"
            f"⚠️ Errors: 0\n"
            f"⏱️ Time: 0s\n"
            f"📦 Batch: 0/{total_cards}\n\n"
            f"🔄 Starting batch check..."
        )

        gateway_module = gateway_info['module']

        # Check each card
        for idx, card_line in enumerate(cards, 1):
            try:
                # Parse card
                parts = card_line.split('|')
                if len(parts) != 4:
                    error_count += 1
                    continue

                card_number = parts[0].strip()
                card_month = parts[1].strip()
                card_year = parts[2].strip()
                card_cvv = parts[3].strip()

                # Check card
                if hasattr(gateway_module, 'check'):
                    check_start = asyncio.get_event_loop().time()
                    result = gateway_module.check(
                        card_number, card_month, card_year, card_cvv
                    )
                    check_time = asyncio.get_event_loop().time() - check_start
                else:
                    result = "ERROR: Gateway missing check() function"
                    check_time = 0
                    error_count += 1
                    continue

                # Parse result
                if "APPROVED" in result.upper() or "✅" in result or "CHARGED" in result.upper():
                    status = ApprovalStatus.APPROVED

                    # Extract amount
                    amount = None
                    import re
                    amount_match = re.search(r'\$(\d+\.\d+)', result)
                    if amount_match:
                        amount = amount_match.group(1)

                    # Format approved card (store for later)
                    formatted = ResponseFormatter.format_card_response(
                        card_number=card_number,
                        card_month=card_month,
                        card_year=card_year,
                        card_cvv=card_cvv,
                        status=status,
                        response_message=result,
                        gateway_name=gateway_info['name'],
                        gateway_type=gateway_info['type'],
                        amount=amount,
                        check_time=check_time,
                        proxy_live=True,
                        username=username,
                        ccn_status="Live",
                        cvv_status="Live"
                    )
                    approved_cards.append(formatted)

                elif "DECLINED" in result.upper() or "❌" in result:
                    declined_count += 1
                else:
                    error_count += 1

            except Exception as e:
                logger.error(f"Error checking card {idx}: {e}")
                error_count += 1

            # Update progress every 5 cards or on last card
            if idx % 5 == 0 or idx == total_cards:
                elapsed = (datetime.now() - start_time).total_seconds()
                try:
                    await progress_msg.edit_text(
                        f"📊 **Mass Check - {gateway_info['name']}**\n\n"
                        f"✅ Approved: {len(approved_cards)}\n"
                        f"❌ Declined: {declined_count}\n"
                        f"⚠️ Errors: {error_count}\n"
                        f"⏱️ Time: {elapsed:.0f}s\n"
                        f"📦 Batch: {idx}/{total_cards}"
                    )
                except Exception:
                    pass  # Ignore edit errors (rate limiting)

        # Final update
        elapsed = (datetime.now() - start_time).total_seconds()
        await progress_msg.edit_text(
            f"✅ **Mass Check Complete - {gateway_info['name']}**\n\n"
            f"✅ Approved: {len(approved_cards)}\n"
            f"❌ Declined: {declined_count}\n"
            f"⚠️ Errors: {error_count}\n"
            f"⏱️ Total Time: {elapsed:.0f}s\n"
            f"📦 Checked: {total_cards} cards\n\n"
            f"{'Sending approved cards...' if approved_cards else 'No approved cards found.'}"
        )

        # Send approved cards (each in a separate message)
        for approved_card in approved_cards:
            try:
                await update.message.reply_text(
                    approved_card,
                    parse_mode='Markdown'
                )
                # Small delay to avoid rate limiting
                await asyncio.sleep(0.5)
            except Exception as e:
                logger.error(f"Error sending approved card: {e}")

    def run(self):
        """Start the bot"""
        # Validate configuration
        try:
            config.validate_config()
        except ValueError as e:
            logger.error(f"Configuration error: {e}")
            print(f"❌ Configuration Error: {e}")
            print("\nPlease set BOT_TOKEN in your .env file")
            return

        logger.info("Starting Mady Bot v7.0...")

        # Create application
        self.app = Application.builder().token(config.BOT_TOKEN).build()

        # Register handlers
        self.app.add_handler(CommandHandler("start", self.start_command))
        self.app.add_handler(CommandHandler("help", self.help_command))
        self.app.add_handler(CommandHandler("check", self.check_command))
        self.app.add_handler(CommandHandler("gateways", self.gateways_command))
        self.app.add_handler(CommandHandler("status", self.status_command))

        # Register short code handlers for all gateways
        short_codes = set()
        for gateway_info in self.gateways.values():
            short_code = gateway_info['short_code']
            if short_code not in short_codes:
                short_codes.add(short_code)
                self.app.add_handler(CommandHandler(short_code, self.short_code_handler))

        logger.info(f"Registered {len(short_codes)} short code commands")

        # Register file upload handler
        self.app.add_handler(MessageHandler(filters.Document.TEXT, self.file_upload_handler))

        # Register callback query handler for buttons
        self.app.add_handler(CallbackQueryHandler(self.button_callback))

        # Register error handler
        self.app.add_error_handler(self.error_handler)

        # Start bot
        logger.info("Bot is running...")
        print("🤖 Mady Bot Started Successfully!")
        print(f"   Bot is now listening for commands...")
        print(f"   Press Ctrl+C to stop")

        # Run the bot
        self.app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    bot = MadyBot()
    bot.run()
