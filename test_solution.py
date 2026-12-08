"""Проверки кода непосредственно из ноутбука.

Для запуска достаточно стандартной библиотеки Python.
"""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent
notebook = json.loads((ROOT / "MVP_1_solution.ipynb").read_text(encoding="utf-8"))
sources = ["".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == "code"]
for source in sources:
    if 'class Experiment:' in source:
        exec(compile(source, "notebook:simulation", "exec"), globals())
    if 'def read_experiments(' in source:
        # Функции отображения таблиц для этих тестов не нужны.
        source = source[:source.index("from IPython.display")]
        exec(compile(source, "notebook:csv", "exec"), globals())
    if "class NotebookTests(unittest.TestCase):" in source:
        source = source[:source.index("suite = unittest.defaultTestLoader")]
        exec(compile(source, "notebook:tests", "exec"), globals())

# Подключаем независимые проверки календаря, формул и шума.
extra = (ROOT / "independent_checks.py").read_text(encoding="utf-8")
extra = extra.replace("from simulator import Experiment, add_months, baseline, full_months, simulate", "")
extra = extra.split('if __name__ == "__main__":')[0]
exec(compile(extra, "independent_checks.py", "exec"), globals())

class InputCsvTests(unittest.TestCase):
    def save_parameters(self, path, changes=None):
        row = dict(n_gen=1, generation_date="31.01.2024", rep_date="31.07.2024",
                   func_type="log", a0=.008, a1=.003, a2=None, b=None, c=.15)
        row.update(changes or {})
        with path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=INPUT_FIELDS)
            writer.writeheader()
            writer.writerow(row)
        return row

    def test_parameters_csv_roundtrip(self):
        """Сохранённые параметры восстанавливают тот же эксперимент и результат."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "parameters.csv"
            row = self.save_parameters(path)
            expected = experiments_from_matrix([row])
            actual = read_experiments(path)
            self.assertEqual(actual, expected)
            self.assertEqual(simulate(actual, 42), simulate(expected, 42))

    def test_invalid_parameters_csv(self):
        """Ошибочные числа, даты, типы кривых и строки CSV отклоняются."""
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "parameters.csv"
            for changes in [dict(n_gen="1.5"), dict(c="nan"), dict(c=-1),
                            dict(generation_date="31.02.2024"), dict(a2=.1),
                            dict(func_type="power"), dict(a0="ошибка")]:
                with self.subTest(changes=changes):
                    self.save_parameters(path, changes)
                    with self.assertRaises(ValueError):
                        read_experiments(path)
            for content in ["wrong,header\n", ",".join(INPUT_FIELDS) + "\n",
                            ",".join(INPUT_FIELDS) + "\n1,31.01.2024\n"]:
                path.write_text(content, encoding="utf-8")
                with self.assertRaises(ValueError):
                    read_experiments(path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
