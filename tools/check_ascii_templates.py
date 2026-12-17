#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gate: .cmd/.vbs templates must be ASCII-only.

zh-CN Windows parses batch files as GBK, so any byte >= 0x80 becomes a
command. We check raw bytes, NOT text and NOT '[^ -~]': the checkout applies
`.gitattributes` `eol=crlf`, so every .cmd/.vbs carries CR (0x0D). CR is ASCII
and must not trip the gate -- an earlier grep '[^ -~]' version false-alarmed
on CI while passing locally (local files were LF), a classic two-number
mismatch caused by line-ending conversion.

Run with --selftest to verify the gate's own boundaries (needs to fail on
real non-ASCII, must pass on CRLF). Standard library only.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_DIRS = [ROOT / "templates"]


def iter_templates():
    for d in TEMPLATE_DIRS:
        if d.exists():
            yield from sorted(d.rglob("*.cmd"))
            yield from sorted(d.rglob("*.vbs"))


def non_ascii_offsets(data: bytes) -> list[int]:
    """Byte offsets of genuine non-ASCII (bytes >= 0x80). CR/LF are ASCII."""
    return [i for i, b in enumerate(data) if b >= 0x80]


def check_files() -> int:
    errors: list[str] = []
    files = list(iter_templates())
    for f in files:
        bad = non_ascii_offsets(f.read_bytes())
        if bad:
            errors.append(f"{f.relative_to(ROOT)}: {len(bad)} non-ASCII byte(s) at offset {bad[:5]}")
    if errors:
        print("Non-ASCII bytes in templates (must be ASCII-only):")
        for e in errors:
            print("  -", e)
        return 1
    print(f"OK: {len(files)} template scripts are ASCII-only")
    return 0


def selftest() -> int:
    """Prove the gate can fail, and that CRLF is not mistaken for non-ASCII."""
    cases = [
        ("pure ASCII + LF", b"@echo off\nrem ok\n", False),
        ("pure ASCII + CRLF", b"@echo off\r\nrem ok\r\n", False),
        ("real UTF-8 Chinese + CRLF", "@echo off\r\nrem 中文\r\n".encode("utf-8"), True),
        ("single 0x80 byte", b"rem \x80\n", True),
    ]
    ok = True
    for name, data, expect_hit in cases:
        hit = bool(non_ascii_offsets(data))
        passed = hit == expect_hit
        ok &= passed
        print(f"  [{'ok' if passed else 'FAIL'}] {name}: hit={hit} expected={expect_hit}")
    return 0 if ok else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    sys.exit(check_files())
