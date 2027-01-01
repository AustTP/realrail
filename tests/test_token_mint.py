import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from merchant_console import MerchantError, SigningKey  # noqa: E402
from token_mint import LotLedger, Mint  # noqa: E402


class MintTest(unittest.TestCase):
    def setUp(self):
        self.mint = Mint(SigningKey('test-material'))

    def test_roundtrip_and_expiry(self):
        token = self.mint.mint('m1', 'menu-v1', 300, now=1000)
        payload = self.mint.verify(token, now=1100)
        self.assertEqual(payload['merchant'], 'm1')
        self.assertEqual(payload['campaign'], 'menu-v1')
        self.assertIsNone(self.mint.verify(token, now=1301))

    def test_rejects_tampered_and_garbage_tokens(self):
        token = self.mint.mint('m1', 'menu-v1', 300, now=1000)
        tampered = token.replace('"merchant":"m1"', '"merchant":"evil"')
        self.assertIsNone(self.mint.verify(tampered, now=1001))
        self.assertIsNone(self.mint.verify('not-a-token', now=1001))
        self.assertIsNone(self.mint.verify(token[:-4] + 'aaaa', now=1001))

    def test_rejects_bad_ttl_and_missing_fields(self):
        with self.assertRaises(MerchantError):
            self.mint.mint('m1', 'menu-v1', 0)
        with self.assertRaises(MerchantError):
            self.mint.mint('', 'menu-v1', 300)
        with self.assertRaises(MerchantError):
            Mint('not-a-key')


class LotLedgerTest(unittest.TestCase):
    def test_pending_lots_never_pay(self):
        ledger = LotLedger()
        ledger.open_lot('m1', 'lot-1', 50.0)
        self.assertEqual(ledger.payout_available('lot-1', now=1), 0.0)

    def test_settled_lots_pay_after_reserve(self):
        ledger = LotLedger(reserve_seconds=3600)
        ledger.open_lot('m1', 'lot-1', 50.0)
        ledger.apply_webhook_event('evt-1', 'm1', 'lot-1', 50.0, now=1000)
        self.assertEqual(ledger.payout_available('lot-1', now=2000), 0.0)
        self.assertEqual(ledger.payout_available('lot-1', now=4600), 50.0)

    def test_unknown_lot_webhook_is_rejected(self):
        ledger = LotLedger()
        with self.assertRaises(MerchantError):
            ledger.apply_webhook_event('evt-x', 'm1', 'lot-nope', 10)

    def test_webhook_events_are_idempotent(self):
        ledger = LotLedger()
        ledger.open_lot('m1', 'lot-1', 40.0)
        self.assertTrue(
            ledger.apply_webhook_event('evt-1', 'm1', 'lot-1', 40.0, now=1))
        self.assertFalse(
            ledger.apply_webhook_event('evt-1', 'm1', 'lot-1', 40.0, now=2))
        self.assertFalse(
            ledger.apply_webhook_event('evt-1', 'm1', 'lot-1', 999.0, now=3))
        lot = ledger.lot('lot-1')
        self.assertEqual(lot['amount'], 40.0)
        self.assertEqual(lot['settled_at'], 1)

    def test_negative_reserve_and_amounts_rejected(self):
        with self.assertRaises(MerchantError):
            LotLedger(reserve_seconds=-1)
        ledger = LotLedger()
        with self.assertRaises(MerchantError):
            ledger.open_lot('m1', 'lot-2', 0)
        with self.assertRaises(MerchantError):
            ledger.open_lot('m1', 'lot-3', -10)


if __name__ == '__main__':
    unittest.main()
