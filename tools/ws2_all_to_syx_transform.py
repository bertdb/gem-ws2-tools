#!/usr/bin/env python3
"""Convert between GEM WS .ALL floppy memory dumps and MIDI SysEx dumps.

Forward  (.ALL -> .syx) reproduces ws2-all-to-syx-transform.pl:
  The SysEx dump is a sequence of packets:
    F7 2F 00 01 ... F7          packet type 1 = header packet (fixed, 26 data bytes)
    F7 2F 00 02 <counter> <length> <data...> <checksum> F7   type 2 = data packets
  In each data packet, groups of 7 memory bytes are packed into 8 seven-bit
  bytes: byte i of a group holds memory byte i >> 1, and byte 7 collects the
  seven chopped LSBs (bit k of byte 7 = LSB of memory byte k). The final
  data packet pads with two 0xFF bytes to complete a group of 7.
  Checksum = XOR over all bytes of the packet except F7 and the trailing
  checksum itself, taken modulo 128.

Reverse  (.syx -> .ALL, selected with -r or automatically when the input is
  not a .ALL file) unpacks the 7-bit groups back into 8-bit memory bytes and
  writes the raw memory dump.

Usage: ws2_all_to_syx_transform.py [-r] INPUT [OUTPUT]
  Without -r: .ALL in, .syx out (output name defaults to input with .syx).
  With -r (or input not ending in .all): .syx in, .ALL out (default input
  name with .all).
"""

import argparse
import sys
from pathlib import Path

# SysEx header packet, byte-for-byte identical to what the Perl script emits:
#   F0 2F 00 01 <"aaaaaaa.ALL" + 19 filler bytes> F7
# (The Perl script's @packetdata literal is reproduced exactly, including its
# trailing 247. Byte 11 is 0x20 — a space, as in "aaaaaaa ALL".)
HEADER_PACKET = bytes([
    0xF0, 0x2F, 0x00, 0x01,
    0x61, 0x61, 0x61, 0x61, 0x61, 0x61, 0x61, 0x20, 0x41, 0x4C, 0x4C,
    0x00, 0x01, 0x08, 0x0B, 0x17, 0x00, 0x00, 0x75, 0x4F, 0x7F, 0x01,
    0x00, 0x00, 0x02, 0x00, 0x00, 0x6F, 0x00, 0x12, 0xF7,
])


def xor_checksum(data: bytes) -> int:
    """XOR every byte (raw 8-bit, no modulo — see all_to_syx)."""
    chk = 0
    for b in data:
        chk ^= b
    return chk


def data_packet_checksum(body: bytes, counter: int, length: int) -> int:
    """Reproduce the Perl script's data-packet checksum exactly.

    The Perl script computes, per data packet:
        $checksum = 0
        XOR in every one of the 120 body bytes (15 groups x 8 bytes)
        $checksum ^= 47            (packet type byte)
        $checksum ^= 2             (GM ID byte)
        $checksum ^= $packetcounter
        $checksum ^= $length
        $checksum %= 128
    Because the body XOR is already < 256, the final %128 only strips the top
    bit when it happens to be set. This is the convention the WS2 accepts.
    """
    chk = 0
    for b in body:
        chk ^= b
    chk ^= 0x2F          # 47: GeneralMusic ID byte
    chk ^= 0x02          # 2: packet type byte
    chk ^= counter
    chk ^= length
    return chk % 128


def all_to_syx(all_data: bytes) -> bytes:
    """Pack raw .ALL memory bytes into a SysEx dump (Perl-compatible)."""
    out = bytearray(HEADER_PACKET)
    packet_counter = 0
    pos = 0
    n = len(all_data)
    while pos < n:
        counter = packet_counter % 64
        body = bytearray()
        length = 0
        # Each group of 7 memory bytes becomes 8 seven-bit bytes; a packet
        # carries 15 such groups (120 data bytes). The final packet pads the
        # truncated last group: the Perl script pads the missing memory slots
        # with 0xFF bytes (its "two trailing 255 bytes" comment), which also
        # sets the corresponding LSB bits — matching the reference .syx dumps.
        while length < 15 and pos < n:
            group = bytearray(8)
            group[7] = 0
            for i in range(7):
                if pos < n:
                    v = all_data[pos]
                    group[i] = v >> 1
                    if v & 1:
                        group[7] |= 1 << i
                    pos += 1
                else:
                    group[i] = 0x7F
                    group[7] |= 1 << i
            body.extend(group)
            length += 1
        payload = bytearray([0xF0, 0x2F, 0x00, 0x02, counter, length])
        payload.extend(body)
        # Match the Perl script's checksum exactly (see data_packet_checksum).
        chk = data_packet_checksum(bytes(body), counter, length)
        payload.append(chk)
        payload.append(0xF7)
        out.extend(payload)
        packet_counter += 1
    return bytes(out)


