"""Run the Bricks' tests and compare the failures with known-failures.txt (Claude).

    python3 tools/check_known_failures.py           # check
    python3 tools/check_known_failures.py --write   # rewrite the list from this run

The Bricks are kept as DeepSeek wrote them, and some of their own tests fail.
known-failures.txt lists those tests, one id per line. The check passes only if
this run fails exactly those tests: a new failure, or a listed test that now
passes, both fail the check, so the list always says what is true. A repair
removes its tests from the list in the same change.
"""
import os
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIST = os.path.join(ROOT, "known-failures.txt")


def failing():
    report = os.path.join(ROOT, ".pytest-report.xml")
    subprocess.run([sys.executable, "-m", "pytest", "-q", f"--junitxml={report}"], cwd=ROOT,
                   stdout=subprocess.DEVNULL)
    failed, total = set(), 0
    for case in ET.parse(report).getroot().iter("testcase"):
        total += 1
        if case.find("failure") is not None or case.find("error") is not None:
            failed.add(f"{case.get('classname').replace('.', '/')}.py::{case.get('name')}")
    os.remove(report)
    return failed, total


def main():
    failed, total = failing()
    if "--write" in sys.argv:
        with open(LIST, "w") as f:
            f.write("".join(f"{t}\n" for t in sorted(failed)))
        print(f"{len(failed)} of {total} tests fail; list written")
        return 0
    known = {l.strip() for l in open(LIST) if l.strip()}
    new, fixed = sorted(failed - known), sorted(known - failed)
    for t in new:
        print("new failure:", t)
    for t in fixed:
        print("now passes, remove from known-failures.txt:", t)
    print(f"{total - len(failed)} of {total} tests pass; {len(failed)} fail, all {'known' if not new else 'not known'}")
    return 1 if new or fixed else 0


if __name__ == "__main__":
    sys.exit(main())
