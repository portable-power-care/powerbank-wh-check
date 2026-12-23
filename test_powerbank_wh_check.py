"""Meaningful offline checks: exactness, boundaries, CSV failure modes and CLI exits."""
import csv
from decimal import Decimal, localcontext
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest

import powerbank_wh_check as tool

BASE = Path(__file__).resolve().parent
HEADER = ','.join(tool.FIELDS) + '\n'


class ArithmeticTests(unittest.TestCase):
    def test_official_formula_examples(self):
        for mah, volts, expected in [('10000', '3.7', '37'), ('20000', '3.7', '74')]:
            with self.subTest(mah=mah):
                self.assertEqual(tool.calculate_wh(mah, volts), Decimal(expected))

    def test_comma_voltage_and_whitespace(self):
        self.assertEqual(tool.calculate_wh(' 10000 ', ' 3,7 '), Decimal('37'))

    def test_decimal_capacity_and_thousands_separators_rejected(self):
        for value in ['20,000', '20.000', '10,000.0', '10 000', '1_000', '10000.5']:
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'whole number'):
                tool.calculate_wh(value, '3.7')

    def test_missing_and_non_finite_input_rejected(self):
        for value in ['', ' ', 'NaN', 'Infinity', '-1', '+1', '1e4', '.5', '3.', '1/2', '3 V', '１２', '0x10']:
            for field in ['capacity_mah', 'nominal_voltage_v']:
                with self.subTest(value=value, field=field), self.assertRaises(ValueError):
                    tool.parse_positive(value, field)

    def test_zero_rejected(self):
        for field, value in [('capacity_mah', '0'), ('nominal_voltage_v', '0.00000000')]:
            with self.assertRaisesRegex(ValueError, 'greater than zero'):
                tool.parse_positive(value, field)

    def test_length_and_precision_limits(self):
        for value, field in [('1234567890123', 'capacity_mah'), ('1.123456789', 'nominal_voltage_v'), ('1,000.0', 'nominal_voltage_v')]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                tool.parse_positive(value, field)

    def test_tiny_fraction_is_not_rounded_to_zero(self):
        self.assertEqual(tool.decimal_text(tool.calculate_wh('1', '0.00000001')), '0.00000000001')

    def test_large_product_is_exact_under_low_global_precision(self):
        with localcontext() as context:
            context.prec = 4
            actual = tool.calculate_wh('999999999999', '999999999999.99999999')
        self.assertEqual(actual, Decimal('999999999998999999990.00000000001'))

    def test_thresholds_and_neighbors(self):
        for wh, expected in [('99.99999999999', '<100 Wh'), ('100', '100–160 Wh (inclusive; mathematical group only)'), ('100.00000000001', '100–160 Wh (inclusive; mathematical group only)'), ('159.99999999999', '100–160 Wh (inclusive; mathematical group only)'), ('160', '100–160 Wh (inclusive; mathematical group only)'), ('160.00000000001', '>160 Wh')]:
            with self.subTest(wh=wh):
                self.assertEqual(tool.energy_group(Decimal(wh)), expected)

    def test_calculated_exact_thresholds(self):
        self.assertTrue(tool.energy_group(tool.calculate_wh('100000', '1')).startswith('100–160'))
        self.assertTrue(tool.energy_group(tool.calculate_wh('160000', '1')).startswith('100–160'))

    def test_group_rejects_invalid_energy(self):
        for value in ['0', '-1', 'NaN', 'Infinity']:
            with self.subTest(value=value), self.assertRaises(ValueError):
                tool.energy_group(Decimal(value))

    def test_fixed_decimal_formatting(self):
        for value, expected in [('1000', '1000'), ('37.000', '37'), ('0.001000', '0.001'), ('1E+10', '10000000000')]:
            self.assertEqual(tool.decimal_text(Decimal(value)), expected)


