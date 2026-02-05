"""
CHOP Charge Gate - Wrapper using CC Foundation Stripe
Routes through known working Stripe merchant
"""
from gates.stripe_direct_charge import check as stripe_check, check_cent, check_fifty, check_dollar

def check(card_num: str, card_mon: str, card_yer: str, card_cvc: str, amount: str = "dollar") -> str:
    """CHOP charge via Stripe (uses CC Foundation merchant)"""
    return stripe_check(card_num, card_mon, card_yer, card_cvc, amount)

if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 5:
        print(check(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]))
