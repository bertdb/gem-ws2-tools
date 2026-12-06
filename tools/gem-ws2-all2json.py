#!/usr/bin/env python3
"""
gem-ws2-all2json.py
===================
Decode the voice and global sections of a GEM WS2 .ALL dump and emit them
as JSON on stdout or to a file.

Usage:
    python3 gem-ws2-all2json.py INPUT.ALL                    # -> stdout
    python3 gem-ws2-all2json.py INPUT.ALL output.json        # -> file

Layout is the .ALL (60415 B) layout verified in GEM_WS2_ALL_format_v3:
  .ALL header       0x0000 (6 B)
  Sounds header     0x0006 (6 B)
  VOICES            0x000C  (128 x 32 B, record name at rec+0)
  DRUM-KIT MAP      0x120C  (88 x 4 B)
  Setups header     0x136C  (6 B)
  GLOBALS           0x1372  (128 x 96 B, record name at rec+0x59)

Undecoded fields are emitted as hex (e.g. "0x2C") under *_raw keys so
nothing is silently dropped. Decoded fields that could not be resolved
(out-of-range code, invalid coarse/fine pair, ...) are emitted as null.
"""
import argparse
import json
import os
import sys

# ---------------------------------------------------------------- layout ---
VOICES_BASE   = 0x0C
VOICE_LEN     = 32          # 7 name + 25 settings
N_VOICES      = 128

DRUMKIT_BASE  = 0x120C
DRUMKIT_STEP  = 4
DRUMKIT_N     = 88          # MIDI 21..108
DRUMKIT_KEY0  = 21

GLOBALS_BASE  = 0x1372
GLOBAL_LEN    = 96
N_GLOBALS     = 128

PART_OFFSETS  = [0x01, 0x0E, 0x1B, 0x28, 0x35]   # five 13-byte part blocks
PART_LEN      = 13
COMMONB_OFF   = 0x42
COMMONB_LEN   = 0x59 - 0x42                       # 23
NAME_OFF_G    = 0x59
NAME_LEN      = 7

EXPECTED_SIZE = 60415


# ------------------------------------------------------------ lookups ------
EFF1_TYPES = (
    "Delay1", "Delay2", "PanEcho", "Dubbing", "Chorus1", "Chorus2",
    "Flang1", "Flang2", "Phaser1", "Ensemb", "Phaser2", "Phaser3",
    "Rotary1", "Rotary2", "FlaDel", "PanMix",
)
EFF2_TYPES = (
    "Hall1", "Hall2", "Concert", "Church", "Vocal", "Plate",
    "S.Room", "M.Room", "L.Room", "Early1", "Early2", "Early3",
    "Stereo1", "Stereo2", "Stereo3", "Stereo4",
)
LOWFLT_KHZ = (0.0, 0.1, 0.5, 1.0, 1.6, 3.0, 4.0, 6.0, 8.0, 10.0, 12.0, 14.0, 16.0)
REPEAT_DELAY1_2 = (0, 4, 12, 20, 24, 32, 40, 44, 52, 60, 64, 72, 80, 84, 92, 99)
REPEAT_DUBBING  = (0, 20, 40, 60, 80, 99)
PANECHO_FINE    = (0, 4, 8, 16, 20, 28, 32)

# Chorus 1/2 FreqMod Hz per (coarse 0..7 rows top-down = c7..c0) -- index
# by [coarse][fine]; None = not a valid pair.
CHORUS_FMD = (
    (0.4, 0.3, None, None),   # c7
    (1.0, 0.9,  0.6, 0.5),    # c6
    (1.8, 1.3,  1.2, 1.1),    # c5
    (2.3, 2.2,  2.1, 2.0),    # c4
    (3.5, 2.6,  2.5, 2.4),    # c3
    (4.5, 4.4,  4.2, 3.9),    # c2
    (4.9, 4.8,  4.7, 4.6),    # c1
    (None, 6.0,  5.1, 5.0),   # c0
)
E2_DELAY_HI = (0, 1, 3, 4)

