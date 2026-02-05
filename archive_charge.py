"""
Archive.org Charge Gate - Wrapper using Bell Alliance Braintree
Routes through known working Braintree merchant
"""
from gates.bt_direct_charge import check as bt_check, check_cent, check_fifty, check_dollar

def check(card_num: str, card_mon: str, card_yer: str, card_cvc: str, amount: str = "dollar") -> str:
    """Archive charge via Braintree (uses Bell Alliance merchant)"""
    return bt_check(card_num, card_mon, card_yer, card_cvc, amount)

if __name__ == "__main__":
    import sys
    if len(sys.argv) >= 5:
        print(check(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]))
