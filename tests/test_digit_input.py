"""Numbers and identifiers typed in Persian or Arabic-Indic digits are read as English digits."""

from __future__ import annotations

import unittest

from app.services.custom_service_name import ServiceNameError, normalize_service_name
from app.services.discount_checkout import CodeError, clean_code
from app.services.numbers import read_whole_number, to_latin_digits
from app.services.order_purge import parse_days
from app.services.shop_manual_adjust import ManualAdjustError, parse_whole_number as parse_adjust_amount
from app.services.wallet_topup import MAX_TOPUP_AMOUNT, MIN_TOPUP_AMOUNT, TopupError, _validate_amount


class DigitScriptTests(unittest.TestCase):
    def test_identifier_digits_become_english_and_other_text_is_untouched(self) -> None:
        self.assertEqual(to_latin_digits("OFF۲۰ ali٣"), "OFF20 ali3")
        self.assertEqual(to_latin_digits(None), "")

    def test_whole_number_is_read_in_any_script_with_grouping(self) -> None:
        self.assertEqual(read_whole_number("۱۵۰٬۰۰۰"), 150000)
        self.assertEqual(read_whole_number("١٢٣"), 123)
        self.assertEqual(read_whole_number("1,500"), 1500)
        self.assertEqual(read_whole_number(42), 42)

    def test_whole_number_refuses_what_is_not_one(self) -> None:
        for bad in (True, -5, "-5", "12.5", "۱۲٫۵", "abc", "", None, 1.5, "1" * 13):
            with self.subTest(bad=bad):
                self.assertIsNone(read_whole_number(bad))


class ServiceNameDigitTests(unittest.TestCase):
    def test_persian_digits_in_a_service_name_are_the_same_name_with_english_digits(self) -> None:
        self.assertEqual(normalize_service_name("Ali۱۲"), "ali12")
        self.assertEqual(normalize_service_name("@ali١٢"), "ali12")

    def test_persian_letters_are_still_refused(self) -> None:
        with self.assertRaises(ServiceNameError):
            normalize_service_name("علی۱۲")


class CodeDigitTests(unittest.TestCase):
    def test_a_code_typed_with_persian_digits_matches_the_english_one(self) -> None:
        self.assertEqual(clean_code(" OFF۲۰ "), "OFF20")

    def test_an_empty_code_is_refused(self) -> None:
        with self.assertRaises(CodeError):
            clean_code("  ")


class AmountDigitTests(unittest.TestCase):
    def test_topup_amount_typed_as_persian_text_is_accepted(self) -> None:
        self.assertEqual(_validate_amount("۱۰۰٬۰۰۰"), 100000)
        self.assertEqual(_validate_amount(MIN_TOPUP_AMOUNT), MIN_TOPUP_AMOUNT)

    def test_topup_amount_outside_the_limits_or_not_whole_is_refused(self) -> None:
        for bad in (MIN_TOPUP_AMOUNT - 1, MAX_TOPUP_AMOUNT + 1, True, 1000.5, "abc", None):
            with self.subTest(bad=bad), self.assertRaises(TopupError):
                _validate_amount(bad)

    def test_purge_days_and_manual_amounts_take_persian_digits(self) -> None:
        self.assertEqual(parse_days("۳۰"), 30)
        self.assertEqual(parse_adjust_amount("۵۰٬۰۰۰", low=1, high=10**9, label="مبلغ"), 50000)

    def test_manual_amount_out_of_range_is_refused(self) -> None:
        with self.assertRaises(ManualAdjustError):
            parse_adjust_amount("۰", low=1, high=100, label="مبلغ")
        with self.assertRaises(ManualAdjustError):
            parse_adjust_amount("x", low=1, high=100, label="مبلغ")


if __name__ == "__main__":
    unittest.main()
