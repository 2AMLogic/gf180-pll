"""`read_csv_rows` must close the CSV it reads (#1145).

`sim/vco-tuning-range/testbench/_numeric.py`'s `read_csv_rows` feeds
`csv.DictReader` from a generator over a bare ``open(path)``, so the handle is
released only when the generator is garbage-collected. That is invisible from
the analyzers' own command line (CPython ignores ``ResourceWarning`` by
default), but the harness unit-test suite runs with default warnings enabled,
so the moment an in-process test calls the helper the run prints an
unclosed-file ``ResourceWarning``.

These tests call the helper directly on a temporary file and pin what makes the
fix complete: no ``ResourceWarning`` names the input, the handle is closed by
the time the helper returns, and it is closed as well when the reader raises
mid-file. The returned rows are pinned too, because the fix re-indents the
reader: ``#`` lines are still skipped wherever they appear and the rows keep
their order and their string values.

Runs in the harness unit-test suite (`sim/selftest.sh` stage 1): no PDK, no
ngspice, no network.
"""

from __future__ import annotations

import contextlib
import csv
import gc
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

SIM_DIR = Path(__file__).resolve().parents[1]
TESTBENCH = SIM_DIR / "vco-tuning-range" / "testbench"

sys.path.insert(0, str(SIM_DIR))
from harness.derived import load_module  # noqa: E402

_numeric = load_module(TESTBENCH / "_numeric.py")

#: The `run.sh` CSV shape: a leading provenance comment, a header, and a
#: comment that may also appear between rows.
SAMPLE = "# run\nx,y\n1,2\n# comment\n3,4\n"
EXPECTED = [{"x": "1", "y": "2"}, {"x": "3", "y": "4"}]


class ReadCsvRows(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "sample.csv"
        self.path.write_text(SAMPLE)

    @contextlib.contextmanager
    def recording_opens(self):
        """Yield the list of real file handles ``open`` returns inside the block."""
        opened = []
        real_open = open

        def recording_open(*args, **kwargs):
            handle = real_open(*args, **kwargs)
            opened.append(handle)
            return handle

        with mock.patch("builtins.open", recording_open):
            yield opened

    def read_capturing_warnings(self, path):
        """``(rows, warnings)`` from one call, with ``ResourceWarning`` forced on."""
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", ResourceWarning)
            rows = _numeric.read_csv_rows(path)
            gc.collect()
        return rows, [w for w in caught if str(path) in str(w.message)]

    def test_rows_keep_order_values_and_comment_skipping(self):
        self.assertEqual(_numeric.read_csv_rows(self.path), EXPECTED)

    def test_handle_is_closed_and_no_warning_on_return(self):
        with self.recording_opens() as opened:
            rows, leaked = self.read_capturing_warnings(self.path)
        self.assertEqual(rows, EXPECTED)
        self.assertEqual(len(opened), 1, opened)
        self.assertTrue(
            opened[0].closed,
            "the CSV handle is still open after read_csv_rows returned",
        )
        self.assertEqual(leaked, [], "read_csv_rows leaked its input handle")

    def test_handle_is_closed_when_the_reader_raises(self):
        self.path.write_text("x,y\n%s,2\n" % ("9" * (csv.field_size_limit() + 1)))
        with self.recording_opens() as opened, self.assertRaises(csv.Error):
            _numeric.read_csv_rows(self.path)
        self.assertEqual(len(opened), 1, opened)
        self.assertTrue(
            opened[0].closed,
            "the CSV handle is still open after the reader raised",
        )


if __name__ == "__main__":
    unittest.main()
