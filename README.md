# gem-ws2-tools

Tools and reverse-engineered format documentation for the **GEM (General
Music) WS2** arranger workstation (and its siblings, the WS1 / WS3 / WS400).

The WS2 saves its complete user memory — voices, setups (globals), drum kit,
songs and user styles — to 3.5" floppy disks as 60,415-byte `.ALL` files, and
transfers the same memory over MIDI as a System Exclusive dump. Neither format
was documented. This repository collects the reverse-engineered format
reference and the tools that read, convert and decode these files.

Everything here was deduced from real floppy dumps (factory, commercial and
user disks), verified byte-by-byte against the keyboard's own screen and MIDI
output where possible.

## What's in here

| Path | What it is |
|---|---|
| `docs/FORMAT.md` | The `.ALL` floppy format reference (Gianluca Cacace's reverse-engineering, with the sequencer sections left untouched, see [gem-ws-to-midi](https://github.com/gcacace/gem-ws-to-midi) ) |
| `docs/FORMAT-extended.md` | The same document extended with the decoded non-sequencer sections: Sounds, Drum kit map, Setups, and the SysEx memory-dump transport format |
| `tools/ws2_all_to_syx_transform.py` | Python converter: `.ALL` ↔ `.syx` (SysEx memory dump), both directions |
| `tools/ws2-all-to-syx-transform.pl` | The original Perl converter: `.ALL` → `.syx` |
| `tools/gem-ws2-all2json.py` | Python utility: decodes the voices, globals and drum-kit map of an `.ALL` dump into JSON |
| `tools/_test_syx_transform.py` | Round-trip test for the Python converter (run from the repo root) |
| `tools/live_translate_ws2_to_integra7_MIDI.py` | Python tool to map live MIDI output from a WS instrument towards a Roland Integra-7 |
| `examples/*.ALL` | Sample memory dumps to try the tools on (each has a matching `.syx` produced by the Perl converter, used by the test harness) |

## Requirements

Python 3.7+ for the Python tools (standard library only — nothing to install).
Perl 5 for the `.pl` converter.

## Converting between `.ALL` and SysEx

The `.ALL` floppy file and the MIDI SysEx memory dump hold the same 60,415
bytes; the SysEx version packs them 7 bits per byte into packets. The Python
converter goes both ways and auto-detects the direction from the input
extension:

```sh
# .ALL -> .syx
python3 tools/ws2_all_to_syx_transform.py examples/WSDEMO.ALL

# .syx -> .ALL (automatic, or force with -r)
python3 tools/ws2_all_to_syx_transform.py examples/WSDEMO.syx
python3 tools/ws2_all_to_syx_transform.py -r somefile.syx
```

The converter's output matches the reference `.syx` dumps byte-for-byte,
including the packet checksum convention:

```
checksum = (XOR(data[0..119]) ^ 2F ^ 02 ^ counter ^ groupcount) % 128
```

When converting SysEx **back** to `.ALL`, a packet whose checksum does not
match produces a warning on stderr but the conversion still completes — the
full memory image is written regardless.

The original Perl script (`tools/ws2-all-to-syx-transform.pl`) converts
`.ALL` → `.syx` only:

```sh
perl tools/ws2-all-to-syx-transform.pl examples/WSDEMO.ALL
```

## Decoding an `.ALL` dump to JSON

`tools/gem-ws2-all2json.py` decodes the voice table (128 × 32 B), the setups
/ globals (128 × 96 B) and the drum-kit map (88 × 4 B) of an `.ALL` file into
JSON, with decoded fields named and undecoded bytes kept as hex under `*_raw`
keys:

```sh
python3 tools/gem-ws2-all2json.py examples/WSDEMO.ALL          # -> stdout
python3 tools/gem-ws2-all2json.py examples/WSDEMO.ALL out.json # -> file
```

## Testing

```sh
python3 tools/_test_syx_transform.py
```

The test walks every `.ALL` file in the repository that has a same-stem `.syx`
sibling and checks that the Python converter round-trips both ways
(byte-exact, modulo the two trailing `FF` pad bytes of the final packet), and
that a corrupted checksum produces a warning without aborting the conversion.
Drop your own `.ALL`/`.syx` pairs anywhere under the repo root and they will be
picked up automatically.

## The examples

| File | Notes |
|---|---|
| `examples/WSDEMO.ALL` | The factory demo disk's main dump (GEM WS Demodisk) |
| `examples/ACCORD.ALL` | A GEM disk dump for use with a MIDI accordion (WS Series Midi Setup) |
| `examples/WSRESET.ALL` | Factory reset dump (WS Series Midi Setup) |

## Related

- [gem-ws-to-midi](https://github.com/gcacace/gem-ws-to-midi) — Gianluca
  Cacace's converter that turns WS songs and styles into Standard MIDI Files.
  The sequencer sections of `docs/FORMAT.md` are his reverse-engineering and
  are kept as-is.

## License

See [LICENSE](LICENSE). The documentation and tools in this repository are
provided as-is, for preservation and research purposes.
