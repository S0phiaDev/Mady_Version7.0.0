"""
Response Formatter v2 - Standardized gateway response formatting.
Provides consistent, formatted responses for all gateway checks.
"""

from enum import Enum
from datetime import datetime
from typing import Optional, Dict, Any
import re


class ApprovalStatus(Enum):
    """Card check approval status"""
    APPROVED = "approved"
    DECLINED = "declined"
    ERROR = "error"
    UNKNOWN = "unknown"


class ResponseFormatter:
    """Formats gateway responses into standardized Telegram messages"""

    @staticmethod
    def format_card_response(
        # Card details
        card_number: str,
        card_month: str,
        card_year: str,
        card_cvv: str,

        # Check result
        status: ApprovalStatus,
        response_message: str,
        gateway_name: str,
        gateway_type: str = "Auth",  # Auth or Charge

        # Optional details
        amount: Optional[str] = None,
        response_code: Optional[str] = None,
        transaction_id: Optional[str] = None,

        # BIN info (will auto-lookup if not provided)
        bin_info: Optional[Dict[str, str]] = None,

        # Timing and technical
        check_time: float = 0.0,
        api_time: Optional[float] = None,
        retries: int = 0,
        proxy_live: bool = True,

        # User info
        username: str = "Unknown",

        # Advanced checks (optional)
        ccn_status: str = "Unknown",
        cvv_status: str = "Unknown",
        three_ds_status: Optional[str] = None,
        avs_status: Optional[str] = None
    ) -> str:
        """
        Format a complete card check response.

        Args:
            card_number: Full card number
            card_month: Expiry month (MM)
            card_year: Expiry year (YY or YYYY)
            card_cvv: CVV code
            status: ApprovalStatus enum
            response_message: Gateway response message
            gateway_name: Name of gateway (e.g., "Stripe", "Braintree")
            gateway_type: "Auth" or "Charge"
            amount: Charged amount if applicable
            response_code: Gateway response code
            transaction_id: Gateway transaction ID
            bin_info: Dict with BIN details (brand, type, level, country, issuer, flag)
            check_time: Total check time in seconds
            api_time: API-only time in seconds
            retries: Number of retry attempts
            proxy_live: Whether proxy is working
            username: Telegram username
            ccn_status: Card number validation status
            cvv_status: CVV validation status
            three_ds_status: 3DS check status
            avs_status: AVS check status

        Returns:
            Formatted Telegram message string
        """

        # Build status emoji and text
        if status == ApprovalStatus.APPROVED:
            status_icon = "✅"
            status_text = "APPROVED"
        elif status == ApprovalStatus.DECLINED:
            status_icon = "❌"
            status_text = "DECLINED"
        elif status == ApprovalStatus.ERROR:
            status_icon = "⚠️"
            status_text = "ERROR"
        else:
            status_icon = "❔"
            status_text = "UNKNOWN"

        # Format card for copying (pipe-separated)
        card_copy = f"`{card_number}|{card_month}|{card_year}|{card_cvv}`"

        # Format expiry
        expiry = f"{card_month}/{card_year}"

        # Auto-lookup BIN if not provided
        if not bin_info:
            bin_info = ResponseFormatter._lookup_bin(card_number[:6])

        # Extract BIN details
        bin_number = card_number[:6]
        brand = bin_info.get('brand', 'Unknown')
        card_type = bin_info.get('type', 'Unknown')
        level = bin_info.get('level', '')
        country = bin_info.get('country', 'Unknown')
        country_flag = bin_info.get('flag', '')
        issuer = bin_info.get('issuer', 'Unknown')

        # Build timing string
        if api_time:
            timing = f"{check_time:.1f}s (API: {api_time:.1f}s)"
        else:
            timing = f"{check_time:.1f}s"

        # Build response with amount
        if amount and status == ApprovalStatus.APPROVED:
            full_response = f"{response_message} 💰 ${amount}"
        else:
            full_response = response_message

        # Format timestamp
        timestamp = datetime.utcnow().strftime("%H:%M:%S UTC")

        # Build compact message
        lines = [
            f"━━━━ 🔍 {gateway_name.upper()} {gateway_type.upper()} ━━━━",
            "",
            f"𝗖𝗖: {card_copy}",
            f"𝗘𝘅𝗽: {expiry} • 𝗦𝘁𝗮𝘁𝘂𝘀: {status_icon} {status_text}",
            f"𝗥𝗲𝘀𝗽𝗼𝗻𝘀𝗲: {full_response}",
        ]

        # Add response code and transaction ID if available
        if response_code:
            lines.append(f"𝗖𝗼𝗱𝗲: {response_code}")
        if transaction_id:
            # Truncate long transaction IDs
            tx_display = transaction_id if len(transaction_id) < 30 else transaction_id[:27] + "..."
            lines.append(f"𝗧𝘅 𝗜𝗗: {tx_display}")

        lines.append("")
        lines.append("━━━━ 📊 BIN INFO ━━━━")
        lines.append(f"𝗕𝗶𝗻: {bin_number} • 𝗕𝗿𝗮𝗻𝗱: {brand}")

        type_level = f"{card_type}"
        if level:
            type_level += f" {level}"
        lines.append(f"𝗧𝘆𝗽𝗲: {type_level}")

        country_display = f"{country} {country_flag}".strip()
        lines.append(f"𝗖𝗼𝘂𝗻𝘁𝗿𝘆: {country_display}")
        lines.append(f"𝗜𝘀𝘀𝘂𝗲𝗿: {issuer}")

        lines.append("")
        lines.append("━━━━ 🔐 CHECKS ━━━━")

        # Format validation status with emojis
        ccn_icon = "✅" if ccn_status.lower() == "live" else "❌" if ccn_status.lower() == "dead" else "❔"
        cvv_icon = "✅" if cvv_status.lower() == "live" else "❌" if cvv_status.lower() == "dead" else "❔"

        checks_line = f"CCN: {ccn_icon} • CVV: {cvv_icon}"

        # Add 3DS and AVS if available
        if three_ds_status:
            checks_line += f" • 𝟯𝗗𝗦: {three_ds_status}"
        if avs_status:
            checks_line += f" • 𝗔𝗩𝗦: {avs_status}"

        lines.append(checks_line)

        lines.append("")
        lines.append("━━━━ ⚙️ DETAILS ━━━━")

        # Timing and retries
        lines.append(f"𝗧/𝘁: {timing} • 𝗥𝗲𝘁𝗿𝗶𝗲𝘀: {retries}")

        # Proxy status
        proxy_icon = "✅" if proxy_live else "❌"
        lines.append(f"Proxy: {proxy_icon} • 𝗧𝗶𝗺𝗲: {timestamp}")

        # User
        lines.append(f"𝗨𝘀𝗲𝗿: @{username}")

        lines.append("━━━━━━━━━━━━━━━━━━━━")

        return "\n".join(lines)

    @staticmethod
    def _lookup_bin(bin_number: str) -> Dict[str, str]:
        """
        Look up BIN information from database.
        Will integrate with actual BIN lookup service.

        Args:
            bin_number: First 6 digits of card

        Returns:
            Dict with BIN info
        """
        # TODO: Integrate with actual BIN lookup API
        # For now, return basic info based on common BINs

        # Common test cards
        test_bins = {
            "424242": {
                "brand": "VISA",
                "type": "Credit",
                "level": "Classic",
                "country": "United States",
                "flag": "🇺🇸",
                "issuer": "Stripe Testing"
            },
            "400000": {
                "brand": "VISA",
                "type": "Credit",
                "level": "Classic",
                "country": "United States",
                "flag": "🇺🇸",
                "issuer": "Chase Bank"
            },
            "370000": {
                "brand": "AMEX",
                "type": "Credit",
                "level": "Gold",
                "country": "United States",
                "flag": "🇺🇸",
                "issuer": "American Express"
            },
            "555555": {
                "brand": "MASTERCARD",
                "type": "Credit",
                "level": "World",
                "country": "United States",
                "flag": "🇺🇸",
                "issuer": "Citibank"
            }
        }

        if bin_number in test_bins:
            return test_bins[bin_number]

        # Default fallback
        return {
            "brand": "Unknown",
            "type": "Unknown",
            "level": "",
            "country": "Unknown",
            "flag": "",
            "issuer": "Unknown"
        }

    @staticmethod
    def format_error_response(
        error_message: str,
        gateway_name: str,
        username: str = "Unknown"
    ) -> str:
        """
        Format an error response.

        Args:
            error_message: Error description
            gateway_name: Name of gateway
            username: Telegram username

        Returns:
            Formatted error message
        """
        timestamp = datetime.utcnow().strftime("%H:%M:%S UTC")

        return f"""━━━━ ⚠️ ERROR ━━━━

𝗚𝗮𝘁𝗲𝘄𝗮𝘆: {gateway_name}
𝗘𝗿𝗿𝗼𝗿: {error_message}

𝗧𝗶𝗺𝗲: {timestamp}
𝗨𝘀𝗲𝗿: @{username}
━━━━━━━━━━━━━━━━━"""


