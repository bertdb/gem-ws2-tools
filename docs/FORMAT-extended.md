# GEM WS1 / WS2 / WS3 / WS400 floppy format

> **Note:** this document extends
> [FORMAT.md](FORMAT.md) (the gem-ws-to-midi original document). The
> non-sequencer sections — File types, Memory layout, Sounds, Drum kit map,
> Globals, and the new SysEx memory-dump section — have been decoded and
> verified against the physical WS2 instrument; the sequencer sections 
> (Song and style directories, Start pointers, Song chains, Sequencer data, 
> Event records, Tracks, Styles) are Gianluca Cacace's reverse-engineering, 
> kept mostly unchanged.

This document describes the files that **GEM (General Music) WS1, WS2, WS3
and WS400** arranger workstations write to floppy disk, as far as they have
been reverse-engineered for [gem-ws-to-midi](https://github.com/gcacace/gem-ws-to-midi/blob/main/README.md) and [gem-ws2-tools](https://github.com/bertdb/gem-ws2-tools). It
also explains how each part was worked out, and lists what is still unknown.

No official documentation was available. Everything here was deduced from
the data: about 190 floppy dumps, including GEM's factory demo, reset and
MIDI-setup disks, commercial style and song disks, and user disks.

Conventions: offsets are file offsets in a `.ALL` file unless noted; numbers
in `code` are hexadecimal; "RAM address" is an address inside the keyboard's
memory.

## Contents

- [File types](#file-types)
- [SysEx memory dump](#sysex-memory-dump)
- [Memory layout](#memory-layout)
- [Sounds](#sounds)
- [Drum kit map](#drum-kit-map)
- [Globals](#globals)
- [Song and style directories](#song-and-style-directories)
- [Start pointers](#start-pointers)
- [Song chains](#song-chains)
- [Sequencer data](#sequencer-data)
- [Event records](#event-records)
- [Tracks](#tracks)
- [Styles](#styles)
- [How it was reverse-engineered](#how-it-was-reverse-engineered)
- [Open questions](#open-questions)

---

## File types

| File | Size | Contents |
|---|---|---|
| `.ALL` | 60,415 | The complete user memory of the keyboard: the three sections below in one file |
| `.VCE` | 4,966 | Sounds section (sounds and drum kit map) = `.ALL` `0006`-`136B` |
| `.GLO` | 12,294 | Globals section = `.ALL` `136C`-`4371` |
| `.SEQ` | 43,007 | Sequencer section (songs, styles, directories) = `.ALL` `4400`-`EBFE` |

Every file and every section starts with a 6-byte header
`[vv] 01 01 [tt] 01 01`:

| Byte | Contents |
|---|---|
| `vv` | `03` or `04`. Both occur in every kind of file and decode the same way; probably a format or software version |
| `tt` | `04` = whole `.ALL` file, `01` = sounds, `02` = setups, `03` = sequencer |

So a `.ALL` file has its own header at `0000` and section headers at `0006`,
`136C` and `4400`. The 142 bytes between the setups and the sequencer section
(`4372`-`43FF`) are not decoded.

The same 60,415 bytes are what the keyboard sends as a MIDI System Exclusive
memory dump, in 7-bit packets (see
[this description of the SysEx structure](https://virtwo.blogspot.com/2014/07/gem-ws2-midi-system-exclusive-structure.html)
by Bert de Bruijn).

## SysEx memory dump

The keyboard transmits the 60,415-byte memory image as a stream of SysEx
packets. Every packet starts with `F0` (SysEx start) and ends with `F7` (SysEx
end); the packets are sent back-to-back with no gap. There are two packet
types, distinguished by byte 3:

| Packet | Contents |
|---|---|
| Type `01` (header) | One fixed 35-byte packet, identical in every dump |
| Type `02` (data) | 128-byte packets: 6 header bytes + 120 data bytes + checksum + `F7` |

The header packet is always:

```
F0 2F 00 01 61 61 61 61 61 61 61 20 41 4C 4C 00 01 08 0B 17 00 00 75 4F 7F 01 00 00 02 00 00 6F 00 12 F7
```

(`2F` = General Music ID, `01` = packet type, then a fixed filler blob that
contains the ASCII string `aaaaaaa ALL` and the value `75 4F` = 30,000.)

Each data packet is:

| Byte | Contents |
|---|---|
| 0 | `F0` SysEx start |
| 1 | `2F` General Music ID |
| 2 | `00` |
| 3 | `02` packet type |
| 4 | Packet counter, 0-63, wrapping |
| 5 | Number of 7-bit groups carried (15 in every full packet; the last packet carries fewer) |
| 6-125 | 120 data bytes (15 groups of 8) |
| 126 | Checksum |
| 127 | `F7` SysEx end |

The memory bytes are packed 7 bits per byte: each group of 7 memory bytes is
stored as 8 seven-bit bytes — bytes 0-6 hold the memory byte's top 7 bits
(`byte >> 1`), and byte 7 collects the seven chopped LSBs (bit *k* of byte 7 =
LSB of memory byte *k*). The last packet of the stream pads its final group
with two `FF` bytes, so the packed stream is 1 byte longer than the memory
image (60,417 packed bytes for a 60,415-byte dump).

**Checksum.** The checksum byte is *not* a plain XOR of the data bytes. It is
the XOR of the 120 data bytes, further XORed with the General Music ID (`2F`),
the packet type (`02`), the packet counter and the group count, and finally
taken modulo 128:

```
checksum = (XOR(data[0..119]) ^ 2F ^ 02 ^ counter ^ groupcount) % 128
```

This is the convention used by the reference dumps and accepted by the WS2.
Note that the modulo-128 step drops the top bit whenever it is set, so the
stored checksum is never larger than `7F`.

## Memory layout

An `.ALL` file is a raw copy of the keyboard's RAM: file offset `F`
corresponds to RAM address `F + 1301`. Pointers inside the data are RAM
addresses.

| Offset | Size | Contents |
|---|---|---|
| `0000` | 6 | File header |
| `0006` | 6 | Sounds section header |
| `000C` | 128 x 32 | [Sounds](#sounds) |
| `100C` | `200` | Apparently uninitialised memory |
| `120C` | 88 x 4 | [Drum kit map](#drum-kit-map) |
| `136C` | 6 | Globals section header |
| `1372` | 128 x 96 | [Globals](#globals) (global presets; record *i* at `1372 + 60·i`, name at record + `59`) |
| `4372` | 142 | Undecoded |
| `4400` | 6 | Sequencer section header |
| `4406` | 32 | Unknown table (`E0`, `E1`, ... `FF` in the factory state) |
| `4426` | 32 x 9 | A third directory, all entries named "empty" in the dumps examined |
| `4546` | 32 x 9 | [Song directory](#song-and-style-directories) |
| `4666` | 32 x 9 | [User-style directory](#song-and-style-directories) |
| `4786` | 32 x 9 | Names and tempos of the 32 built-in styles |
| `48FE` | 128 x 2 | [Song chains](#song-chains) |
| `4A00` | 256 | [Start pointers](#start-pointers), high bytes |
| `4B00` | 256 | [Start pointers](#start-pointers), low bytes |
| `4BFF` | 320 x 128 | [Sequencer data](#sequencer-data) (RAM `5F00` to `FEFF`) |

## Sounds

128 records of 32 bytes from `000C`; record *i* starts at `000C + 20·i`. Each
record is a 7-character name followed by 25 parameter bytes:

| Rec + | Contents |
|---|---|
| `+00` | Name (7 chars; a mid-word space is stored as `A0`) |
| `+07` | Unused (constant `20`) |
| `+08` | Octave — top 2 bits: `00` = 16″, `01` = 8″, `10` = 4″, `11` = 2″ |
| `+09` | Level (dB) — display = 6 − byte, +6…−8 |
| `+0a` | Dynamic sensitivity (hi nibble = 7 − sensitivity) + envelope tracking (lo nibble) |
| `+0b` | Dynamic-voice switch 2: level (`FF` = off) |
| `+0c` | Dynamic-voice switch 2: target voice (slot, 0-based) |
| `+0d` | Dynamic-voice switch 1: level (`FF` = off) |
| `+0e` | Dynamic-voice switch 1: target voice (slot, 0-based) |
| `+0f` | Timbre — 6-bit index into the fixed 64-entry timbre list (0 = ACCORD … 63 = VIOLIN) |
| `+10` | Unused (constant `00`) |
| `+11` | Attack time (%) |
| `+12` | Breakpoint 1 (dB), −55…0 |
| `+13` | Decay 1 time (%) |
| `+14` | Breakpoint 2 (dB), −63…0 (`00` = off) |
| `+15` | Decay 2 time (%) |
| `+16` | Release time (%) |
| `+17` | Detune, −32…+32 |
| `+18` | Unknown (varies 0–4) |
| `+19` | Skew flags: bits 0–1 type, bit 3 on key-off, bit 7 on key-on |
| `+1a` | Skew depth (signed) |
| `+1b` | Skew time (%) |
| `+1c` | Modulation type (0 = off, 1–4) |
| `+1d` | Modulation delay (×10 ms) |
| `+1e` | Modulation depth (1–8) |
| `+1f` | Modulation frequency (%) |

The time, depth and level fields use a small family of stepped scales (the
"×%" times are an inverted 3-step scale, the breakpoints a 4-step scale, and
the delay/depth are identity), so adjacent bytes differ by 2 or 4 per display
step.

Sounds 0-31 and 32-127 come with factory names (GRAND P, PIANO, RHODX, ...,
DRUMS at 31, DRUMKIT at 127); users can edit and rename them, and some disks
use the names as notes ("Taste", "32 oder"). The first 32 sounds can be 
selected from the front panel, those are rarely renamed.

Gcacace's converter maps sound names to General MIDI programs. A renamed sound is
matched to the most similar named sound in the same dump, by comparing the
parameter bytes (at most 8 may differ). It doesn't use the decoded parameter 
fields yet, as the converter predates this analysis.

## Drum kit map

Note: The programmable drumkit was not available in the original WS2 firmware 
version 1.00. Firmware update 1.10 has it, as well as the MIDI SysEx dump 
functionality. Firmware updates were done by replacing a chip on the motherboard
This means that there may be old .ALL files that have missing information in this 
data location. 

The drumkit has 88 entries of 4 bytes from `120C`, one per key. The keys are 
MIDI notes 21 to 108 (A0 to C8) — the full 88-key range of the largest GEM WS 
model, the WS400. The entry for key *n* is at `120C + 4·(n − 21)`. The drumkit 
defines no sounds on keys outside 21-108; those notes are not physically 
playable even on the WS400.

In the default programmable drumkit, key *n* plays sample *n* − 36 (keys 36 to 106); 
keys 21 to 35 are low-octave FOLD copies of samples 0-14, and keys 107/108 
carry samples 69/70. This map is fixed and identical in every dump — there is 
no per-dump key remapping — so a drum note is always looked up the same way.

The four bytes of each entry are decoded (verified against on-screen reads):

| Byte | Contents |
|---|---|
| 0 | Dynamic voice: bit 6 = dynamic on, bit 7 = dynamic off; bits 5-0 = the sample (0-63) for the per-velocity dynamic switch targets |
| 1 | The drum sample (0-70) this key plays |
| 2 | bit 6 = Effect 2, bit 4 = Effect 1; bits 5+3 = pan (11 centre / 10 left / 01 right / 00 mute); level, base +6: bit 0 = +4, bit 1 = +2, bit 7 = −4 |
| 3 | Frequency (pitch): index into a 226-step non-linear list, 7.90 Hz (position 0) to 40.1 Hz (position 225); factory stored value = position + 25 |

The keyboard has 71 drum samples (0-70). The instrument's own names, as read
from the keyboard, include: 0 Bd Gate, 1 Sd Noise, 2 Sd Gate, 4 TomRm Hi,
5 TomRm Md, 36 Bd Gate, 38 Conga 2, 39 Conga 1, 40 Agogo Hi, 45 Agogo Lw,
64 HiHat 2. The converter maps each sample to a General MIDI note (WS note =
the key that plays the sample in the default setting of the programmable 
drumkit):

| Sample | WS note | GM note | WS drumkit sound name | GM drum mapping in the converter |  
|---|---|---|---|---|
| 0 | 36 | 35 | Bd Gate | Acoustic Bass Drum |
| 1 | 37 | 40 | Sd Noise | Electric Snare |
| 2 | 38 | 38 | Sd Gate | Acoustic Snare |
| 3 | 39 | 40 | SdFusion | Electric Snare |
| 4 | 40 | 48 | TomRm Hi | Hi-Mid Tom |
| 5 | 41 | 45 | TomRm Md | Low Tom |
| 6 | 42 | 69 | Cabasa | Cabasa |
| 7 | 43 | 41 | TomRm Lw | Low Floor Tom |
| 8 | 44 | 54 | TambSoft / Tamb Acc | Tambourine |
| 9 | 45 | 43 | TomRmBig | High Floor Tom |
| 10 | 46 | 56 | Cowbell | Cowbell |
| 11 | 47 | 37 | Rim Shot | Side Stick |
| 12 | 48 | 75 | Bd Jazz | Claves |
| 13 | 49 | 76 | Brush 2 | Hi Wood Block |
| 14 | 50 | 37 | SdJazz 1 | Side Stick |
| 15 | 51 | 39 | Brush 1 | Hand Clap |
| 16 | 52 | 50 | Tom1 Hi | High Tom |
| 17 | 53 | 47 | Tom1 Md | Low-Mid Tom |
| 18 | 54 | 42 | HiHat 1 / HiHat 2 | Closed Hi-Hat |
| 19 | 55 | 43 | Tom1 Lw | High Floor Tom |
| 20 | 56 | 44 | HiHatFt | Pedal Hi-Hat |
| 21 | 57 | 70 | WoodBlk / Claves | Maracas |
| 22 | 58 | 46 | HiHatOp | Open Hi-Hat |
| 23 | 59 | 39 | Claps | Hand Clap |
| 24 | 60 | 36 | B.Drum 1 | Bass Drum 1 |
| 25 | 61 | 51 | Ride Cy | Ride Cymbal 1 |
| 26 | 62 | 38 | S.Drum 1 | Acoustic Snare |
| 27 | 63 | 53 | RideCup | Ride Bell |
| 28 | 64 | 48 | El.Tom 1 | Hi-Mid Tom |
| 29 | 65 | 45 | El.Tom 2 | Low Tom |
| 30 | 66 | 55 | Splash | Splash Cymbal |
| 31 | 67 | 41 | El.Tom 3 | Low Floor Tom |
| 32 | 68 | 49 | Crash 1 | Crash Cymbal 1 |
| 33 | 69 | 73 | Vib Slap | Short Guiro |
| 34 | 70 | 52 | Crash 2 | Chinese Cymbal |
| 35 | 71 | 74 | Bells | Long Guiro |
| 36 | 72 | 60 | Bongo 2 | Hi Bongo |
| 37 | 73 | 61 | Bongo 1 | Low Bongo |
| 38 | 74 | 63 | Conga 2 / Conga 3 | Open Hi Conga |
| 39 | 75 | 64 | Conga 1 | Low Conga |
| 40 † | 76 | 76 | Conga 4 | Hi Wood Block |
| 41 | 77 | 74 | Guiro | Long Guiro |
| 42 | 78 | 79 | Quica Lw / Quica Hi | Open Cuica |
| 43 | 79 | 65 | Timba Hi | High Timbale |
| 44 | 80 | 66 | Timba Lw | Low Timbale |
| 45 | 81 | 68 | Agogo Lw / Agogo Hi | Low Agogo |
| 46 | 82 | 80 | Triangle | Mute Triangle |
| 47 | 83 | 71 | Whiloop | Short Whistle |
| 48 | 84 | 69 | Vox Bd | Cabasa |
| 49 | 85 | 70 | Shot | Maracas |
| 50 † | 86 | 38 | Vox Hoh | Acoustic Snare |
| 51 † | 87 | 46 | Vox Spoo | Open Hi-Hat |
| 52 † | 88 | 50 | Vox Boom | High Tom |
| 53 † | 89 | 48 | VoxTomHi | Hi-Mid Tom |
| 54 | 90 | 70 | Vox HH 1 | Maracas |
| 55 † | 91 | 45 | VoxTomLw | Low Tom |
| 56 † | 92 | 46 | Vox HH 2 | Open Hi-Hat |
| 57 † | 93 | 69 | Vox Tip | Cabasa |
| 58 † | 94 | 69 | Vox Tap | Cabasa |
| 59 | 95 | 37 | Vox Tta | Side Stick |
| 60 † | 96 | 40 | HaaVoice | Electric Snare |
| 61 | 97 | 54 | Tamb Acc | Tambourine |
| 62 | 98 | 77 | Brush 3 | Low Wood Block |
| 63 | 99 | 40 | Sd Jazz 2 | Electric Snare |
| 64 | 100 | 42 | HiHat 2 | Closed Hi-Hat |
| 65 | 101 | 75 | Claves | Claves |
| 66 | 102 | 62 | Conga 3 | Mute Hi Conga |
| 67 | 103 | 78 | Quica Hi | Mute Cuica |
| 68 | 104 | 67 | Agogo Hi | High Agogo |
| 69 | 105 | 81 | Metro 1 | Open Triangle |
| 70 † | 106 | 70 | Metro 2 | Maracas |

† No disk author used this sample, its GM mapping was
inferred from where it falls in the bar (backbeat, offbeats, fills).

## Globals

128 records of 96 bytes from `1372`; record *i* starts at `1372 + 60·i` (record
0 spans `1372`-`13B1`, and the 128 records end exactly at `4371`, just before
the sequencer section). These store configurations for the whole keyboard. 
The manual calls these "global presets". The 7-character name is at the END of 
each record (record + `59`).

| Records | Purpose |
|---|---|
| 0-31 | Real time / live playing (can be called up using front panel buttons), demo factory names "Welcome", "Love", ... |
| 32-63 | One per song slot: the sounds loaded when song slot *s* plays (record 32 + *s*) |
| 64-95 | One per user style: the sounds of user style *u* (record 64 + *u*) |
| 96-127 | One per built-in style *b* (records 96 + *b*) |

Record layout (record-relative):

| Offset | Size | Contents |
|---|---|---|
| `+00` | 1 | Common A: MIDI I/O filter flags |
| `+01` | 5 x 13 | Part records A-E (at `+01`, `+0E`, `+1B`, `+28`, `+35`) |
| `+42` | 23 | Common B: index, channels, effect types and parameters |
| `+59` | 7 | Name (mid-word space stored as `A0`) |

Common A (`+00`) — the MIDI I/O filter, one byte: bits 7-4 = input filter for
note / program change / control change / damper; bits 3-0 = the same four for
output.

Part record (13 bytes):

| Rec + | Contents |
|---|---|
| `+00` | Section type: `00` poly, `03` mono push, `04` mono L, `05` mono R |
| `+01` | Panning: bits 6/4 — `00` mute, `10` right, `40` left, `50` centre |
| `+02` | Instrument: voice 0-127, the [sound](#sounds) this part plays |
| `+03` | MIDI channel (0-15, displayed +1) |
| `+04` | Part level: display = 6 − byte/4 (−26…+6, centre `18`) |
| `+05` | Split low note (low 7 bits); bit 7 = cross-split |
| `+06` | Split high note (low 7 bits); bit 7 = cross-split |
| `+07` | Section detune, −32…+32 |
| `+08` | Flags: bit 3 = part on/off, bit 5 = pitch/mod assigned, bit 7 = local off |
| `+09` | Pedals: bit 5 = P1, bit 6 = P2, bit 7 = P3 |
| `+0a` | Dynamic/mode (values 0-4; not fully decoded) |
| `+0b` | Unused (`00`) |
| `+0c` | Transpose, −24…+24 semitones |

Common B (`+42` to `+58`):

| Offset | Contents |
|---|---|
| `+42` | Global index (the record's own slot number, 0-127) |
| `+43` | Common channel (0-15, displayed +1) |
| `+44` | Effect 1 channel |
| `+45` | Effect 2 channel |
| `+46` | Effect 1 type (low nibble) |
| `+47` | Effect 2 type (low nibble) |
| `+48`-`+4a` | Effect 1 parameters (3 bytes) |
| `+4b` | Effect 1 mixer (level = byte >> 2; 31 = off) |
| `+4c`-`+4e` | Effect 2 parameters (3 bytes) |
| `+4f` | Effect 2 mixer (level = byte >> 2; 31 = off) |
| `+53` | Sequencer channel |
| other | not fully decoded (includes a possible 4th Effect 2 parameter) |

Effect 1 types (low nibble, 16): `00` Delay1, `01` Delay2, `02` PanEcho,
`03` Dubbing, `04` Chorus1, `05` Chorus2, `06` Flang1, `07` Flang2, `08`
Phaser1, `09` Ensemb, `10` Phaser2, `11` Phaser3, `12` Rotary1, `13` Rotary2,
`14` FlaDel, `15` PanMix.

Effect 2 types (low nibble, 16): `00` Hall1, `01` Hall2, `02` Concert,
`03` Church, `04` Vocal, `05` Plate, `06` S.Room, `07` M.Room, `08` L.Room,
`09` Early1, `10` Early2, `11` Early3, `12` Stereo1, `13` Stereo2, `14`
Stereo3, `15` Stereo4.

The three parameter bytes are at the same positions for every type, but a byte
can pack two parameters and a parameter can straddle a byte boundary, so the
names and scales are per type. Decoded so far:

- **Delay/echo/chorus (types 00-05):** repeat/feedback/depth in `+48`; delay
  in `+49`; low-frequency cutoff in `+4a` (4-bit, a shared 13-step scale from
  0.0 to 16.0 kHz). Chorus uses depth plus a two-dimensional
  frequency-modulation table (coarse × fine) in place of a delay.
- **Rotary (types 12-13):** speed in `+49` (`0.6 + (code − 1) × 0.3`, 0.6-9.6);
  feedback in `+48` (partly decoded); low-frequency cutoff in `+4a`.
- **Rooms (types 00-08):** high-frequency decay in `+4c`; delay (a 6-bit value
  straddling `+4c`/`+4d`); reverb time (6-bit, 0.1-9.7 s); low-frequency
  cutoff in `+4e`; mix in `+4f`.

Songs that contain no program changes play with the sounds of their 
corresponding global: selecting the corresponding global is implied at
the start of a song or style.

## Song and style directories

The song directory (`4546`) and user-style directory (`4666`) have 32 entries
of 9 bytes:

| Byte | Contents |
|---|---|
| 0 | Track mask: bit *n* set = keyboard track *n* is used |
| 1 | Tempo / 2 (BPM = value x 2) |
| 2-8 | Name, 7 characters |

`4786` has the same layout for the 32 built-in styles (Bossa, Beguine,
Joropo, ..., Country).

## Start pointers

64 entries of 4 positions. The RAM address at entry *j*, position *p* is

```
(file[4A00 + 4j + p] << 8) | file[4B00 + 4j + p]
```

| Entry | Position | Points to |
|---|---|---|
| *j* = 2*s* + 1 | +2 | Song slot *s* |
| *j* = 2*k* | +0 | User style *k*: Fill |
| *j* = 2*k* | +1 | User style *k*: Intro/Ending |
| *j* = 2*k* | +2 | User style *k*: Main loop |
| *j* = 2*k* | +3 | User style *k*: Variation |

Address 0 means empty. Positions +0, +1 and +3 of song entries are sometimes
set, purpose unknown.

## Song chains

128 entries of 2 bytes from `48FE`: `[count] [20 + slot]`. An entry with
count 0 starts a chain; each following entry plays its song slot *count*
times. A dump may hold several chains, some of them stale leftovers. The
keyboard plays multi-part songs in chain order, for example WSDEMO's chain
plays slots 8, 6, 1, 2, 5, 7 = DEMO 1 to DEMO 6.

## Sequencer data

Songs and style patterns are chains of 128-byte blocks in RAM `5F00`-`FEFF`
(file `4BFF` onwards):

| Offset in block | Contents |
|---|---|
| `+0` | RAM address of the next block, big endian; `FFxx` or `00xx` = no next block |
| `+2` | Bar length in ticks: `60` = 4/4, `48` = 3/4 or 6/8, `30` = 2/4, `78` = 5/4 |
| `+3` | Ticks per beat: `18` = quarter note, `0C` = eighth note |
| `+4` | 31 event records of 4 bytes |

Records are read in order through the block chain. The bar length in a block
header can be stale; the bar length of the first block is the reliable one.

The first record of a song or pattern is a header:

| Byte | Contents |
|---|---|
| 0 | Number of bars (style patterns); in songs a value close to it |
| 1 | For style patterns: root of the major chord the pattern was written over (`0` = C, `9` = A) |
| 2, 3 | Unknown |

## Event records

`[b0 b1 b2 b3]`:

| Record | Meaning |
|---|---|
| `F2 hh ll xx` | Bar line. `hhll` = RAM address of the next bar line |
| `F2 AA AA AA` | End of song |
| `F1 .. .. ..` | End of song, written after the last bar line |
| `F3 hh ll xx` | Continue reading at RAM address `hhll` (used when bars were inserted) |
| `tt vt 1n dd`, b2 ≥ `80` | Note. `tt` = tick in the bar, 24 per quarter note; track = `b1 & 07`; velocity = `b1 & F8` (32 levels); note = `b2 & 7F`; `dd` = length in ticks |
| `tt ss d1 d2`, b2 < `80` | Plain MIDI message, channel = track: note on/off, control change, program change (`Cn pp 00`), pitch bend (`En ll mm`) |

Remarks:

- **Volume** (controller 7) is an attenuation: 0 = full volume, 127 =
  silent. Songs use it for fade-ins and fade-outs.
- **Note on/off.** Some notes are stored as a plain note-on, ended later by a
  note-on with velocity 0. Like many MIDI instruments, the keyboard of the WS
  family doesn't send note-off velocity.
- **Program changes** use the keyboard's sound numbers (31 = DRUMS,
  127 = DRUMKIT). A song recorded with a style starts with program changes
  setting the corresponding global's sounds.
- **Other controllers** seen: 1 (modulation), 64 (sustain pedal), 112, 123,
  126, 127. The manual lists CC 111 and 112 as General Music reserved CCs.
  CC 123 is All notes off. CC 126 and 127 set mono and poly operation.

## Tracks

There is no fixed track assignment in the WS2. The styles use part A for 
drums and part B for bass. A global, a song or a pattern can use part A 
for any instrument. There are 5 tracks in the sequencer, but the 
WS sends common and effect messages over other MIDI channels as well: e.g. 
a program change on the effect1 MIDI channel changes the effect1 type.

| Track | Use |
|---|---|
| 0 | Drums (converted through a [drum kit map](#drum-kit-map)) |
| 1 | Bass |
| 2-4 | Other instruments. For chords and melody |
| 5-6 | Effect 1 and 2 channels |  
| 7 | Common chords track. Song patterns using styles can record the chords played. Linked to the "common" MIDI channel. |

## Styles

A user style has up to four patterns, one per arranger button
([start pointers](#start-pointers)):

| Pattern | Button | Typical length |
|---|---|---|
| Main | (running loop) | 1-4 bars |
| Variation | variation | same as Main; about a third of styles have none |
| Fill | Fill | 1 bar |
| Intro/Ending | Intro/End | 1-8 bars; the same pattern serves as intro and ending |

Track 0 is drums, track 1 bass, tracks 2-3 accompaniment. Each pattern is
written over one major chord (header byte 1, almost always C). An arranger
plays it over other chords by transposing bass and accompaniment to the
chord root and adjusting the chord tones: for a minor chord the third is
lowered (E becomes E♭ over C), for a seventh the sixth becomes the minor
seventh, and so on.

Most dumps still contain the 32 factory user styles (named after the built-in
styles), which contain only drum patterns.

Note: the style analysis here is probably incomplete: according to the manual, each 
style is made up of *six* patterns: Intro, Fill, End, Major, Minor, and 7th.
The behaviour of the instrument confirms this.

---

## How it was reverse-engineered

How each part of the format was found, and the evidence behind it.

**A memory dump.** Every `.ALL` file is exactly 60,415 bytes, regardless of
content: a fixed-size copy of memory, not a structured file. Comparing many
dumps block by block separated fixed areas (sounds, setups and names, found as
readable text) from the variable sequencer area.

**Blocks and addresses.** The sequencer area is made of 128-byte blocks whose
first two bytes are a pointer. In a dump holding a single song recorded on an
empty keyboard, the blocks follow each other in order, which fixed the
relation between file offsets and RAM addresses (`+1301`). Following the
pointers through other dumps then always led to valid data.

**Bar lines.** Every `F2` record points to the next `F2` record. In every song
of every dump, this chain of bar lines is consistent from start to end, which
confirmed the record alignment, the block chaining and the `F3` jumps.

**Notes.** Tick values run 0 to 95 in 4/4 bars and 0 to 71 in 3/4 bars:
24 ticks per quarter note. Note numbers in the low 7 bits of byte 2 fall in
the musical range; track 0 holds drum-like notes and track 1 bass-range
notes. Plain messages use real MIDI status bytes: program changes on track 0
select sound 31, DRUMS; on track 1, 13, E.BASS.

**Tempo.** Stored tempos are about half of plausible values. Doubling them
gives song lengths of 1.5 to 5 minutes, slow ballads at 60-70 BPM, and the
built-in 5/4 style ("Take Five") at 166 BPM. This makes perfect sense, since 
the tempo on the WS is settable in steps of 2 BPM.

**Volume.** Many multi-part songs end with controller 7 ramping up to 127
over the last bars of the final part, and one song starts with it ramping
down from 124 to 12. Read as attenuation, these are the usual fade-out and
fade-in.

**Drum kit map.** GEM's "Midi Setup" disk contains a factory reset dump and
an `R_DRUM` dump that differs only in an 88-entry table: a map of keys to
drum samples laid out like General MIDI. That identified the table and gives
the converter's sample → General MIDI equivalents. In the normal dumps the
table is the factory map (key *n* → sample *n* − 36) — there is no per-dump
key remapping. The four per-key bytes (dynamic voice, sample, pan/effect/
level, frequency) and the 71 sample names were read from the keyboard's own
screen.

**Globals.** The 64 records after the keyboard setups carry names matching the
songs and styles of the same dump ("BIRDLND", "BACH" on the demo disk;
"Napoli", "Part2"...) and their part sounds match the music: the ESPANA demo
contains no program changes, and its setups give trumpet, guitars and
flugelhorn. A song recorded with the built-in "Porompo" style starts with
program changes identical to that style's setup.

**Song chains.** WSDEMO's slots hold DEMO 3, 4, 5, 2, 6, 1, and the table at
`48FE` lists them as DEMO 1 to 6. In another dump the chain places slot 21
between Part4 and Part6, and its setup is named "Part5".

**Styles.** Style disks fill only the even start-pointer entries; their
directory at `4666` names them ("Disco 1", "Walzer1"). Header byte 1 agrees
with the chord the accompaniment spells out: C-E-G when it is 0 (nearly 500
patterns), A-C#-E when it is 9. Each style entry has three more pointers. Profiling all of them: position
+0 is 1 bar in 85% of styles with the densest drums and the most toms (fill);
position +1 stops with a single final hit followed by silence (intro/ending);
position +3 has the main loop's length and feel (variation).

**Sections.** Every `.ALL` file contains three 6-byte headers besides its
own, at `0006`, `136C` and `4400`, identical to the headers of `.VCE`, `.GLO`
and `.SEQ` files. The demo disk's `WSDEMO.SEQ` is byte-for-byte identical to
the sequencer section of `WSDEMO.ALL`.

## Open questions

Contributions are welcome on any of these:

- **Globals.** The part-record `+0a` dynamic/mode byte, a few part-record flag
  bits, and the remaining common-B bytes (`+50`-`+52`, `+54`-`+58`, including
  a possible 4th Effect 2 parameter).
- **Track 7.** When it is a doubling layer and when a separate part.
- **Song chain counts.** Most counts look like repeats, but some (7, 19, 23)
  do not.
- **Header bytes.** Byte 2-3 of the song/pattern header; the fourth byte of
  bar-line records (`AA` in most songs, other values in some); the payload of
  `F1` records.
- **Track mask bits 5-7** of the directories.
- **Drum kit.** Effect-1-only rows and some pan/level combinations have not
  been observed on screen yet.
- **Sound.** The `+18` byte (varies 0-4) and the low bits of the octave byte.
- **Controllers 112, 126, 127.**
- **Velocity curve** of the 32 velocity levels.
- **WS1 and WS3.** All research used WS2 dumps, the same manual was printed
  for WS2 and WS400 so those are assumed to be identical; dumps from WS1 or 
  WS3 owners would confirm the format is shared.