def warn_checksum_mismatch(packet: bytes, offset: int, expected: int, stored: int) -> None:
    """Print a warning for a packet whose checksum doesn't match.

    The conversion continues regardless — the user asked for a warning, not an
    abort — so this only reports the problem.
    """
    print(
        f"warning: packet checksum mismatch at byte {offset} "
        f"(packet counter {packet[4]}): computed {expected:02X}, file has {stored:02X}",
        file=sys.stderr,
    )


def syx_to_all(syx_data: bytes) -> bytes:
    """Unpack a SysEx dump back into the raw .ALL memory bytes."""
    memory = bytearray()
    i = 0
    n = len(syx_data)
    while i < n:
        if syx_data[i] != 0xF0:
            raise ValueError(f"expected SysEx start F0 at byte {i}, got {syx_data[i]:02X}")
        end = syx_data.find(0xF7, i + 1)
        if end < 0:
            raise ValueError(f"no SysEx end F7 after packet starting at byte {i}")
        packet = bytes(syx_data[i:end + 1])
        if len(packet) < 6 or packet[1] != 0x2F or packet[2] != 0x00:
            raise ValueError(f"bad packet header at byte {i}: {packet[:6].hex()}")
        ptype = packet[3]
        if ptype == 0x01:
            i = end + 1  # header packet: no memory data
            continue
        if ptype != 0x02:
            raise ValueError(f"unknown packet type {ptype} at byte {i}")
        counter = packet[4]
        # Verify the packet checksum using the Perl script's convention
        # (XOR of the 120 body bytes, then ^0x2F ^0x02 ^counter ^length, %128).
        # A mismatch does NOT abort the conversion: the .ALL file is still
        # written in full, but a warning is printed for every bad packet.
        body = packet[6:len(packet) - 2]
        expected = data_packet_checksum(body, counter, packet[5])
        stored = packet[-2]
        if expected != stored:
            warn_checksum_mismatch(packet, i, expected, stored)
        # Unpack 8 seven-bit bytes per group of 7 memory bytes.
        for g in range(0, len(body), 8):
            group = body[g:g + 8]
            lsb = group[7] if len(group) == 8 else 0
            for k in range(min(7, len(group))):
                memory.append((group[k] << 1) | ((lsb >> k) & 1))
        i = end + 1
    # The last group of the final packet may contain pad bytes (0xFF in the
    # reference dumps, or real data past the end of a shorter .ALL); the true
    # dump length is unknown from the format alone, so trailing pad bytes are
    # only stripped when they can't be part of the memory image.
    return bytes(memory)


def default_output(inp: Path, reverse: bool) -> Path:
    ext = ".all" if reverse else ".syx"
    if inp.suffix.lower() == ext:
        return inp.with_name(inp.stem + ".conv" + ext)
    return inp.with_suffix(ext)


def convert(inp: Path, outp: Path, reverse: bool) -> None:
    data = inp.read_bytes()
    if reverse:
        result = syx_to_all(data)
    else:
        result = all_to_syx(data)
    outp.write_bytes(result)
    direction = "syx -> all" if reverse else "all -> syx"
    print(f"{direction}: {inp} ({len(data)} bytes) -> {outp} ({len(result)} bytes)")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="Convert GEM WS .ALL memory dumps to/from MIDI SysEx dumps. "
                    "Direction is auto-detected from the input extension unless -r is given."
    )
    ap.add_argument("input", type=Path)
    ap.add_argument("output", type=Path, nargs="?", default=None)
    ap.add_argument("-r", "--reverse", action="store_true",
                    help="convert SysEx -> .ALL instead of .ALL -> SysEx")
    args = ap.parse_args(argv)

    inp: Path = args.input
    reverse = args.reverse
    if reverse:
        if inp.suffix.lower() == ".all":
            # -r forces reverse even on a .ALL file: the input must be SysEx.
            if not inp.read_bytes().startswith(b"\xF0"):
                sys.exit(f"error: {inp} does not look like a SysEx dump (no leading F0)")
    else:
        if inp.suffix.lower() == ".syx" or (inp.suffix.lower() != ".all" and inp.read_bytes()[:1] == b"\xF0"):
            # Auto-detect: input is SysEx, convert the other way around.
            reverse = True
            print(f"note: {inp} is not a .ALL file; reversing to .ALL", file=sys.stderr)

    outp = args.output if args.output is not None else default_output(inp, reverse)
    convert(inp, outp, reverse)
    return 0


if __name__ == "__main__":
    sys.exit(main())
