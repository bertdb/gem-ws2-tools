#!/usr/bin/python3
#
# This script translates incoming MIDI messages from a GEM WS1/2/3/400 
# into MIDI output suitable for a General MIDI 2 instrument
#
# MIDI Program changes are mapped to a comparable voice using Bank Select MSB/LSB and Program changes
# Note numbers on a channel that has the DRUMS or DRUMKIT voice are mapped to General MIDI drum mapping
#
# Note: the mapping is not 100% complete, but is sufficient to map the demo songs and most built-in styles.
#
# Author: Bert de Bruijn


# This program requires 
## pip install mido
## pip install python-rtmidi
import mido

# keep the last incoming program change for each channel. Used to check whether the current instrument on a channel needs drum mapping.
curpc=[0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]


# GEM WS2 default instruments to Roland Integra-7 program change map
pcmap={
        0 : [0,0,0], # GRAND P
        1 : [0,0,1], # PIANO
        2 : [0,0,4], # RHODX
        3 : [0,2,4], # FMPNO
        4 : [0,0,11], # VIBES
        5 : [0,0,12], # MARIMBA
        6 : [0,0,7], # CLAVI
        7 : [0,0,6], # HARPSI
        8 : [0,0,24], # GUITAR
        9 : [0,0,26], # JAZZGTR
        10 : [0,0,29], # LEADGTR
        11 : [0,0,28], # FUNKGTR
        12 : [0,0,32], # A.BASS
        13 : [0,2,34], # E.BASS
        14 : [0,0,33], # FLANGED
        15 : [0,0,36], # SLAP
        16 : [0,0,61], # BRASS
        17 : [0,0,66], # T.SAX
        18 : [0,0,64], # S.SAX
        19 : [0,0,57], # TROMB.
        20 : [0,0,56], # TRUMPET
        21 : [0,0,69], # FL.HORN
        22 : [0,0,73], # FLUTE
        23 : [0,0,68], # OBOE
        24 : [0,0,16], # ORGAN 1
        25 : [0,0,19], # ORGAN 2
        26 : [0,0,17], # ORGAN 3
        27 : [0,2,25], # PLECTRA
        28 : [0,0,53], # CHOIR
        29 : [0,0,48], # STRINGS
        30 : [0,1,33], # BASS.pk
        31 : [120,32,0], # DRUMS
        32 : [0,0,0], # GRANDmf
        33 : [0,0,0], # GRANDff
        34 : [0,0,4], # RHODXff
        35 : [0,2,4], # FMPNOmf
        36 : [0,2,4], # FMPNOff
        38 : [0,0,61], # BRASSff
        39 : [0,0,46], # HARP
        41 : [0,0,48], # STRINGf
        48 : [0,0,21], # ACCORD
        52 : [0,0,71], # CLARIN
        53 : [0,2,16], # ORGAN 4
        57 : [0,0,60], # PULSE
        58 : [0,0,81], # SAWTH
        60 : [0,0,40], # VIOLIN
        62 : [0,2,81], # SYNTH 3 
        63 : [0,0,18], # ORGAN 5
        76 : [0,0,32], # a.bass
        77 : [0,0,34], # e.bass
        94 : [0,1,33], # bass.pk
        122 : [0,1,81], #  SAWTH1
        126 : [0,2,81], # sin_pul
        127 : [120,32,0] # drumkit
}

velocitySwitch = 105

