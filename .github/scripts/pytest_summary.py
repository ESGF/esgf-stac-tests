"""Summarise a pytest JUnit XML file for the Slack notification.

Writes two single-line outputs to $GITHUB_OUTPUT. Each value is a JSON string,
which is also a valid YAML double-quoted scalar, so it can be dropped into the
Slack payload without any extra quoting or escaping.

    summary  e.g. "3 failed, 12 passed, 1 skipped in 40.2s"
    message  mrkdwn: the summary plus a code block listing failed tests
"""
import json
import os
import sys
import xml.etree.ElementTree as ET

MAX_LISTED = 10
MAX_LINE = 150


def slack_escape(text: str) -> str:
    # Slack mrkdwn control characters; also keep our own code fence intact.
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return text.replace("```", "'''")


def summarise(path: str) -> tuple[str, str]:
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError):
        msg = "pytest did not produce a readable results file"
        return msg, msg

    suites = [root] if root.tag == "testsuite" else list(root.iter("testsuite"))
    total = sum(int(s.get("tests", 0)) for s in suites)
    failures = sum(int(s.get("failures", 0)) for s in suites)
    errors = sum(int(s.get("errors", 0)) for s in suites)
    skipped = sum(int(s.get("skipped", 0)) for s in suites)
    seconds = sum(float(s.get("time", 0)) for s in suites)
    passed = total - failures - errors - skipped

    parts = [
        f"{n} {label}"
        for n, label in (
            (failures, "failed"),
            (errors, "errors"),
            (passed, "passed"),
            (skipped, "skipped"),
        )
        if n
    ]
    summary = f"{', '.join(parts) or 'no tests ran'} in {seconds:.1f}s"

    bad = []
    for case in root.iter("testcase"):
        problem = case.find("failure")
        kind = "FAILED"
        if problem is None:
            problem = case.find("error")
            kind = "ERROR"
        if problem is None:
            continue
        name = f"{case.get('classname', '')}::{case.get('name', '')}".strip(":")
        reason = (problem.get("message") or "").strip().splitlines()
        line = f"{kind} {name}" + (f" - {reason[0]}" if reason else "")
        bad.append(line if len(line) <= MAX_LINE else line[: MAX_LINE - 1] + "…")

    message = f"`{summary}`"
    if bad:
        shown = "\n".join(bad[:MAX_LISTED])
        if len(bad) > MAX_LISTED:
            shown += f"\n…and {len(bad) - MAX_LISTED} more"
        message += f"\n```{slack_escape(shown)}```"
    return summary, message


def main() -> None:
    summary, message = summarise(sys.argv[1] if len(sys.argv) > 1 else "results.xml")
    out = os.environ.get("GITHUB_OUTPUT")
    lines = f"summary={json.dumps(summary)}\nmessage={json.dumps(message)}\n"
    if out:
        with open(out, "a") as fh:
            fh.write(lines)
    else:
        print(lines, end="")


if __name__ == "__main__":
    main()