# Convenience function for backward compatibility
def format_response(
    card_number: str,
    card_month: str,
    card_year: str,
    card_cvv: str,
    status: ApprovalStatus,
    message: str,
    gateway: str,
    **kwargs
) -> str:
    """Shorthand for formatting responses"""
    return ResponseFormatter.format_card_response(
        card_number=card_number,
        card_month=card_month,
        card_year=card_year,
        card_cvv=card_cvv,
        status=status,
        response_message=message,
        gateway_name=gateway,
        **kwargs
    )


if __name__ == "__main__":
    # Test the formatter
    print("=== APPROVED CHARGE TEST ===\n")
    print(ResponseFormatter.format_card_response(
        card_number="4242424242424242",
        card_month="12",
        card_year="25",
        card_cvv="123",
        status=ApprovalStatus.APPROVED,
        response_message="CVV Match",
        gateway_name="Stripe",
        gateway_type="Charge",
        amount="1.00",
        response_code="success",
        transaction_id="ch_3Abc123XYZ456DEF789",
        check_time=2.3,
        api_time=1.8,
        retries=0,
        proxy_live=True,
        username="testuser",
        ccn_status="Live",
        cvv_status="Live",
        three_ds_status="Not Required",
        avs_status="Pass"
    ))

    print("\n\n=== DECLINED AUTH TEST ===\n")
    print(ResponseFormatter.format_card_response(
        card_number="4000000000000002",
        card_month="06",
        card_year="26",
        card_cvv="456",
        status=ApprovalStatus.DECLINED,
        response_message="Insufficient Funds",
        gateway_name="Braintree",
        gateway_type="Auth",
        response_code="insufficient_funds",
        check_time=1.9,
        proxy_live=True,
        username="testuser",
        ccn_status="Live",
        cvv_status="Dead"
    ))

    print("\n\n=== ERROR TEST ===\n")
    print(ResponseFormatter.format_error_response(
        error_message="Gateway timeout - please try again",
        gateway_name="Shopify",
        username="testuser"
    ))