drummap={
            # undocumented, below keyboard range of WS2, copy of:
        21 : 37, # kit 1 C
        22 : 37, # kit 1 C#
        23 : 37, # kit 1 D
            # undocumented, below keyboard range of WS2, copy of:
        24 : 37, # kit 1 D#
        25 : 37, # kit 1 E
        26 : 37, # kit 1 F
        27 : 37, # kit 1 F#
        28 : 37, # kit 1 G
        29 : 37, # kit 1 G#
        30 : 37, # kit 1 A
        31 : 37, # kit 1 A#
        32 : 37, # kit 1 B
        33 : 35, # kit 2 C
        34 : 38, # kit 2 C#
        35 : 38, # kit 2 D
            # kit 1
        36 : 35, # BD - GATE
        37 : 38, # SNARE NOISE
        38 : 38, # SD 1 long
        39 : 38, # SD 2 short
        40 : 48, # TOM ROOM 1
        41 : 47, # TOM ROOM 2
        42 : 69, # CABASA
        43 : 45, # TOM ROOM 3
        44 : 54, # TAMBOURINE SHORT / LONG 
        45 : 41,  # TOM ROOM 4
        46 : 44, # COWBELL
        47 : 37, # RIMSHOT
            # kit 2
        48 : 35, # BD - JAZZ
        49 : 38, # BRUSH 1 / 2
        50 : 38, # SD 3 / 4
        51 : 38, # SD 5
        52 : 48, # TOM 1
        53 : 47, # TOM 2
        54 : 42, # HH CLOSED 1 / 2 
        55 : 45, # TOM 3
        56 : 44, # HH FOOT 1
        57 : 76, # BLOCK 1 / CLAVES
        1057 : 75, # claves
        58 : 46, # HH OPEN 1
        59 : 99, # CLAPS, 39 in GM
            # kit 3
        60 : 36, # BD DRUM 1
        61 : 51, # RIDE
        62 : 38, # SD 6
        63 : 53, # RIDE CUP
        64 : 48, # EL. TOM 1
        65 : 47, # EL. TOM 2
        66 : 55, # SPLASH
        67 : 45, # EL. TOM 3
        68 : 49, # CRASH 1
        69 : 58, # VIBRA SLAP
        70 : 57, # CRASH 2
        71 : 83, # BELLS
            # percussion
        72 : 60, # BONGO HIGH
        73 : 61, # BONGO LOW
        74 : 63, # CONGA HIGH / SLAP
        1074 : 62, # conga slap
        75 : 64, # CONGA LOW
        76 : 87, # TUMBA (mapped to GM2 open surdo)
        77 : 74, # GUIRO
        78 : 79, # QUICA 1 / 2
        1078 : 78, # mute ciuca
        79 : 65, # TIMBALE HIGH
        80 : 66, # TIMBALE LOW
        81 : 68, # AGOGO LOW / HIGH
        1081 : 67, # agogo high
        82 : 80, # TRIANGLE
        83 : 71, # WHISTLE
        107 : 37 # undocumented but used in TUNING demo as cross-stick
}

# Set up the MIDI input port
# list with mido.get_output_names()
for availablePort in mido.get_output_names():
    if "USB MIDI" in availablePort:
        chosenPort = availablePort
midiIN = mido.open_input(chosenPort)
#midiIN = mido.open_input('USB MIDI Interface:USB MIDI Interface MIDI 1 28:0')
midiOUT = mido.open_output(chosenPort)
#midiOUT = mido.open_output('USB MIDI Interface:USB MIDI Interface MIDI 1 28:0')
midiOUT.panic()

GM_System_on = [0xF0, 0x7E, 0x7F, 0x09, 0x01, 0xF7]
GM_System_off = [0xF0, 0x7E, 0x7F, 0x09, 0x02, 0xF7]
GM2_System_on = [0xF0, 0x7E, 0x7F, 0x09, 0x03, 0xF7]

GMstart = mido.Message.from_bytes(GM_System_on)
GMstop = mido.Message.from_bytes(GM_System_off)
GM2start = mido.Message.from_bytes(GM2_System_on)

midiOUT.send(GMstart)
midiOUT.send(GM2start)
# Listen for MIDI messages
while True:
 for msg in midiIN.iter_pending():
    #print(msg)

    # map program changes
    if msg.type == 'program_change':
        curpc[msg.channel] = msg.program
        try:
            # send bank select messages first
            midiOUT.send(mido.Message('control_change', control=0, channel=msg.channel, value=pcmap[msg.program][0]))
            midiOUT.send(mido.Message('control_change', control=32, channel=msg.channel, value=pcmap[msg.program][1]))
            newprogram=pcmap[msg.program][2]
            msg.program=newprogram
        except:
            print("map error: " + str(msg))
    if msg.type == 'note_on':
        # if the current instrument is DRUMS, then do key mapping
        if curpc[msg.channel] == 31: 
            #print("Note " + str(msg.note) + " pressed with velocity " + str(msg.velocity) + " on channel " + str(msg.channel))
            if ( msg.note + 1000 in drummap ) and ( msg.velocity >= velocitySwitch ):
                try: 
                    newnote=drummap[msg.note + 1000]
                    msg.note=newnote
                except:
                    msg.velocity = velocitySwitch - 1
            else:
                try:
                    newnote=drummap[msg.note]
                    msg.note=newnote
                except:
                    print("map error: " + str(msg))
                    msg.note=1
            #print("New note " + str(msg.note) + " pressed with velocity " + str(msg.velocity) + " on channel " + str(msg.channel))
        #if msg.channel == 1:
        #    print("Bass note " + str(msg.note) + " pressed with velocity " + str(msg.velocity) + " on channel " + str(msg.channel))

    if msg.type == 'stop':
        midiOUT.panic()
    midiOUT.send(msg)

midiOUT.send(GMstop)
midiOUT.panic()
