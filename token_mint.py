"""RealRail token mint and lot ledger.

Tokens are short-lived HMAC signatures bound to a merchant, campaign version,
and expiry; they are the QR attribution medium (a scanned token records the
attribution). The lot ledger credits only settled funds, holds each settled
lot through a reserve window before it can pay out, and ingests settlement
webhook events idempotently.
"""

import json
import time

from merchant_console import MerchantError, SigningKey


class Mint:
    """Mint and verify short-lived signed attribution tokens."""

    def __init__(self, key):
        if not isinstance(key, SigningKey):
            raise MerchantError('mint requires a SigningKey')
        self._key = key

    def mint(self, merchant_id, campaign_version, ttl_seconds, now=None):
        now = time.time() if now is None else now
        if not merchant_id or not campaign_version:
            raise MerchantError('merchant and campaign are required')
        ttl = int(ttl_seconds)
        if ttl <= 0:
            raise MerchantError('ttl must be positive')
        payload = {
            'merchant': merchant_id,
            'campaign': campaign_version,
            'exp': int(now) + ttl,
            'iat': int(now),
        }
        body = json.dumps(payload, sort_keys=True, separators=(',', ':'))
        return body + '.' + self._key.sign(body)

    def verify(self, token, now=None):
        now = time.time() if now is None else now
        body, _, signature = (token or '').rpartition('.')
        if not body or not signature:
            return None
        if not self._key.verify(body, signature):
            return None
        try:
            payload = json.loads(body)
        except ValueError:
            return None
        if int(payload.get('exp', 0)) <= int(now):
            return None
        return payload


class LotLedger:
    """Lot ledger that never pays on unsettled funds.

    A lot enters the ledger as pending, becomes settled when a settlement
    webhook event credits it, and leaves its reserve window after
    `reserve_seconds`. Only lots that are both settled and out of reserve
    can pay out. Webhook events are applied idempotently by event id.
    """

    def __init__(self, reserve_seconds=0):
        if reserve_seconds < 0:
            raise MerchantError('reserve window cannot be negative')
        self._reserve_seconds = reserve_seconds
        self._lots = {}
        self._seen_events = set()

    def open_lot(self, merchant_id, lot_id, amount):
        if not merchant_id or not lot_id:
            raise MerchantError('lot needs a merchant and an id')
        amount = float(amount)
        if amount <= 0:
            raise MerchantError('lot amount must be positive')
        if lot_id in self._lots:
            raise MerchantError('lot already exists: %s' % lot_id)
        self._lots[lot_id] = {
            'merchant': merchant_id,
            'amount': amount,
            'status': 'pending',
            'settled_at': None,
            'reserve_until': None,
        }
        return self._lots[lot_id]

    def apply_webhook_event(self, event_id, merchant_id, lot_id, amount,
                            now=None):
        """Idempotent settlement credit. Returns True when newly applied."""
        if event_id in self._seen_events:
            return False
        lot = self._lots.get(lot_id)
        if lot is None or lot['merchant'] != merchant_id:
            raise MerchantError('webhook references unknown lot: %s' % lot_id)
        now = time.time() if now is None else now
        self._seen_events.add(event_id)
        if lot['status'] == 'pending':
            lot['status'] = 'settled'
            lot['amount'] = float(amount)
            lot['settled_at'] = now
            lot['reserve_until'] = now + self._reserve_seconds
        return True

    def payout_available(self, lot_id, now=None):
        now = time.time() if now is None else now
        lot = self._lots.get(lot_id)
        if lot is None or lot['status'] != 'settled':
            return 0.0
        if lot['reserve_until'] is not None and now < lot['reserve_until']:
            return 0.0
        return lot['amount']

    def lot(self, lot_id):
        return self._lots.get(lot_id)
