"""Независимые проверки формул, календаря и распределения шума с фиксированными seed."""

from collections import Counter
from datetime import date, datetime, timedelta
from decimal import Decimal, localcontext
import math
import random
import statistics
import unittest

from simulator import Experiment, add_months, baseline, full_months, simulate


def last_day(year, month):
    """Независимый расчёт конца месяца: вычесть день из начала следующего месяца."""
    following = date(year + 1, 1, 1) if month == 12 else date(year, month + 1, 1)
    return (following - timedelta(days=1)).day


def anniversary(start, offset):
    """Перебирать месяцы последовательно, затем выбрать исходный день."""
    year, month = start.year, start.month
    for _ in range(offset):
        if month == 12:
            year, month = year + 1, 1
        else:
            month += 1
    end = last_day(year, month)
    day = end if start.day == last_day(start.year, start.month) else min(start.day, end)
    return date(year, month, day)


def brute_age(start, report):
    if report < start:
        return -1
    offset = 0
    while anniversary(start, offset + 1) <= report:
        offset += 1
    return offset


def exp(**changes):
    values = dict(n_gen=1, generation_date=date(2020, 1, 31),
                  rep_date=date(2021, 1, 31), func_type="power",
                  a0=0.01, a1=0.001, a2=0.0001, b=1.5, c=0.2)
    return Experiment(**(values | changes))


class IndependentCalendarTests(unittest.TestCase):
    def test_calendar_shift_against_enumeration(self):
        rng = random.Random(20261208)
        for _ in range(1200):
            year, month = rng.randrange(1900, 2101), rng.randrange(1, 13)
            start = date(year, month, rng.randrange(1, last_day(year, month) + 1))
            offset = rng.randrange(0, 121)
            with self.subTest(start=start, offset=offset):
                self.assertEqual(add_months(start, offset), anniversary(start, offset))

    def test_full_months_against_brute_anniversaries(self):
        rng = random.Random(150125)
        for _ in range(500):
            start = date(1999, 1, 1) + timedelta(days=rng.randrange(0, 9000))
            report = start + timedelta(days=rng.randrange(-40, 2500))
            with self.subTest(start=start, report=report):
                self.assertEqual(full_months(start, report), brute_age(start, report))

    def test_all_month_ends_in_leap_centuries(self):
        # 1900 и 2100 годы не високосные, а 2000 год — високосный.
        for year in (1900, 2000, 2100):
            for month in range(1, 13):
                start = date(year, month, last_day(year, month))
                for offset in (1, 2, 12, 13):
                    with self.subTest(start=start, offset=offset):
                        target = add_months(start, offset)
                        self.assertEqual(target, anniversary(start, offset))
                        self.assertEqual(target.day, last_day(target.year, target.month))

    def test_random_simulation_observation_keys_against_oracle(self):
        rng = random.Random(2468)
        for _ in range(50):
            start = date(2019, 1, 1) + timedelta(days=rng.randrange(1500))
            report = start + timedelta(days=rng.randrange(0, 1800))
            experiment = exp(n_gen=rng.randrange(1, 15), generation_date=start,
                             rep_date=report)
            expected = []
            for vintage_index in range(experiment.n_gen):
                vintage = anniversary(start, vintage_index)
                expected.extend((vintage, age) for age in range(4, brute_age(vintage, report) + 1))
            rows = simulate([experiment], seed=123)
            actual = [(datetime.strptime(row["generation_date"], "%d.%m.%Y").date(), row["t"])
                      for row in rows]
            self.assertEqual(actual, expected)
            self.assertEqual(len(actual), len(set(actual)))


class IndependentNumericalTests(unittest.TestCase):
    def test_power_against_high_precision_decimal(self):
        rng = random.Random(1212)
        with localcontext() as context:
            context.prec = 50
            for _ in range(200):
                coefficients = [rng.randrange(1, 1000) / 100000 for _ in range(3)]
                exponent, age = rng.randrange(-3, 5), rng.randrange(4, 101)
                experiment = exp(a0=coefficients[0], a1=coefficients[1],
                                 a2=coefficients[2], b=exponent)
                a0, a1, a2 = [Decimal(str(value)) for value in coefficients]
                expected = float(a2 * Decimal(age) ** exponent + a1 * Decimal(age) + a0)
                self.assertTrue(math.isclose(baseline(experiment, age), expected, rel_tol=2e-15))

    def test_log_against_high_precision_decimal(self):
        rng = random.Random(3434)
        with localcontext() as context:
            context.prec = 50
            for _ in range(200):
                a0, a1 = rng.randrange(1, 1000) / 100000, rng.randrange(1, 1000) / 100000
                age = rng.randrange(4, 10000)
                experiment = exp(func_type="log", a0=a0, a1=a1, a2=None, b=None)
                expected = float(Decimal(str(a1)) * Decimal(age).ln() + Decimal(str(a0)))
                self.assertTrue(math.isclose(baseline(experiment, age), expected, rel_tol=2e-15))

    def test_uniform_noise_moments_bins_and_lag(self):
        # Более 25 000 значений шума при постоянной h и фиксированном seed.
        # Проверяем воспроизводимые свойства выборки; это не доказательство независимости.
        experiment = exp(generation_date=date(1900, 1, 31), rep_date=date(4000, 1, 31),
                         a0=0.02, a1=0, a2=0, c=0.4)
        rows = simulate([experiment], seed=20261208)
        values = [row["r"] / 0.008 for row in rows]
        self.assertGreater(len(values), 25000)
        self.assertTrue(all(-1 <= value <= 1 for value in values))
        self.assertLess(abs(statistics.mean(values)), 0.02)
        self.assertLess(abs(statistics.pvariance(values) - 1 / 3), 0.015)
        bins = Counter(min(9, int((value + 1) * 5)) for value in values)
        expected = len(values) / 10
        tolerance = 6 * math.sqrt(len(values) * 0.1 * 0.9)
        self.assertEqual(set(bins), set(range(10)))
        for count in bins.values():
            self.assertLess(abs(count - expected), tolerance)
        self.assertLess(abs(statistics.correlation(values[:-1], values[1:])), 0.03)


if __name__ == "__main__":
    unittest.main()
