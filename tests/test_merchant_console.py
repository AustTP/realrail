import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from merchant_console import (MerchantError, MerchantRegistry,  # noqa: E402
                              SigningKey, compute_pool_payout,
                              generate_signing_key, load_signing_key,
                              qualifies)


def _merchant(conditions=None, percent=10):
    registry = MerchantRegistry()
    merchant = registry.register('Corner Bakery', 'ops@corner.example',
                                 percent, conditions)
    return registry, merchant


class RegistrationTest(unittest.TestCase):
    def test_rejects_blank_name_and_contact(self):
        registry = MerchantRegistry()
        with self.assertRaises(MerchantError):
            registry.register('', 'ops@x.example', 10)
        with self.assertRaises(MerchantError):
            registry.register('Corner Bakery', '  ', 10)

    def test_rejects_duplicate_names_case_insensitive(self):
        registry = MerchantRegistry()
        registry.register('Corner Bakery', 'a@x.example', 10)
        with self.assertRaises(MerchantError):
            registry.register(' corner bakery ', 'b@x.example', 5)

    def test_rejects_out_of_bounds_pool_percent(self):
        registry = MerchantRegistry()
        with self.assertRaises(MerchantError):
            registry.register('Bakery', 'a@x.example', -1)
        with self.assertRaises(MerchantError):
            registry.register('Bakery', 'a@x.example', 100.5)
        with self.assertRaises(MerchantError):
            registry.register('Bakery', 'a@x.example', 'ten')

    def test_rejects_empty_condition_entries(self):
        registry = MerchantRegistry()
        with self.assertRaises(MerchantError):
            registry.register('Bakery', 'a@x.example', 10,
                              ['new customer', ''])


class PoolPercentTest(unittest.TestCase):
    def test_payout_applies_percent_consistently(self):
        self.assertEqual(compute_pool_payout(100.0, 10), 10.0)
        self.assertEqual(compute_pool_payout(49.99, 15), 7.5)
        self.assertEqual(compute_pool_payout(33.33, 33), 11.0)

    def test_payout_bounds_and_validation(self):
        with self.assertRaises(MerchantError):
            compute_pool_payout(100, 101)
        with self.assertRaises(MerchantError):
            compute_pool_payout(-5, 10)
        self.assertEqual(compute_pool_payout(100, 0), 0.0)
        self.assertEqual(compute_pool_payout(100, 100), 100.0)


class QualifyingConditionsTest(unittest.TestCase):
    def test_sale_missing_evidence_never_qualifies(self):
        _, merchant = _merchant(['new_customer'])
        self.assertFalse(qualifies({'amount': 20}, merchant))
        self.assertFalse(qualifies({'amount': 20, 'new_customer': False},
                                   merchant))

    def test_all_conditions_must_hold(self):
        _, merchant = _merchant(['new_customer', 'in_wedge'])
        self.assertTrue(qualifies({'new_customer': True, 'in_wedge': True},
                                  merchant))
        self.assertFalse(qualifies({'new_customer': True, 'in_wedge': False},
                                   merchant))

    def test_callable_condition_runs_against_the_sale(self):
        _, merchant = _merchant(
            [lambda sale: sale['amount'] >= 10])
        self.assertTrue(qualifies({'amount': 12}, merchant))
        self.assertFalse(qualifies({'amount': 5}, merchant))

    def test_no_conditions_qualifies_everything(self):
        _, merchant = _merchant()
        self.assertTrue(qualifies({}, merchant))


class SigningKeyTest(unittest.TestCase):
    def test_sign_and_verify_roundtrip(self):
        key = generate_signing_key()
        signature = key.sign('body')
        self.assertTrue(key.verify('body', signature))
        self.assertFalse(key.verify('body2', signature))

    def test_material_never_leaks_through_repr_or_str(self):
        key = SigningKey('super-secret-material')
        self.assertNotIn('super-secret-material', repr(key))
        self.assertNotIn('super-secret-material', str(key))

    def test_load_requires_environment(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(MerchantError):
                load_signing_key()
        with mock.patch.dict(os.environ,
                             {'REALRAIL_MERCHANT_KEY': 'env-secret'}):
            key = load_signing_key()
            self.assertTrue(key.verify('m', key.sign('m')))

    def test_rejects_empty_material(self):
        with self.assertRaises(MerchantError):
            SigningKey('')


if __name__ == '__main__':
    unittest.main()
