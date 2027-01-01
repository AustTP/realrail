"""RealRail merchant console: registration, pool percent, qualifying
conditions, per-merchant signing key.

Scope follows the prog-3 plan (think-tank archive 1798495258696) and the
review contract in archive 1798646985542: registration validates input and
rejects duplicates/invalid fields, pool percent is bounded to 0-100 and
applied consistently, qualifying conditions are enforced on the payout path,
and each merchant gets a signing key loaded from configuration that is never
printed, logged, or committed.
"""

import hmac
import os
import secrets


class MerchantError(ValueError):
    """Raised for invalid registration input or unknown merchants."""


class SigningKey:
    """Per-merchant HMAC key. Refuses to leak its material."""

    __slots__ = ('_material',)

    def __init__(self, material):
        if not material or not isinstance(material, (bytes, str)):
            raise MerchantError('signing key material must be non-empty')
        self._material = material.encode('utf-8') \
            if isinstance(material, str) else material

    def sign(self, message):
        if isinstance(message, str):
            message = message.encode('utf-8')
        return hmac.new(self._material, message, 'sha256').hexdigest()

    def verify(self, message, signature):
        return hmac.compare_digest(self.sign(message), signature or '')

    def __repr__(self):
        return 'SigningKey(<redacted>)'

    __str__ = __repr__


def load_signing_key(env_var='REALRAIL_MERCHANT_KEY'):
    """Load a signing key from the environment. Never a default value."""
    material = os.environ.get(env_var, '')
    if not material:
        raise MerchantError(
            'no signing key configured; set %s' % env_var)
    return SigningKey(material)


def generate_signing_key():
    """Generate fresh key material for a new merchant."""
    return SigningKey(secrets.token_hex(32))


def compute_pool_payout(sale_amount, pool_percent):
    """Apply the pool percent to a sale, bounded and rounded to cents."""
    amount = _decimal(sale_amount)
    percent = _percent(pool_percent)
    return round(amount * percent / 100, 2)


def _decimal(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise MerchantError('sale amount must be a number')
    if value < 0:
        raise MerchantError('sale amount cannot be negative')
    return value


def _percent(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        raise MerchantError('pool percent must be a number')
    if not 0 <= value <= 100:
        raise MerchantError('pool percent must be between 0 and 100')
    return value


class MerchantRegistry:
    """In-memory merchant registry keyed by case-insensitive name."""

    def __init__(self):
        self._merchants = {}
        self._keys = {}

    def register(self, name, contact, pool_percent,
                 qualifying_conditions=None):
        name = (name or '').strip()
        contact = (contact or '').strip()
        if not name:
            raise MerchantError('merchant name is required')
        if not contact:
            raise MerchantError('merchant contact is required')
        key = name.lower()
        if key in self._merchants:
            raise MerchantError('merchant already registered: %s' % name)
        conditions = _conditions(qualifying_conditions)
        _percent(pool_percent)
        merchant = {
            'name': name,
            'contact': contact,
            'pool_percent': _percent(pool_percent),
            'qualifying_conditions': conditions,
        }
        self._merchants[key] = merchant
        self._keys[key] = generate_signing_key()
        return merchant

    def get(self, name):
        merchant = self._merchants.get((name or '').strip().lower())
        if merchant is None:
            raise MerchantError('unknown merchant: %s' % (name or ''))
        return merchant

    def signing_key(self, name):
        self.get(name)
        return self._keys[(name or '').strip().lower()]

    def all(self):
        return list(self._merchants.values())


def _conditions(raw):
    if raw is None:
        return []
    if not isinstance(raw, (list, tuple)):
        raise MerchantError('qualifying conditions must be a list')
    cleaned = []
    for item in raw:
        if callable(item):
            cleaned.append(item)
            continue
        text = (item or '').strip() if isinstance(item, str) else ''
        if not text:
            raise MerchantError('qualifying conditions must be non-empty')
        cleaned.append(text)
    return cleaned


def qualifies(sale, merchant):
    """True when every registered qualifying condition holds for the sale.

    A condition is a callable taking the sale record, or a string naming a
    boolean key that must be present and truthy on the sale. A sale missing
    the evidence for a condition never qualifies.
    """
    for condition in merchant.get('qualifying_conditions', []):
        if callable(condition):
            if not condition(sale):
                return False
        elif not sale.get(condition):
            return False
    return True
