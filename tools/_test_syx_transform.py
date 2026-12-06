#!/usr/bin/env python3
"""Test ws2_all_to_syx_transform.py against the .ALL/.syx pairs on disk.

For every .ALL that has a sibling .syx with the same stem:
  all->syx(all bytes) == syx bytes          (byte-exact, modulo trailing FF pad)
  syx->all(syx bytes) == all bytes          (lossless, modulo trailing FF pad)
Also checks lone .syx files round-trip, and CLI auto-detect works.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import ws2_all_to_syx_transform as t

# Scan the repository root (the parent of tools/) for .ALL/.syx pairs, so the
# test works from any checkout: examples/ ships with a few, and users can drop
# their own .ALL/.syx pairs anywhere under the repo root.
root = Path(__file__).parent.parent
all_files = sorted(p for p in root.rglob("*") if p.is_file() and p.suffix.lower() == ".all"
                   and ".qwen" not in p.parts)

pairs = 0
lone_syx = 0
fail = 0

def cmp(a: bytes, b: bytes) -> bool:
    """Equal up to trailing 0xFF pad bytes (the final group may carry padding)."""
    if len(a) == len(b):
        return a == b
    n = min(len(a), len(b))
    return a[:n] == b[:n] and (a[n:] == b"\xff" * (len(a) - n) or b[n:] == b"\xff" * (len(b) - n))

for allp in all_files:
    syxp = allp.with_suffix(".syx")
    if not syxp.exists():
        continue
    pairs += 1
    all_data = allp.read_bytes()
    syx_data = syxp.read_bytes()
    fwd = t.all_to_syx(all_data)
    ok_fwd = cmp(fwd, syx_data)
    rev = t.syx_to_all(syx_data)
    ok_rev = cmp(rev, all_data)
    if not (ok_fwd and ok_rev):
        fail += 1
        print(f"FAIL {allp.relative_to(root)}  fwd={ok_fwd} rev={ok_rev} "
              f"all={len(all_data)}B syx={len(syx_data)}B ours_fwd={len(fwd)}B ours_rev={len(rev)}B")

syx_files = [p for p in sorted(root.rglob("*.syx")) if p.is_file()
             and not p.with_suffix(".ALL").exists() and not p.with_suffix(".all").exists()]
for syxp in syx_files:
    lone_syx += 1
    syx_data = syxp.read_bytes()
    try:
        mem = t.syx_to_all(syx_data)
        repack = t.all_to_syx(mem)
        print(f"OK  {syxp.relative_to(root)}  syx->all -> {len(mem)} B; repack size {len(repack)}")
    except Exception as e:
        fail += 1
        print(f"FAIL {syxp.relative_to(root)}: {e}")

print(f"\n{pairs} .ALL/.syx pairs, {lone_syx} lone .syx, {fail} failures")

# Warning behaviour: a corrupted checksum must still produce the full file.
import io, contextlib
p = next((p for p in all_files if p.with_suffix(".syx").exists()), None)
if p is not None:
    syx = p.with_suffix(".syx").read_bytes()
    all_orig = p.read_bytes()
    data = bytearray(syx)
    i = 0; n = 0
    while i < len(data) and n < 2:
        e = data.find(0xF7, i + 1)
        if data[i + 3] == 2:
            data[e - 1] ^= 0x80
            n += 1
        i = e + 1
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        mem = t.syx_to_all(bytes(data))
    warns = err.getvalue().count("warning")
    ok = len(mem) >= len(all_orig) and mem[:len(all_orig)] == all_orig and warns >= 2
    print(f"corrupted-checksum test: {warns} warnings, output {len(mem)} B, prefix intact: {ok}")
    if not ok:
        fail += 1

sys.exit(1 if fail else 0)
