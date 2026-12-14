"""Report rows of the AICS v2 tests: Row, write_rows and summarize (as in Frame_Work_PLX3N's scenario_runner).

Scenarios (one GUI run per port or method) will be added here when a v2 test needs them.
"""

from dataclasses import dataclass

from Frame_Work_AICS2.helpers.report_helper import TestReport


@dataclass
class Row:
    test_case_id: str
    name: str
    expected_output: str
    passed: bool = False
    output: str = ""
    remarks: str = "Test did not complete."
    done: bool = False

    def finish(self, passed, output):
        self.passed = passed
        self.output = output
        self.remarks = "Passed." if passed else "At least one check failed."
        self.done = True

    def fail(self, remarks, output=""):
        self.passed = False
        self.output = output
        self.remarks = remarks
        self.done = True


def write_rows(rows, fatal_error=None):
    """Write every row (a dict by id) to the report, in id order.

    Rows that never finished get ``fatal_error`` appended to their output.
    """
    report = TestReport()
    for row_id in sorted(rows):
        row = rows[row_id]
        output = row.output
        if not row.done and fatal_error:
            output = f"{output}\n{fatal_error}".strip()
        report.add_result(
            test_case_id=row.test_case_id,
            name=row.name,
            passed=row.passed,
            output=output,
            remarks=row.remarks,
            expected_output=row.expected_output,
        )


def summarize(rows):
    """Print how many rows passed; return the exit code (0 if all passed)."""
    failed = [row_id for row_id in sorted(rows) if not rows[row_id].passed]
    print(f"\n{len(rows) - len(failed)} of {len(rows)} rows passed.", flush=True)
    if failed:
        print("Failed rows: " + ", ".join(failed), flush=True)
    return 1 if failed else 0