class CsvTests(unittest.TestCase):
    def inspect(self, body):
        return tool.inspect_csv(io.StringIO(body, newline=''))

    def test_example_file(self):
        with (BASE / 'examples/batteries.csv').open(encoding='utf-8-sig', newline='') as stream:
            report = tool.inspect_csv(stream)
        self.assertEqual([row['energy_wh'] for row in report['rows']], ['37', '74'])
        self.assertEqual(report['invalid_rows'], 0)

    def test_quoted_comma_voltage(self):
        report = self.inspect(HEADER + 'example,10000,"3,7"\n')
        self.assertEqual(report['rows'][0]['energy_wh'], '37')

    def test_quoted_capacity_thousands_not_misread(self):
        report = self.inspect(HEADER + 'example,"20,000",3.7\n')
        self.assertEqual(report['invalid_rows'], 1)
        self.assertNotIn('energy_wh', report['rows'][0])

    def test_unquoted_comma_and_wrong_column_count(self):
        report = self.inspect(HEADER + 'x,20,000,3.7\ny,10000\n')
        self.assertEqual(report['invalid_rows'], 2)

    def test_missing_fields(self):
        report = self.inspect(HEADER + ',10000,3.7\nx,,3.7\ny,10000,\n')
        self.assertEqual(report['invalid_rows'], 3)

    def test_duplicate_identifier(self):
        report = self.inspect(HEADER + 'x,10000,3.7\nx,20000,3.7\n')
        self.assertEqual(report['valid_rows'], 1)
        self.assertEqual(report['invalid_rows'], 1)
        self.assertIn('duplicate', report['rows'][1]['error'])

    def test_header_and_no_rows_rejected(self):
        for body in ['', HEADER, 'capacity_mah,battery_id,nominal_voltage_v\nx,1,1\n', 'battery_id,capacity_mah\nx,1\n']:
            with self.subTest(body=body), self.assertRaises(ValueError):
                self.inspect(body)

    def test_bom_and_crlf(self):
        report = self.inspect('\ufeff' + HEADER.replace('\n', '\r\n') + 'x,10000,3.7\r\n')
        self.assertEqual(report['rows'][0]['energy_wh'], '37')
        self.assertEqual(report['rows'][0]['line'], 2)

    def test_blank_physical_lines_ignored(self):
        report = self.inspect(HEADER + '\n\nx,10000,3.7\n\n')
        self.assertEqual(report['valid_rows'], 1)
        self.assertEqual(report['invalid_rows'], 0)
        self.assertEqual(report['rows'][0]['line'], 4)
        with self.assertRaisesRegex(ValueError, 'no battery rows'):
            self.inspect(HEADER + '\n\n')

    def test_quoted_id_not_executable(self):
        report = self.inspect(HEADER + '"battery, one",10000,3.7\n')
        self.assertEqual(report['rows'][0]['battery_id'], 'battery, one')

    def test_long_or_control_id_rejected(self):
        for value in ['x' * 81, 'a\tb']:
            with self.subTest(value=value):
                self.assertEqual(self.inspect(HEADER + value + ',10000,3.7\n')['invalid_rows'], 1)

    def test_malformed_quote_rejected(self):
        with self.assertRaises(csv.Error):
            self.inspect(HEADER + '"unfinished,10000,3.7\n')

    def test_mixed_rows_preserve_success_and_error(self):
        report = self.inspect(HEADER + 'ok,10000,3.7\nmissing,,3.7\n')
        self.assertEqual((report['valid_rows'], report['invalid_rows']), (1, 1))
        self.assertEqual(report['rows'][0]['energy_wh'], '37')
        self.assertIn('not flight clearance', report['notice'])


class CliTests(unittest.TestCase):
    def run_cli(self, body):
        return subprocess.run([sys.executable, '-B', str(BASE / 'powerbank_wh_check.py'), '-'], input=body, capture_output=True, text=True, encoding='utf-8')

    def test_success_stdout_json(self):
        result = self.run_cli(HEADER + 'x,10000,3.7\n')
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)['rows'][0]['energy_wh'], '37')
        self.assertEqual(result.stderr, '')

    def test_invalid_row_exit_one(self):
        result = self.run_cli(HEADER + 'x,,3.7\n')
        self.assertEqual(result.returncode, 1)
        self.assertEqual(json.loads(result.stdout)['invalid_rows'], 1)

    def test_fatal_input_exit_two(self):
        result = self.run_cli('bad-header\n')
        self.assertEqual(result.returncode, 2)
        self.assertIn('header', json.loads(result.stderr)['error'])
        self.assertEqual(result.stdout, '')

    def test_missing_path_exit_two(self):
        result = subprocess.run([sys.executable, '-B', str(BASE / 'powerbank_wh_check.py'), str(BASE / 'examples/file-that-does-not-exist.csv')], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('error', json.loads(result.stderr))


if __name__ == '__main__':
    unittest.main()
