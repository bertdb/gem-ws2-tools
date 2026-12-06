#!/usr/bin/python3
#
# This script translates incoming MIDI messages from a GEM WS1/2/3/400 
# into MIDI output suitable for a Roland Integra-7
#
# MIDI Program changes are mapped to a comparable voice using Bank Select MSB/LSB and Program changes
# Note numbers on a channel that has the DRUMS or DRUMKIT voice are mapped to General MIDI drum mapping
#
# Note: the mapping is not 100% complete, but is sufficient to map the demo songs and most built-in styles.
#
# Author: Bert de Bruijn


# This program requires pip install mido
import mido

# keep the last incoming program change for each channel. Used to check whether the current instrument on a channel needs drum mapping.
curpc=[0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0]

# GEM WS2 default instruments to Roland Integra-7 program change map
pcmap={
        0 : [89,64,0], # GRAND P
        1 : [89,64,5], # PIANO
        2 : [89,64,9], # RHODX
        3 : [95,72,57], # FMPNO
        4 : [89,65,37], # VIBES
        5 : [89,65,41], # MARIMBA
        6 : [89,64,33], # CLAVI
        7 : [121,0,6], # HARPSI
        8 : [89,65,22], # GUITAR
        9 : [89,64,98], # JAZZGTR
        10 : [89,64,113], # LEADGTR
        11 : [89,64,73], # FUNKGTR
        12 : [89,65,6], # A.BASS
        13 : [87,65,12], # E.BASS
        14 : [89,65,16], # FLANGED
        15 : [89,65,13], # SLAP
        16 : [87,70,55], # BRASS
        17 : [89,65,106], # T.SAX
        18 : [89,65,102], # S.SAX
        19 : [89,65,96], # TROMB.
        20 : [89,65,89], # TRUMPET
        21 : [89,65,101], # FL.HORN
        22 : [89,65,116], # FLUTE
        23 : [87,65,102], # OBOE
        24 : [89,64,58], # ORGAN 1
        25 : [89,64,67], # ORGAN 2
        26 : [87,64,45], # ORGAN 3
        27 : [0,0,27], # PLECTRA
        28 : [89,65,84], # CHOIR
        29 : [89,65,74], # STRINGS
        30 : [89,65,14], # BASS.pk
        31 : [88,64,0], # DRUMS
        32 : [89,64,0], # GRANDmf
        33 : [89,64,0], # GRANDff
        34 : [89,64,9], # RHODXff
        35 : [95,72,57], # FMPNOmf
        36 : [95,72,57], # FMPNOff
        38 : [87,70,55], # BRASSff
        39 : [89,65,54], # HARP
        41 : [89,65,74], # STRINGf
        48 : [89,65,30], # ACCORD
        52 : [89,65,114], # CLARIN
        57 : [95,67,47], # PULSE
        58 : [95,66,82], # SAWTH
        60 : [89,65,60], # VIOLIN
        62 : [95,66,89], # SYNTH 3 
        63 : [89,64,59], # ORGAN 5
        76 : [89,65,6], # a.bass
        77 : [95,68,75], # e.bass
        94 : [89,65,14], # bass.pk
        122 : [95,66,83], #  SAWTH1
        126 : [95,71,77], # sin_pul
        127 : [88,64,0] # drumkit
}

drummap={
        36 : 36, # BD - GATE
        38 : 38, # SD 1
        39 : 38, # SD 2
        40 : 48, # TOM ROOM 1
        41 : 45, # TOM ROOM 2
        42 : 69, # CABASA
        44 : 54, # TAMBOURINE SHORT / LONG 
        46 : 44, # COWBELL
        47 : 37, # RIMSHOT
        48 : 36, # BD - JAZZ
        49 : 38, # BRUSH 1 / 2
        50 : 39, # SD 3 / 4
        51 : 38, # SD 5
        52 : 48, # TOM 1
        53 : 45, # TOM 2
        54 : 42, # HH CLOSED 1 / 2 
        55 : 41, # TOM 3
        56 : 44, # HH FOOT 1
        57 : 76, # BLOCK 1 / CLAVES
        58 : 46, # HH OPEN 1
        59 : 99, # CLAPS
        60 : 36, # BD DRUM 1
        61 : 51, # RIDE
        62 : 38, # SD 6
        63 : 53, # RIDE CUP
        64 : 48, # EL. TOM 1
        65 : 45, # EL. TOM 2
        66 : 55, # SPLASH
        67 : 41, # EL. TOM 3
        68 : 49, # CRASH 1
        70 : 57, # CRASH 2
        72 : 36, # BONGO HIGH
        73 : 37, # BONGO LOW
        74 : 63, # CONGA HIGH / SLAP
        75 : 64, # CONGA LOW
        76 : 64, # TUMBA
        79 : 65, # TIMBALE HIGH
        80 : 66, # TIMBALE LOW
        81 : 68, # AGOGO LOW / HIGH
        82 : 81, # TRIANGLE
        107 : 37 # unlisted but used in TUNING demo as cross-stick
}

# unused
drummap2={
        24 : 24,
        25 : 1,
        26 : 1,
        27 : 26,
        28 : 36,
        29 : 33,
        30 : 57,
        31 : 29,
        32 : 42,
        33 : 1,
        34 : 43,
        35 : 25,
        36 : 24,
        37 : 1,
        38 : 1,
        39 : 1,
        40 : 1,
        41 : 1,
        42 : 30,
        43 : 1,
        44 : 32,
        45 : 64,
        46 : 34,
        47 : 57,
        48 : 24,
        49 : 39,
        50 : 1,
        51 : 41,
        52 : 1,
        53 : 1,
        54 : 43,
        55 : 1,
        56 : 37,
        57 : 46,
        58 : 45,
        59 : 1,
        60 : 48,
        61 : 49,
        62 : 51,
        63 : 52,
        64 : 1,
        65 : 61,
        66 : 67,
        67 : 53,
        68 : 54,
        69 : 56,
        70 : 69,
        74 : 63,
        75 : 64,
        76 : 64,
        81 : 68
}

# Set up the MIDI input port
midiIN = mido.open_input('USB MIDI Interface:USB MIDI Interface MIDI 1 20:0')
midiOUT = mido.open_output('USB MIDI Interface:USB MIDI Interface MIDI 1 20:0')
midiOUT.panic()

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


midiOUT.panic()
