# GEM WS1 / WS2 / WS3 floppy format

> **Note:** this is the base format reference from the
> [gem-ws-to-midi](https://github.com/gcacace/gem-ws-to-midi) project, kept
> here unchanged. Its non-sequencer sections (Sounds, Drum kit map, Setups)
> have since been extended in
> [FORMAT-extended.md](FORMAT-extended.md), which adds the decoded
> voice/setup/drum-kit layouts and the SysEx memory-dump transport format.
> The sequencer sections (songs, styles, directories) are Gianluca Cacace's
> reverse-engineering and are preserved as-is in both documents.

This document describes the files that **GEM (General Music) WS1, WS2 and
WS3** (WS I, WS II, WS III) arranger workstations write to floppy disk, as far
as they have been reverse-engineered for [gem-ws-to-midi](README.md). It also
explains how each part was worked out, and lists what is still unknown.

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
- [Setups](#setups)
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
| `.GLO` | 12,294 | Setups section = `.ALL` `136C`-`4371` |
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
[this description of the SysEx structure](https://virtwo.blogspot.com/2014/07/gem-ws2-midi-system-exclusive-structure.html)).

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
| `136C` | 6 | Setups section header |
| `1372` | 89 | Current panel state (similar layout to a setup) |
| `13CB` | 128 x 96 | [Setups](#setups) |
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

128 records of 32 bytes from `000C`: an 8-character name, then 24 parameter
bytes (not decoded). Sounds 0-31 and 32-127 come with factory names (GRAND P,
PIANO, RHODX, ..., DRUMS at 31, DRUMKIT at 127); users can edit and rename
them, and some disks use the names as notes ("Taste", "32 oder").

The converter maps sound names to General MIDI programs. A renamed sound is
matched to the most similar named sound in the same dump, by comparing the 24
parameter bytes (at most 8 may differ).

## Drum kit map

88 entries of 4 bytes from `120C`, one per key from MIDI note 21 to 108. Byte
1 of each entry is the drum sound (sample) that key plays; bytes 0, 2 and 3
are per-key settings (not decoded).

In the factory kit, key *n* plays sample *n* − 36 (keys 36 to 106). Many dumps
use their own map, for example one laid out like General MIDI, so a drum note
must always be looked up in its own file's map.

The keyboard has 71 drum samples. Their General MIDI equivalents, as used by
the converter (WS note = the key that plays the sample in the factory kit):

| Sample | WS note | GM note | GM drum |
|---|---|---|---|
| 0 | 36 | 35 | Acoustic Bass Drum |
| 1 | 37 | 40 | Electric Snare |
| 2 | 38 | 38 | Acoustic Snare |
| 3 | 39 | 40 | Electric Snare |
| 4 | 40 | 48 | Hi-Mid Tom |
| 5 | 41 | 45 | Low Tom |
| 6 | 42 | 69 | Cabasa |
| 7 | 43 | 41 | Low Floor Tom |
| 8 | 44 | 54 | Tambourine |
| 9 | 45 | 43 | High Floor Tom |
| 10 | 46 | 56 | Cowbell |
| 11 | 47 | 37 | Side Stick |
| 12 | 48 | 75 | Claves |
| 13 | 49 | 76 | Hi Wood Block |
| 14 | 50 | 37 | Side Stick |
| 15 | 51 | 39 | Hand Clap |
| 16 | 52 | 50 | High Tom |
| 17 | 53 | 47 | Low-Mid Tom |
| 18 | 54 | 42 | Closed Hi-Hat |
| 19 | 55 | 43 | High Floor Tom |
| 20 | 56 | 44 | Pedal Hi-Hat |
| 21 | 57 | 70 | Maracas |
| 22 | 58 | 46 | Open Hi-Hat |
| 23 | 59 | 39 | Hand Clap |
| 24 | 60 | 36 | Bass Drum 1 |
| 25 | 61 | 51 | Ride Cymbal 1 |
| 26 | 62 | 38 | Acoustic Snare |
| 27 | 63 | 53 | Ride Bell |
| 28 | 64 | 48 | Hi-Mid Tom |
| 29 | 65 | 45 | Low Tom |
| 30 | 66 | 55 | Splash Cymbal |
| 31 | 67 | 41 | Low Floor Tom |
| 32 | 68 | 49 | Crash Cymbal 1 |
| 33 | 69 | 73 | Short Guiro |
| 34 | 70 | 52 | Chinese Cymbal |
| 35 | 71 | 74 | Long Guiro |
| 36 | 72 | 60 | Hi Bongo |
| 37 | 73 | 61 | Low Bongo |
| 38 | 74 | 63 | Open Hi Conga |
| 39 | 75 | 64 | Low Conga |
| 40 † | 76 | 76 | Hi Wood Block |
| 41 | 77 | 74 | Long Guiro |
| 42 | 78 | 79 | Open Cuica |
| 43 | 79 | 65 | High Timbale |
| 44 | 80 | 66 | Low Timbale |
| 45 | 81 | 68 | Low Agogo |
| 46 | 82 | 80 | Mute Triangle |
| 47 | 83 | 71 | Short Whistle |
| 48 | 84 | 69 | Cabasa |
| 49 | 85 | 70 | Maracas |
| 50 † | 86 | 38 | Acoustic Snare |
| 51 † | 87 | 46 | Open Hi-Hat |
| 52 † | 88 | 50 | High Tom |
| 53 † | 89 | 48 | Hi-Mid Tom |
| 54 | 90 | 70 | Maracas |
| 55 † | 91 | 45 | Low Tom |
| 56 † | 92 | 46 | Open Hi-Hat |
| 57 † | 93 | 69 | Cabasa |
| 58 † | 94 | 69 | Cabasa |
| 59 | 95 | 37 | Side Stick |
| 60 † | 96 | 40 | Electric Snare |
| 61 | 97 | 54 | Tambourine |
| 62 | 98 | 77 | Low Wood Block |
| 63 | 99 | 40 | Electric Snare |
| 64 | 100 | 42 | Closed Hi-Hat |
| 65 | 101 | 75 | Claves |
| 66 | 102 | 62 | Mute Hi Conga |
| 67 | 103 | 78 | Mute Cuica |
| 68 | 104 | 67 | High Agogo |
| 69 | 105 | 81 | Open Triangle |
| 70 † | 106 | 70 | Maracas |

† No disk author placed this sample on a General MIDI key; its name was
inferred from where it falls in the bar (backbeat, offbeats, fills).

## Setups

128 records of 96 bytes from `13CB` (the keyboard calls them "globals"):

| Records | Purpose |
|---|---|
| 0-31 | Keyboard setups (registrations), factory names "Welcome", "Love", ... |
| 32-63 | One per song slot: the sounds loaded when song slot *s* plays (record 32 + *s*) |
| 64-95 | One per user style: the sounds of user style *k* (record 64 + *k*) |
| 96-127 | One per built-in style |

Record layout:

| Offset | Size | Contents |
|---|---|---|
| `+00` | 7 | Name |
| `+07` | 2 | Unknown |
| `+09` | 5 x 13 | Part records for parts 0 to 4 (= keyboard tracks 0 to 4) |
| `+4A` | 22 | Global settings (not decoded) |

Part record: `[volume/flags] [sound number] [part number] ...`, followed by
what looks like a key range (bytes 4 and 5, `15`-`6C` = the whole keyboard)
and other settings.

Songs that contain no program changes play with the sounds of their setup.
Some dumps keep stale or placeholder setups (all parts on an unnamed sound),
which the converter ignores.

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
  note-on with velocity 0.
- **Program changes** use the keyboard's sound numbers (31 = DRUMS,
  127 = DRUMKIT). A song recorded with a style starts with program changes
  setting the style's sounds.
- **Other controllers** seen: 1 (modulation), 64 (sustain pedal), 112, 123,
  126, 127.

## Tracks

| Track | Use |
|---|---|
| 0 | Drums (through the [drum kit map](#drum-kit-map)) |
| 1 | Bass |
| 2-6 | Chords and melody |
| 7 | Usually a layered second voice doubling another track; its controllers are stored on channel 5. In some songs a separate part (left-hand chords) |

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
built-in 5/4 style ("Take Five") at 166 BPM.

**Volume.** Many multi-part songs end with controller 7 ramping up to 127
over the last bars of the final part, and one song starts with it ramping
down from 124 to 12. Read as attenuation, these are the usual fade-out and
fade-in.

**Drum kit map.** GEM's "Midi Setup" disk contains a factory reset dump and
an `R_DRUM` dump that differs only in an 88-entry table: a remap of keys to
drum samples for playing General MIDI drum parts. That identified the table.
Across all dumps, 31 different custom maps exist; counting which General MIDI
key each author put each sample on named most of the 71 samples. The rest
were named from their rhythmic role (backbeat, offbeats, fills).

**Setups.** The 64 records after the keyboard setups carry names matching the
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

- **Setup fields.** Volume, octave and key range in the part records, the 2
  bytes after the name, and the 22 bytes of global settings (possibly style,
  tempo, effects).
- **Track 7.** When it is a doubling layer and when a separate part.
- **Song chain counts.** Most counts look like repeats, but some (7, 19, 23)
  do not.
- **Header bytes.** Byte 2-3 of the song/pattern header; the fourth byte of
  bar-line records (`AA` in most songs, other values in some); the payload of
  `F1` records.
- **Track mask bits 5-7** of the directories.
- **Drum kit side bytes** (bytes 0, 2, 3 of each key entry: probably level,
  pan, tuning).
- **Sound parameters** (24 bytes per sound).
- **Controllers 112, 126, 127.**
- **Velocity curve** of the 32 velocity levels.
- **WS1 and WS3.** All research used WS2 dumps; dumps from WS1 or WS3 owners
  would confirm the format is shared.
