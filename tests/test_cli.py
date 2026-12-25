"""Runs the LUnit operation through LabVIEWCLI and checks its exit codes, output and reports.

Runs the source in this repository, not an installed LUnit CLI. Needs LabVIEW, LabVIEWCLI and LUnit
with its examples. The environment variables LabVIEWPath and LabVIEWPort select the LabVIEW to use.

  python tests/test_cli.py
"""
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

SOURCE = pathlib.Path(__file__).resolve().parent.parent / "source"
LABVIEW = os.environ.get("LabVIEWPath", "")
PORT = os.environ.get("LabVIEWPort", "")
TIMEOUT = 300  # seconds for one call, including a cold start of LabVIEW


def find_examples():
    if not LABVIEW:
        sys.exit("Set the environment variable LabVIEWPath to the LabVIEW executable.")
    folder = pathlib.Path(LABVIEW).parent / "examples" / "Astemes" / "LUnit" / "Basic Example"
    if not folder.is_dir():
        sys.exit(f"LUnit's examples are not installed: {folder}")
    return folder


def run_lunit(*arguments):
    """Returns the exit code and the console output of one call."""
    # The class in the source is named LUnitCLI. The build renames it to LUnit.
    command = ["LabVIEWCLI", "-OperationName", "LUnitCLI", "-AdditionalOperationDirectory", str(SOURCE),
               "-LabVIEWPath", LABVIEW, *map(str, arguments), "-LogToConsole", "TRUE"]
    if PORT:
        command += ["-PortNumber", PORT]
    if sys.platform != "win32":
        command.append("-Headless")  # must be last
    # A file, because LabVIEW inherits the output and stays open, so a pipe would never close.
    with tempfile.TemporaryFile() as output:
        code = subprocess.run(command, stdout=output, stderr=subprocess.STDOUT, timeout=TIMEOUT).returncode
        output.seek(0)
        return code, output.read().decode("utf-8", "replace").replace("\r\n", "\n")


class LUnitOperation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.examples = find_examples()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.report = pathlib.Path(folder.name).resolve() / "report.xml"

    def run_case(self, *arguments, succeeds):
        code, output = run_lunit(*arguments)
        self.assertEqual(code == 0, succeeds, output)
        return output

    def results(self):
        cases = ET.parse(self.report).getroot().iter("testcase")
        return {case.get("name"): case.get("status") for case in cases}

    def test_passing_tests(self):
        path = self.examples / "Passing Test Case" / "Passing Test Case.lvclass"
        self.run_case("-Path", path, "-ReportPath", self.report, succeeds=True)
        self.assertEqual(self.results(), {"Test Passing.vi": "Passed"})

    def test_failing_tests_are_reported_but_do_not_fail_the_call(self):
        path = self.examples / "Failing Test Case" / "Failing Test Case.lvclass"
        output = self.run_case("-ProjectPath", path, "-ReportPath", self.report, succeeds=True)
        self.assertIn("Failing Test Case.lvclass:Test Failing.vi: Failed", output)
        self.assertEqual(self.results(), {"Test Failing.vi": "Failed"})

    def test_all_arguments(self):
        self.run_case("-Path", self.examples, "-ReportPath", self.report, "-Parallel", "True",
                      "-TestRunners", "1", "-ClearIndex", "FALSE", "-CustomReports", "XML Report", succeeds=True)
        self.assertGreater(len(self.results()), 5)

    def test_unknown_argument(self):
        output = self.run_case("-Path", self.examples, "-ReportPath", self.report, "-ClearIndx", "FALSE",
                               succeeds=False)
        self.assertIn("Error -350051: ", output)
        self.assertIn("Unknown argument: -ClearIndx.", output)
        self.assertNotIn("Meaning:", output)
        self.assertFalse(self.report.exists())

    def test_path_is_required(self):
        output = self.run_case("-ReportPath", self.report, succeeds=False)
        self.assertIn("Error -350050: ", output)

    def test_error_is_explained(self):
        output = self.run_case("-Path", self.report.parent / "missing.lvproj", "-ReportPath", self.report,
                               succeeds=False)
        self.assertIn("Error 7: ", output)
        self.assertRegex(output, r"Meaning: .*File not found")
        for tag in ("<APPEND>", "<ERR>", "<b>", "</b>"):
            self.assertNotIn(tag, output)

    def test_help(self):
        output = self.run_case("-Help", succeeds=True)
        for argument in ("-Path", "-ReportPath", "-Parallel", "-TestRunners", "-ClearIndex", "-CustomReports"):
            self.assertIn(argument, output)


if __name__ == "__main__":
    unittest.main(verbosity=2)