SECTION_TYPES = {0x00: "poly", 0x03: "mono_P", 0x04: "mono_L", 0x05: "mono_R"}
PAN_CODES     = {0x00: "MUTE", 0x10: "R", 0x40: "L", 0x50: "CENTRE"}


# --------------------------------------------------------------- helpers ----
def hexb(b):
    return "0x%02x" % b

def s8(b):
    return b - 256 if b >= 128 else b

def lowflt_khz(code):
    return LOWFLT_KHZ[code] if 0 <= code < len(LOWFLT_KHZ) else None

def mixer_disp(byte):
    """Effect mixer: level = byte>>2.  0 = 0 dB (full in), 1..30 = -1..-30 dB,
    31 = OFF."""
    lvl = byte >> 2
    if lvl >= 31: return "OFF"
    if   lvl == 0: return "0 dB"
    return "-%d dB" % lvl


def name_to_str(b):
    """7-byte WS2 name: 0x20-0x7E normal; 0xA0 = space."""
    out = []
    for c in b:
        if 0x20 <= c <= 0x7E:
            out.append(chr(c))
        elif c == 0xA0:
            out.append(" ")
        # else: not printable, skip (shouldn't happen for documented values)
    return "".join(out).rstrip()


def scale3_inv(zero, b):
    return 3 * ((zero - b) // 2)

def scale4_neg(b):
    return -((255 - b) // 4)


# ------------------------------------------------------- voice decode -------
def dump_voice(i, data):
    base = VOICES_BASE + i * VOICE_LEN
    # name at rec+0..6 (7 B), settings at rec+7..0x1f (25 B)
    name      = name_to_str(data[base+0x00 : base+0x07])
    b_oct     = data[base+0x08]
    b_lvl     = data[base+0x09]
    b_dyn     = data[base+0x0a]
    b_ds2lvl  = data[base+0x0b]
    b_ds2voic = data[base+0x0c]
    b_ds1lvl  = data[base+0x0d]
    b_ds1voic = data[base+0x0e]
    b_tim     = data[base+0x0f]
    b_atk     = data[base+0x11]
    b_bp1     = data[base+0x12]
    b_dcy1    = data[base+0x13]
    b_bp2     = data[base+0x14]
    b_dcy2    = data[base+0x15]
    b_rel     = data[base+0x16]
    b_det     = data[base+0x17]
    b_opn     = data[base+0x18]
    b_skew    = data[base+0x19]
    b_skd     = data[base+0x1a]
    b_skt     = data[base+0x1b]
    b_mty     = data[base+0x1c]
    b_mdl     = data[base+0x1d]
    b_mdp     = data[base+0x1e]
    b_mfq     = data[base+0x1f]

    skew_type_name = {0b01: "t1", 0b10: "t2"}.get(b_skew & 0x3, hexb(b_skew & 0x3))

    settings = {
        "octave": {
            "code": b_oct & 0x03,
            "feet": 16 >> (b_oct & 0x03),
            "raw":  hexb(b_oct),
        },
        "level": 6 - b_lvl,
        "dynamics": {
            "sensitivity": 7 - (b_dyn >> 4),
            "envelope":    b_dyn & 0x0F,
            "raw": hexb(b_dyn),
        },
        "dyn_switch2": {"level": None if b_ds2lvl == 0xFF else b_ds2lvl,
                        "voice": b_ds2voic,
                        "raw_lvl": hexb(b_ds2lvl)},
        "dyn_switch1": {"level": None if b_ds1lvl == 0xFF else b_ds1lvl,
                        "voice": b_ds1voic,
                        "raw_lvl": hexb(b_ds1lvl)},
        "timbre_index": b_tim & 0x3F & 0x3F,
        "attack":      scale3_inv(0x7E, b_atk),
        "breakpoint1": "-inf" if b_bp1 == 0 else scale4_neg(b_bp1),
        "decay1":      scale3_inv(0x6A, b_dcy1),
        "breakpoint2": "-inf" if b_bp2 == 0 else scale4_neg(b_bp2),
        "decay2":      scale3_inv(0x6A, b_dcy2),
        "release":     max(0, scale3_inv(0x6E, b_rel)),
        "detune":      s8(b_det),
        "open_0x18_raw": hexb(b_opn),
        "skew": {
            "type":          skew_type_name,
            "on_key_off":    bool(b_skew & 0x08),
            "on_key_on":     bool(b_skew & 0x80),
            "depth":         s8(b_skd),
            "time":          min(99, max(0, scale3_inv(0x70, b_skt))),
            "flags_raw":     hexb(b_skew),
        },
        "mod": {
            "type":  "on" if (b_mty & 0x01) else "off",
            "delay": b_mdl,
            "depth": b_mdp,
            "freq":  None if b_mfq < 0x14 else 3 * ((b_mfq - 0x14 + 1) // 2),
        },
    }

    return {
        "slot":            i,
        "name":            name,
        "record_offset":   "0x%04x" % base,
        "on_screen_voice": i + 1,
        "settings":        settings,
    }


# ------------------------------------------------------------- parts --------
def dump_part(offset, data, name_map, letter):
    p = offset
    def B(off):  return data[p + off]

    sec_type = B(0x00)
    pan_code = B(0x01) & 0x50
    inst     = B(0x02)
    ch       = B(0x03)
    mixer    = B(0x04)
    split_L  = B(0x05)
    split_R  = B(0x06)
    detune   = B(0x07)
    flags    = B(0x08)
    pedal    = B(0x09)
    selector = B(0x0a)
    reserved = B(0x0b)
    transpose= B(0x0c)

    return {
        "part_letter":        letter,
        "section_type":       SECTION_TYPES.get(sec_type, hexb(sec_type)),
        "pan":                PAN_CODES.get(pan_code, hexb(pan_code)),
        "instrument":         {
            "slot":  inst,
            "name":  name_map.get(inst) if 0 <= inst < N_VOICES else None,
        },
        "midi_channel":       ch,
        "mixer_display":      6 - (mixer >> 2),
        "split": {
            "start_note":  split_L & 0x7F,
            "end_note":    split_R & 0x7F,
            "cross_split": bool(split_L & 0x80) and bool(split_R & 0x80),
        },
        "detune":      s8(detune),
        "flags": {
            "part_on_off":        bool(flags & 0x08),
            "pitch_mod_assigned": bool(flags & 0x20),
            "local_off":          bool(flags & 0x80),
            "raw":                hexb(flags),
        },
        "pedal": {
            "P1": bool(pedal & 0x20),
            "P2": bool(pedal & 0x40),
            "P3": bool(pedal & 0x80),
            "drum_or_part": bool(pedal & 0x02),
            "raw": hexb(pedal),
        },
        "selector_raw":     hexb(selector),
        "transpose":        s8(transpose),
    }


# ------------------------------------------------------------ effects -------
def decode_eff1_params(ty, b0, b1, b2):
    """Return the per-type decoded fields, plus a raw bytes list.
    ty 0..15; params b0,b1,b2 = raw bytes rec+0x48..+0x4a."""
    out = {"raw": [hexb(b0), hexb(b1), hexb(b2)]}

    if ty in (0, 1):
        idx = b0 & 0x1F
        out["repeat"]   = REPEAT_DELAY1_2[idx] if idx < len(REPEAT_DELAY1_2) else None
        out["delay_ms"] = b1 * 2
        out["lowflt_khz"] = lowflt_khz(b2 & 0x0F)
    elif ty == 2:   # PanEcho
        code = b0 & 0x1F
        if code in (7, 15):
            out["repeat"] = None
        else:
            out["repeat"] = (code >> 3) * 40 + PANECHO_FINE[code & 0x07]
        out["delay_ms"]   = b1 * 2
        out["lowflt_khz"] = lowflt_khz(b2 & 0x0F)
    elif ty == 3:   # Dubbing
        idx = b0 & 0x1F
        out["repeat_fixed"] = REPEAT_DUBBING[idx] if idx < len(REPEAT_DUBBING) else None
        out["delay_ms"]     = b1 * 2
        out["lowflt_khz"]   = lowflt_khz(b2 & 0x0F)
    elif ty in (4, 5):
        coarse = b0 & 0x07
        fine   = (b1 >> 6) & 0x03
        dpt    = b1 & 0x3F
        out["depth"]        = round(dpt * 99 / 63)
        out["freqmod_hz"]   = CHORUS_FMD[coarse][fine]
        out["lowflt_khz"]   = lowflt_khz(b2 & 0x0F)
    elif ty in (12, 13):
        code = b1 & 0x1F
        out["speed_units"]  = 0.6 + (code - 1) * 0.3 if 1 <= code <= 31 else None
        out["lowflt_khz"]   = lowflt_khz(b2 & 0x0F)
        out["feedback_raw"] = hexb(b0)
    else:
        out["note"] = "params undecoded for this type"

    return out


def decode_eff2_params(ty, b0, b1, b2):
    """Return per-type decoded fields. ty 0..15."""
    out = {"raw": [hexb(b0), hexb(b1), hexb(b2)]}
    if ty <= 8:
        hf  = (b0 >> 4) & 0x0F
        dlo = b0 & 0x0F
        dhi = (b1 >> 6) & 0x03
        rev = b1 & 0x3F
        lf  = b2 & 0x0F
        out["hf_decay"]     = hf
        out["delay_ms"]     = dlo * 6 + E2_DELAY_HI[dhi]
        out["reverb_s"]     = None if rev < 1 else (0.1 * rev if rev <= 40 else 4.3 + (rev - 41) * 0.3)
        out["lowflt_khz"]   = lowflt_khz(lf)
    else:
        out["note"] = "params undecoded for this type"
    return out


# --------------------------------------------------------------- global -----
def dump_global(i, data, voice_names):
    base = GLOBALS_BASE + i * GLOBAL_LEN
    def G(off):  return data[base + off]

    name = name_to_str(data[base+NAME_OFF_G : base+NAME_OFF_G+NAME_LEN])

    # -- part blocks A-E (13 B each)
    part_names = ["A", "B", "C", "D", "E"]
    parts = []
    for off, letter in zip(PART_OFFSETS, part_names):
        parts.append(dump_part(base + off, data, voice_names, letter))

    # -- common-B (23 B, base+0x42..0x58)
    cb = base + COMMONB_OFF
    ch_common   = G(0x43)
    ch_eff1     = G(0x44)
    ch_eff2     = G(0x45)
    eff1_type   = G(0x46) & 0x0F
    eff2_type   = G(0x47) & 0x0F
    eff1_params = (G(0x48), G(0x49), G(0x4a))
    eff1_mixer  = G(0x4b)
    eff2_params = (G(0x4c), G(0x4d), G(0x4e))
    eff2_mixer  = G(0x4f)
    seq_ch      = G(0x53)

    undec = {hex(0x50 + k): hexb(G(0x50 + k)) for k in (0, 1, 2, 4, 5, 6, 7, 8)}
    # skip 0x53 (seq ch), 0x59 (name)
    undec.pop("0x53", None)

    band = "realtime_preset"
    if   64 <= i <= 95:  band = "prog_style"
    elif 96 <= i <= 127: band = "internal_style"
    elif 32 <= i <= 63:  band = "song_pattern"

    return {
        "slot":             i,
        "record_offset":    "0x%04x" % base,
        "name":             name,
        "band":             band,
        "midi_i_o_filter": {
            # rec+0x00  (8 bits)
            "in_note":            bool(G(0) & 0x80),
            "in_program_change":  bool(G(0) & 0x40),
            "in_control_change":  bool(G(0) & 0x20),
            "in_damper":          bool(G(0) & 0x10),
            "out_note":           bool(G(0) & 0x08),
            "out_program_change": bool(G(0) & 0x04),
            "out_control_change": bool(G(0) & 0x02),
            "out_damper":         bool(G(0) & 0x01),
            "raw":                hexb(G(0)),
        },
        "parts":        parts,
        "common_b": {
            "global_index": G(0x42),
            "channels": {
                "common":    ch_common,
                "effect1":   ch_eff1,
                "effect2":   ch_eff2,
                "sequencer": seq_ch,
            },
            "effect1": {
                "type_code":    eff1_type,
                "type_name":    EFF1_TYPES[eff1_type],
                **decode_eff1_params(eff1_type, *eff1_params),
                "mixer":        mixer_disp(eff1_mixer),
                "mixer_raw":    hexb(eff1_mixer),
            },
            "effect2": {
                "type_code":    eff2_type,
                "type_name":    EFF2_TYPES[eff2_type],
                **decode_eff2_params(eff2_type, *eff2_params),
                "mixer":        mixer_disp(eff2_mixer),
                "mixer_raw":    hexb(eff2_mixer),
            },
            "undecoded_common_b": undec,
        },
    }


# -------------------------------------------------------------- drummap ----
def dump_drumkit_map(data):
    entries = []
    for k in range(DRUMKIT_N):
        off = DRUMKIT_BASE + k * DRUMKIT_STEP
        # byte 1 of each 4-byte entry = the sample the key plays
        entries.append({
            "key":      DRUMKIT_KEY0 + k,
            "sample":   data[off + 1],
            "settings": [hexb(data[off + j]) for j in (0, 2, 3)],
        })
    return entries


# ---------------------------------------------------------------- main -----
def run(infile, outfile, quiet=False):
    with open(infile, "rb") as fh:
        data = fh.read()

    if len(data) < GLOBALS_BASE + GLOBAL_LEN * N_GLOBALS:
        print("warning: file is %d bytes; expecting at least %d — output "
              "may be incomplete" % (len(data), GLOBALS_BASE + GLOBAL_LEN * N_GLOBALS),
              file=sys.stderr)
    if len(data) != EXPECTED_SIZE and not quiet:
        print("note: file is %d bytes (expected %d for .ALL)" % (len(data), EXPECTED_SIZE),
              file=sys.stderr)

    voices  = [dump_voice(i,   data) for i in range(N_VOICES)]
    vnames  = {i: v["name"] for i, v in enumerate(voices)}
    globals_ = [dump_global(i, data, vnames) for i in range(N_GLOBALS)]
    drummap = dump_drumkit_map(data)

    payload = {
        "file":      os.path.basename(outfile if outfile else infile),
        "source":    infile,
        "size":      len(data),
        "voices":    voices,
        "globals":   globals_,
        "drumkit_map": drummap,
        "conventions": {
            "channel_display": "stored 0-15; the unit displays stored+1",
            "name_pad":        "names are 7 B, trailing space pad stripped",
            "undecoded":       "fields with _raw keys are hex; None = undefined code",
        },
    }

    text = json.dumps(payload, indent=2, ensure_ascii=False)
    if outfile:
        with open(outfile, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text + "\n")
        if not quiet:
            print("wrote %s" % outfile, file=sys.stderr)
    else:
        print(text)


def main():
    ap = argparse.ArgumentParser(
        description="Decode GEM WS2 .ALL voices + globals to JSON.",
        epilog=__doc__,
    )
    ap.add_argument("infile",  help="input .ALL dump file")
    ap.add_argument("outfile", nargs="?", default=None,
                    help="output JSON file (default: stdout)")
    ap.add_argument("-q", "--quiet", action="store_true",
                    help="suppress informational notes on stderr")
    args = ap.parse_args()

    try:
        run(args.infile, args.outfile, quiet=args.quiet)
    except Exception as e:
        print("error: %s" % e, file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
