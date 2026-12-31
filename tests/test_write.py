"""Writes that fail for a moment are done again, and only those. python tests/test_write.py"""
import pathlib
import sys
import unittest
from collections import namedtuple
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / "db"))
import connection  # noqa: E402
from cassandra import InvalidRequest, OperationTimedOut  # noqa: E402

Result = namedtuple("Result", "success result_or_exc")


class Writes(unittest.TestCase):
    def run_with(self, answers):
        calls = []

        def fake(session, todo, **_):
            calls.append(list(todo))
            return [Result(e is None, e) for e in answers[len(calls) - 1]]
        with mock.patch.object(connection, "execute_concurrent", fake), mock.patch("builtins.print"):
            try:
                connection.write_all(None, ["a", "b", "c"], pause=0)
            except Exception as e:
                return calls, type(e)
        return calls, None

    def test_only_the_failed_write_is_done_again(self):
        self.assertEqual(self.run_with([[None, OperationTimedOut(), None], [None]]), ([["a", "b", "c"], ["b"]], None))

    def test_it_stops_after_four_tries(self):
        calls, error = self.run_with([[OperationTimedOut()] * 3] * 4)
        self.assertEqual((len(calls), error), (4, OperationTimedOut))

    def test_a_wrong_request_is_not_repeated(self):
        calls, error = self.run_with([[None, InvalidRequest("x"), None]])
        self.assertEqual((len(calls), error), (1, InvalidRequest))


if __name__ == "__main__":
    unittest.main()
