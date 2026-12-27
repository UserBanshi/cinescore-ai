"""Curated multi-genre FL Studio 21 native generator & FX preset catalog."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class GeneratorPreset:
    id: str
    fst_rel: str
    role: str
    moods: Tuple[str, ...]
    min_midi: int
    max_midi: int
    default_channel_vol: int
    default_mixer_vol: int
    color_rgb: Tuple[int, int, int]
    description: str


@dataclass(frozen=True)
class FxPreset:
    id: str
    fst_rel: str
    category: str
    default_mix: int
    description: str


GENERATOR_PRESETS: Dict[str, GeneratorPreset] = {
    "sub_bass_2": GeneratorPreset(
        "sub_bass_2", r"Plugin presets\Generators\Sytrus\Bass\Sub bass 2.fst",
        "sub_bass", ("horror", "thriller", "dark", "ambient", "drama"),
        24, 45, 10800, 12800, (90, 35, 45),
        "Clean deep sub-bass weight (25-80Hz). Ideal for dread drones, heartbeats, and warm low foundation."
    ),
    "sub_bass": GeneratorPreset(
        "sub_bass", r"Plugin presets\Generators\Sytrus\Bass\Sub bass.fst",
        "sub_bass", ("calm", "ambient", "warm", "drama", "scifi"),
        24, 45, 11000, 12800, (60, 95, 130),
        "Round warm sub-bass sine/low harmonic foundation for calm, emotional, and atmospheric scenes."
    ),
    "deep_bass": GeneratorPreset(
        "deep_bass", r"Plugin presets\Generators\Sytrus\Bass\Deep.fst",
        "sub_bass", ("calm", "melancholy", "thriller", "noir", "ambient"),
        26, 48, 10200, 12400, (65, 60, 95),
        "Soft muffled sub-pulse with gentle transient, ideal for quiet room gravity and melancholic pedals."
    ),
    "depthcore": GeneratorPreset(
        "depthcore", r"Plugin presets\Generators\Sytrus\Bass\Depthcore.fst",
        "sub_bass", ("horror", "thriller", "impact", "dark", "scifi"),
        24, 44, 7200, 10800, (125, 22, 32),
        "Seismic dark abyss sub-growl for sudden_tension sub drops, impacts, and oppressive dread."
    ),
    "dx10_fm_sub": GeneratorPreset(
        "dx10_fm_sub", r"Plugin presets\Generators\Fruity DX10\FM Sub.fst",
        "sub_bass", ("action", "scifi", "cyber", "thriller", "warm"),
        28, 50, 10400, 12600, (45, 120, 145),
        "Punchy FM sub-bass for rhythmic driving action, synthwave, and clean modern tension."
    ),

    "satan_fm": GeneratorPreset(
        "satan_fm", r"Plugin presets\Generators\Sytrus\Bass\Satan FM.fst",
        "mid_bass", ("horror", "terror", "industrial", "chase"),
        34, 56, 6200, 9800, (130, 20, 20),
        "Aggressive distorted FM bass growl for extreme menace, monster presence, and harsh climax."
    ),
    "metal_bass": GeneratorPreset(
        "metal_bass", r"Plugin presets\Generators\Sytrus\Bass\Metal.fst",
        "mid_bass", ("action", "chase", "rock", "cyber", "intense"),
        34, 58, 7000, 10400, (180, 65, 45),
        "Driven gritty metallic bass for high-energy chases, action, and aggressive kinetic motion."
    ),
    "electric_bass": GeneratorPreset(
        "electric_bass", r"Packs\Instruments\Bass\Ibanez.fst",
        "mid_bass", ("drama", "indie", "warm", "action", "noir"),
        34, 58, 9800, 11800, (165, 125, 65),
        "Real sampled Ibanez electric bass for grounded drama, noir grooves, and steady momentum."
    ),
    "orbital_bass": GeneratorPreset(
        "orbital_bass", r"Plugin presets\Generators\Sytrus\Bass\Orbital.fst",
        "mid_bass", ("scifi", "cyber", "action", "electronic"),
        33, 57, 7400, 10600, (55, 165, 195),
        "Resonant futuristic synth bass for sci-fi tension, night cityscapes, and kinetic pulses."
    ),
    "upright_bass": GeneratorPreset(
        "upright_bass", r"Packs\Instruments\Bass\Acoustic.fst",
        "mid_bass", ("noir", "jazz", "drama", "warm", "intimate"),
        34, 56, 10200, 12000, (140, 95, 55),
        "Real sampled woody acoustic upright bass for noir, intimate drama, tension pizzicato, and melancholic warmth."
    ),

    "sinister_pad": GeneratorPreset(
        "sinister_pad", r"Plugin presets\Generators\Sytrus\Pad\Sinister.fst",
        "pad", ("horror", "thriller", "suspense", "dark"),
        45, 74, 8800, 11400, (95, 40, 120),
        "Creeping dissonant horror pad for sustained suspense, minor-2nd clusters, and looming threat."
    ),
    "dark_woods": GeneratorPreset(
        "dark_woods", r"Plugin presets\Generators\Sytrus\Pad\Dark woods.fst",
        "pad", ("horror", "mystery", "noir", "claustrophobic"),
        45, 72, 6400, 10000, (68, 92, 66),
        "Wooden claustrophobic chamber pad for eerie mystery and slow-burn psychological tension."
    ),
    "alone_in_dark": GeneratorPreset(
        "alone_in_dark", r"Plugin presets\Generators\Sytrus\Pad\Alone in the dark.fst",
        "pad", ("horror", "isolation", "melancholy", "ambient"),
        45, 74, 6400, 10000, (65, 70, 105),
        "Cold hollow isolation pad for lonely wide shots, empty rooms, and psychological dread."
    ),
    "hell_pad": GeneratorPreset(
        "hell_pad", r"Plugin presets\Generators\Sytrus\Pad\Hell.fst",
        "pad", ("horror", "climax", "infernal", "dark"),
        45, 72, 5800, 9400, (145, 25, 45),
        "Dense oppressive dark swell for climax terror and overwhelming dread."
    ),
    "ashen_light": GeneratorPreset(
        "ashen_light", r"Plugin presets\Generators\Sytrus\Pad\Ashen light.fst",
        "pad", ("melancholy", "aftermath", "cold", "drama", "ambient"),
        48, 76, 7400, 10600, (115, 130, 150),
        "Pale grey, unsentimental aftermath pad for cold grief, emptiness, and quiet reflection."
    ),
    "atmosphere_pad": GeneratorPreset(
        "atmosphere_pad", r"Plugin presets\Generators\Sytrus\Pad\Ambiance.fst",
        "pad", ("ambient", "calm", "scifi", "contemplative"),
        48, 76, 8400, 11400, (70, 145, 185),
        "Lush floating ambient air pad for calm contemplation, nature vistas, and sci-fi wonder."
    ),
    "warm_pad": GeneratorPreset(
        "warm_pad", r"Plugin presets\Generators\Sytrus\Pad\Warm.fst",
        "pad", ("warm", "hopeful", "calm", "romantic", "drama"),
        48, 76, 6800, 10200, (215, 155, 85),
        "Rich golden analog pad for warmth, comfort, sunrise/sunset glow, and emotional safety."
    ),
    "dark_heaven": GeneratorPreset(
        "dark_heaven", r"Plugin presets\Generators\Sytrus\Pad\Dark heaven.fst",
        "pad", ("emotional", "bittersweet", "ambient", "scifi", "epic"),
        48, 76, 9400, 12000, (110, 115, 195),
        "Deep bittersweet celestial pad for awe, poignant drama, and cosmic stillness."
    ),
    "vangelis_pad": GeneratorPreset(
        "vangelis_pad", r"Plugin presets\Generators\Sytrus\Pad\Vangelis.fst",
        "pad", ("epic", "scifi", "cinematic", "wonder", "warm"),
        48, 76, 6600, 10200, (195, 140, 75),
        "Classic sweeping Blade-Runner-style cinematic synth brass-pad for grandeur and nostalgia."
    ),
    "ogun_crypt": GeneratorPreset(
        "ogun_crypt", r"Plugin presets\Generators\Ogun\Atmospheric\Moaning in the Crypt.fst",
        "pad", ("horror", "supernatural", "void", "tension"),
        44, 72, 7800, 10200, (80, 35, 105),
        "Hollow metallic spectral drone for supernatural presence, Micro-Freeze dread, and eerie ceilings."
    ),
    "cine_pad": GeneratorPreset(
        "cine_pad", r"Plugin presets\Generators\Harmless\Pads\Cinematic FG.fst",
        "pad", ("cinematic", "drama", "emotional", "warm", "epic", "ambient"),
        45, 76, 8600, 11200, (105, 140, 215),
        "[STUDIO] Silky modern Hollywood underscore pad (Harmless) — warm, lush, zero buzziness."
    ),
    "cs80_pad": GeneratorPreset(
        "cs80_pad", r"Plugin presets\Generators\Harmless\Pads\CS-80 Epic FG.fst",
        "pad", ("epic", "cinematic", "scifi", "warm", "emotional", "wonder"),
        45, 76, 8200, 11000, (220, 155, 80),
        "[STUDIO] Iconic Blade Runner / Vangelis CS-80 analog brass-pad (Harmless) for soaring swells."
    ),
    "boc_pad": GeneratorPreset(
        "boc_pad", r"Plugin presets\Generators\Harmless\Pads\BOC Pad NUC.fst",
        "pad", ("melancholy", "nostalgia", "intimate", "warm", "noir", "drama"),
        48, 76, 8800, 11400, (175, 135, 110),
        "[STUDIO] Boards-of-Canada style warm nostalgic analog tape pad (Harmless) for intimate drama."
    ),
    "nostromo_pad": GeneratorPreset(
        "nostromo_pad", r"Plugin presets\Generators\Harmless\Pads\Nostromo GOL.fst",
        "pad", ("dark", "noir", "thriller", "scifi", "mystery", "tension"),
        42, 72, 6800, 9800, (70, 95, 115),
        "[STUDIO] Deep Alien-inspired dark atmospheric sci-fi/noir pad (Harmless) for brooding suspense."
    ),
    "atlantis_pad": GeneratorPreset(
        "atlantis_pad", r"Plugin presets\Generators\Harmor\Pad\Atlantis.fst",
        "pad", ("ambient", "emotional", "wonder", "scifi", "calm", "cinematic"),
        48, 76, 7800, 10800, (65, 160, 195),
        "[STUDIO] Lush evolving additive cinema pad (Harmor) with crystalline air and deep movement."
    ),
    "big_swell_pad": GeneratorPreset(
        "big_swell_pad", r"Plugin presets\Generators\Harmor\Pad\Big swell.fst",
        "pad", ("epic", "climax", "emotional", "cinematic", "hopeful"),
        45, 76, 7800, 10800, (195, 115, 145),
        "[STUDIO] Sweeping orchestral-synth crescendo swell (Harmor) for liberation and climax arrivals."
    ),

    "cello": GeneratorPreset(
        "cello", r"Packs\Instruments\Orchestral\Strings Solo.fst",
        "strings_choir", ("drama", "melancholy", "horror", "chamber", "warm"),
        40, 69, 9800, 11800, (130, 50, 55),
        "Real sampled solo bowed orchestral strings/cello for chamber drama, elegy, and emotional countermelody."
    ),
    "total_brokeness": GeneratorPreset(
        "total_brokeness", r"Plugin presets\Generators\Sytrus\Synth string\Total brokeness.fst",
        "strings_choir", ("horror", "vertigo", "panic", "tragedy"),
        52, 84, 5800, 9800, (185, 55, 65),
        "Distressed, scraping unstable strings for terrifying ascents, dissonance, and psychological collapse."
    ),
    "violin_ensemble": GeneratorPreset(
        "violin_ensemble", r"Packs\Instruments\Orchestral\Strings Section.fst",
        "strings_choir", ("epic", "drama", "emotional", "hopeful", "action"),
        48, 86, 9800, 11800, (205, 165, 105),
        "Real sampled orchestral string section for lush emotional swells, epic elevation, and lyrical arcs."
    ),
    "choir": GeneratorPreset(
        "choir", r"Packs\Instruments\Orchestral\Choir Ooh.fst",
        "strings_choir", ("epic", "sacred", "horror", "wonder", "tragedy"),
        48, 76, 9600, 11600, (165, 130, 185),
        "[SAMPLED] Real multi-sampled vocal choir Ooh for solemn ritual, awe, tragedy, and warm ambient scale."
    ),
    "choir_ahh": GeneratorPreset(
        "choir_ahh", r"Packs\Instruments\Orchestral\Choir Ahh.fst",
        "strings_choir", ("epic", "climax", "hopeful", "wonder", "emotional"),
        48, 79, 9600, 11600, (190, 145, 210),
        "[SAMPLED] Real multi-sampled soaring vocal choir Ahh for triumphant climaxes and liberation swells."
    ),
    "pizzicato": GeneratorPreset(
        "pizzicato", r"Plugin presets\Generators\Sytrus\Orchestral\Pizzicato.fst",
        "keys_plucked", ("thriller", "mystery", "playful", "stealth", "tension"),
        48, 76, 6800, 10800, (182, 160, 112),
        "Crisp plucked orchestral strings for stealth, cautious anticipation, ticking tension, and intrigue."
    ),
    "deep_organ": GeneratorPreset(
        "deep_organ", r"Plugin presets\Generators\Sytrus\Organ\Deep.fst",
        "strings_choir", ("horror", "gothic", "solemn", "doom"),
        40, 72, 5800, 9600, (115, 45, 95),
        "Cathedral doom organ for gothic dread, fate, and massive solemn chords."
    ),
    "brass_ensemble": GeneratorPreset(
        "brass_ensemble", r"Packs\Instruments\Orchestral\Brass Section.fst",
        "strings_choir", ("epic", "action", "heroic", "climax", "intense"),
        43, 72, 9800, 11800, (215, 125, 45),
        "Real sampled orchestral brass section for heroic moments, high stakes, and monumental scale."
    ),
    "flute": GeneratorPreset(
        "flute", r"Packs\Instruments\Orchestral\Woodwind Section.fst",
        "lead_motif", ("calm", "warm", "pastoral", "melancholy", "intimate"),
        58, 86, 9600, 11600, (125, 195, 165),
        "Real sampled orchestral woodwind section for peaceful landscapes, tender memories, and intimate motifs."
    ),

    "brittle_piano": GeneratorPreset(
        "brittle_piano", r"Plugin presets\Generators\Sytrus\Piano\Brittle pi.fst",
        "keys_plucked", ("horror", "noir", "melancholy", "drama", "fragile"),
        48, 84, 9400, 11800, (186, 152, 86),
        "Haunted antique felt/brittle piano for fragile waltzes, lonely rooms, and sharp dissonant stabs."
    ),
    "grand_piano": GeneratorPreset(
        "grand_piano", r"Packs\Instruments\Keyboard\Stage Grand.fst",
        "keys_plucked", ("drama", "emotional", "calm", "warm", "epic", "melancholy"),
        40, 88, 10000, 12000, (220, 200, 165),
        "[SAMPLED] Real multi-sampled Stage Grand concert piano for lyrical themes, emotional pockets, and dramatic chords."
    ),
    "close_grand": GeneratorPreset(
        "close_grand", r"Packs\Instruments\Keyboard\Close Grand.fst",
        "keys_plucked", ("intimate", "noir", "melancholy", "drama", "warm", "calm"),
        40, 86, 10000, 12000, (205, 180, 145),
        "[SAMPLED] Real close-mic intimate concert grand piano (felt-like warmth) for solitary/noir moments."
    ),
    "jazz_guitar": GeneratorPreset(
        "jazz_guitar", r"Packs\Instruments\Guitar\Jazz.fst",
        "keys_plucked", ("noir", "warm", "intimate", "melancholy", "chill"),
        40, 76, 9800, 11800, (185, 135, 85),
        "[SAMPLED] Real hollow-body jazz guitar for smoky noir, warm intimate chords, and lyrical melodies."
    ),
    "strat_clean": GeneratorPreset(
        "strat_clean", r"Packs\Instruments\Guitar\Strat Pos A.fst",
        "keys_plucked", ("indie", "drama", "hopeful", "ambient", "warm"),
        40, 79, 9800, 11800, (175, 195, 215),
        "[SAMPLED] Real clean Stratocaster electric guitar for shimmering ambient arpeggios and emotional swells."
    ),
    "rhodes": GeneratorPreset(
        "rhodes", r"Packs\Instruments\Keyboard\Rhodes.fst",
        "keys_plucked", ("warm", "noir", "chill", "intimate", "romantic"),
        45, 82, 9800, 11800, (225, 170, 95),
        "Real sampled vintage Rhodes electric piano for intimate dialogue backing, sunset calm, and neo-noir reflections."
    ),
    "music_box": GeneratorPreset(
        "music_box", r"Plugin presets\Generators\Sytrus\Piano\Music box.fst",
        "lead_motif", ("horror", "innocence", "uncanny", "memory", "delicate"),
        60, 91, 9400, 12000, (130, 175, 215),
        "Delicate uncanny music box for signature leitmotifs, psychological horror, and fragile memories."
    ),
    "dx10_music_box": GeneratorPreset(
        "dx10_music_box", r"Plugin presets\Generators\Fruity DX10\Music Box.fst",
        "lead_motif", ("horror", "uncanny", "nostalgia", "mystery"),
        60, 91, 9800, 12000, (125, 180, 220),
        "Crisp metallic FM music box that cuts cleanly above dark drones and pads."
    ),
    "dx10_harpsichord": GeneratorPreset(
        "dx10_harpsichord", r"Plugin presets\Generators\Fruity DX10\Harpsichord.fst",
        "keys_plucked", ("horror", "baroque", "noir", "mystery", "tension"),
        48, 84, 8600, 11000, (150, 115, 175),
        "Sharp occult baroque harpsichord for tense chamber fragments and dramatic cascades."
    ),
    "clock_bell": GeneratorPreset(
        "clock_bell", r"Plugin presets\Generators\Sytrus\Bell\Clock.fst",
        "lead_motif", ("thriller", "tension", "panic", "countdown", "horror"),
        60, 86, 7600, 10800, (205, 165, 65),
        "Metallic ticking bell chime for countdown anxiety, thriller ostinatos, and stark time pressure."
    ),
    "glass_bell": GeneratorPreset(
        "glass_bell", r"Plugin presets\Generators\Sytrus\Bell\Glass.fst",
        "lead_motif", ("calm", "icy", "scifi", "mystery", "ambient"),
        64, 91, 6800, 10200, (150, 205, 225),
        "Crystalline high glass overtones for icy reflections, fragile wonder, and sparse accents."
    ),
    "cavebell": GeneratorPreset(
        "cavebell", r"Plugin presets\Generators\Sytrus\Bell\Cavebell pad.fst",
        "lead_motif", ("horror", "solemn", "epic", "ritual", "ambient"),
        45, 76, 9400, 12000, (160, 130, 70),
        "Deep resonant ceremonial bell-pad for ominous tolls, fate strikes, and cavernous echoes."
    ),
    "celesta": GeneratorPreset(
        "celesta", r"Plugin presets\Generators\Sytrus\Percussion\Celesta.fst",
        "lead_motif", ("melancholy", "calm", "magical", "aftermath", "warm"),
        60, 88, 8600, 11000, (165, 195, 215),
        "Gentle bittersweet celesta for tender memories, quiet aftermath, and delicate sparkle."
    ),
    "acoustic_nylon": GeneratorPreset(
        "acoustic_nylon", r"Packs\Instruments\Guitar\Classical Acoustic.fst",
        "keys_plucked", ("calm", "warm", "melancholy", "intimate", "drama"),
        40, 76, 9800, 11800, (200, 145, 90),
        "Real sampled classical acoustic nylon guitar (Santaolalla style) for solitary drama and warmth."
    ),
    "acoustic_steel": GeneratorPreset(
        "acoustic_steel", r"Plugin presets\Generators\Sytrus\Guitar\Acoustic steel.fst",
        "keys_plucked", ("warm", "hopeful", "road", "drama", "acoustic"),
        40, 76, 8400, 11200, (215, 160, 95),
        "Bright resonant steel acoustic guitar for hopeful journeys, open air, and rhythmic arpeggios."
    ),
    "dx10_harp": GeneratorPreset(
        "dx10_harp", r"Plugin presets\Generators\Fruity DX10\Harp.fst",
        "keys_plucked", ("calm", "magical", "warm", "emotional", "dreamy"),
        48, 84, 8400, 11200, (140, 210, 185),
        "Shimmering plucked harp for sweeping emotional arpeggios, serenity, and dreamy transitions."
    ),
    "broken_accordion": GeneratorPreset(
        "broken_accordion", r"Plugin presets\Generators\Sytrus\Experimental\Broken accordian.fst",
        "lead_motif", ("horror", "grotesque", "uncanny", "circus"),
        52, 79, 7600, 10600, (165, 55, 85),
        "Warped antique wheezing accordion for grotesque psychological dread and crooked waltzes."
    ),

    "arp_action": GeneratorPreset(
        "arp_action", r"Plugin presets\Generators\Sytrus\Arp\Action.fst",
        "arp_synth", ("action", "chase", "cyber", "intense"),
        48, 76, 6600, 10000, (235, 95, 55),
        "Driving high-energy rhythmic synth ostinato for chases, fast cuts, and urgent momentum."
    ),
    "arp_ambient": GeneratorPreset(
        "arp_ambient", r"Plugin presets\Generators\Sytrus\Arp\Ambient echoes.fst",
        "arp_synth", ("ambient", "scifi", "calm", "mystery"),
        52, 81, 6800, 10200, (90, 185, 225),
        "Hypnotic echoing ambient pulse for contemplative sci-fi, night drift, and slow tension."
    ),
    "arp_dreamy": GeneratorPreset(
        "arp_dreamy", r"Plugin presets\Generators\Sytrus\Arp\Dreamy.fst",
        "arp_synth", ("warm", "calm", "dreamy", "hopeful"),
        52, 81, 6800, 10200, (165, 150, 235),
        "Soft shimmering arpeggiated texture for warm nostalgia, wonder, and floating calm."
    ),

    "fpc_rock_kit": GeneratorPreset(
        "fpc_rock_kit", r"Plugin presets\Generators\FPC\Acoustic\HQ Rock Kit.fst",
        "percussion", ("action", "epic", "drama", "chase", "climax", "intense"),
        36, 55, 9600, 11600, (210, 95, 65),
        "[SAMPLED KIT] Real multi-velocity acoustic drum kit (Kick=36, Rim=37, Snare=38, Toms=41/45/48, CH=42, OH=46, Crash=49, Ride=51)."
    ),
    "fpc_jazz_kit": GeneratorPreset(
        "fpc_jazz_kit", r"Plugin presets\Generators\FPC\Acoustic\HQ Jazz Kit.fst",
        "percussion", ("noir", "intimate", "drama", "warm", "chill"),
        36, 55, 9200, 11200, (175, 130, 85),
        "[SAMPLED KIT] Real acoustic jazz/intimate drum kit (Kick=36, Snare=38, CH=42, Ride=51) for noir/human groove."
    ),
    "cinema_boom": GeneratorPreset(
        "cinema_boom", r"Packs\Drums (ModeAudio)\Toms\Collider Boom Boom 01.wv",
        "percussion", ("epic", "cinematic", "climax", "thriller", "drama", "impact"),
        48, 67, 9400, 11400, (165, 50, 45),
        "[WAV SAMPLE] Massive Hans-Zimmer-style studio cinematic boom (play MIDI 55-60; C5=60 native pitch)."
    ),
    "cinema_boom_splash": GeneratorPreset(
        "cinema_boom_splash", r"Packs\Drums (ModeAudio)\Cymbals\Collider Boom Splash.wv",
        "sfx", ("epic", "cinematic", "climax", "impact", "transition"),
        55, 65, 8600, 10800, (215, 145, 70),
        "[WAV SAMPLE] Cinematic trailer boom + metallic cymbal wash for major scene cuts & climaxes (MIDI 60)."
    ),
    "sub_cymbal": GeneratorPreset(
        "sub_cymbal", r"Packs\Drums (ModeAudio)\Cymbals\Collider Sub Cymbal.wv",
        "sfx", ("cinematic", "dark", "epic", "transition", "impact"),
        55, 65, 8600, 10800, (145, 125, 185),
        "[WAV SAMPLE] Deep sub-drop + shimmering cymbal tail for dramatic mood switches (MIDI 60)."
    ),
    "riser_cymbal": GeneratorPreset(
        "riser_cymbal", r"Packs\Risers\Riser Cymbal.wv",
        "sfx", ("cinematic", "transition", "swell", "climax", "epic", "warm"),
        58, 62, 8200, 10400, (230, 195, 110),
        "[WAV SAMPLE] Real studio reverse-cymbal riser swell — trigger ~2s before a cut or climax (MIDI 60)."
    ),
    "riser_dark": GeneratorPreset(
        "riser_dark", r"Packs\Risers\Riser Ghost.wv",
        "sfx", ("thriller", "dark", "horror", "suspense", "transition"),
        58, 62, 7800, 10000, (115, 75, 155),
        "[WAV SAMPLE] Eerie dark atmospheric riser leading into tension drops or reveals (MIDI 60)."
    ),
    "riser_choir": GeneratorPreset(
        "riser_choir", r"Packs\SFX\FX Choir Swell.wav",
        "sfx", ("epic", "emotional", "cinematic", "wonder", "transition"),
        58, 62, 8400, 10600, (185, 150, 220),
        "[WAV SAMPLE] Ethereal cinematic choir swell for emotional transitions and liberation moments (MIDI 60)."
    ),
    "reverse_strings": GeneratorPreset(
        "reverse_strings", r"Packs\SFX\FX Drone Strings Rev.wav",
        "sfx", ("cinematic", "drama", "emotional", "thriller", "transition"),
        58, 62, 8400, 10600, (165, 145, 195),
        "[WAV SAMPLE] Lush reverse orchestral strings swell into scene switches (MIDI 60)."
    ),
    "bass_drop_sfx": GeneratorPreset(
        "bass_drop_sfx", r"Packs\SFX\SFX Bass Sweep Drop.wav",
        "sfx", ("cinematic", "thriller", "action", "impact", "dark"),
        55, 62, 8600, 10800, (150, 45, 55),
        "[WAV SAMPLE] Clean sub-bass sweep drop for sudden visual impacts and tension cuts (MIDI 60)."
    ),
    "anvil_hit": GeneratorPreset(
        "anvil_hit", r"Packs\SFX\SFX Anvil.wav",
        "sfx", ("epic", "industrial", "horror", "action", "impact"),
        55, 65, 8600, 10800, (155, 165, 175),
        "[WAV SAMPLE] Real metallic anvil strike for dramatic fate/shock hitpoints (MIDI 60)."
    ),
    "studio_kick": GeneratorPreset(
        "studio_kick", r"Packs\Drums (ModeAudio)\Kicks\Attack Kick 01.wv",
        "percussion", ("action", "cinematic", "chase", "electronic", "drama"),
        55, 64, 9200, 11200, (220, 75, 75),
        "[WAV SAMPLE] Punchy boutique ModeAudio studio kick drum (play MIDI 60)."
    ),
    "studio_snare": GeneratorPreset(
        "studio_snare", r"Packs\Drums (ModeAudio)\Snares\Attack Snare 01.wv",
        "percussion", ("action", "cinematic", "chase", "electronic", "drama"),
        55, 64, 8800, 10800, (235, 145, 75),
        "[WAV SAMPLE] Crisp boutique ModeAudio studio snare drum (play MIDI 60)."
    ),
    "studio_hat": GeneratorPreset(
        "studio_hat", r"Packs\Drums (ModeAudio)\Hi Hats\Attack Hat 01.wv",
        "percussion", ("action", "chase", "thriller", "electronic"),
        55, 65, 7600, 9800, (215, 200, 120),
        "[WAV SAMPLE] Tight boutique ModeAudio studio hi-hat (play MIDI 60)."
    ),
    "studio_tom_low": GeneratorPreset(
        "studio_tom_low", r"Packs\Drums (ModeAudio)\Toms\Collider Boom Tom low.wv",
        "percussion", ("epic", "cinematic", "drama", "action", "thriller"),
        48, 65, 9200, 11200, (145, 70, 45),
        "[WAV SAMPLE] Deep cinematic orchestral/trailer low tom for rolling builds and pulse (MIDI 55-62)."
    ),
    "studio_crash": GeneratorPreset(
        "studio_crash", r"Packs\Drums\Cymbals\Grv Crash 01.wav",
        "percussion", ("epic", "action", "climax", "drama", "cinematic"),
        58, 64, 7800, 10000, (235, 215, 130),
        "[WAV SAMPLE] Real recorded acoustic crash cymbal for climax arrivals (MIDI 60)."
    ),
    "studio_perc_tap": GeneratorPreset(
        "studio_perc_tap", r"Packs\Drums (ModeAudio)\Percussion\Attack GlassTap 01.wv",
        "percussion", ("thriller", "mystery", "ambient", "stealth", "clock"),
        55, 67, 7800, 9800, (150, 175, 190),
        "[WAV SAMPLE] Crisp organic glass/wood studio percussion pulse for subtle rhythmic tension (MIDI 60)."
    ),
    "timpani": GeneratorPreset(
        "timpani", r"Packs\Drums (ModeAudio)\Toms\Collider Boom Tom low.wv",
        "percussion", ("epic", "horror", "climax", "action", "drama"),
        48, 64, 9000, 11200, (135, 70, 40),
        "[WAV SAMPLE] Deep cinematic booming timpani/low-tom sample for tension rolls & climax hits (MIDI 55-62)."
    ),
    "sytrus_kick": GeneratorPreset(
        "sytrus_kick", r"Packs\Drums (ModeAudio)\Kicks\Attack Kick 01.wv",
        "percussion", ("action", "chase", "electronic", "intense"),
        55, 64, 9000, 11200, (220, 75, 75),
        "[WAV SAMPLE] Punchy studio kick drum for driving action beats and heartbeat thumps (MIDI 60)."
    ),
    "reverb_kick": GeneratorPreset(
        "reverb_kick", r"Packs\Drums (ModeAudio)\Toms\Collider Boom Boom 01.wv",
        "percussion", ("epic", "cinematic", "dark", "tension"),
        52, 64, 9000, 11200, (175, 60, 75),
        "[WAV SAMPLE] Boomy cinematic trailer impact kick for slow-motion tension pulses (MIDI 60)."
    ),
    "sytrus_snare": GeneratorPreset(
        "sytrus_snare", r"Packs\Drums (ModeAudio)\Snares\Attack Snare 01.wv",
        "percussion", ("action", "chase", "electronic", "intense"),
        55, 64, 8600, 10800, (235, 145, 75),
        "[WAV SAMPLE] Crisp studio snare for fast action percussion grooves (MIDI 60)."
    ),
    "sytrus_hihat": GeneratorPreset(
        "sytrus_hihat", r"Packs\Drums (ModeAudio)\Hi Hats\Attack Hat 01.wv",
        "percussion", ("action", "chase", "thriller", "electronic"),
        55, 65, 7600, 9800, (215, 200, 120),
        "[WAV SAMPLE] Tight studio hi-hat momentum for chase pacing and urgent pulse (MIDI 60)."
    ),
    "woodblock": GeneratorPreset(
        "woodblock", r"Plugin presets\Generators\Drumpad\Percussions\WoodBlock 01.fst",
        "percussion", ("thriller", "horror", "stealth", "clock"),
        54, 72, 7800, 9800, (125, 120, 105),
        "Dry wooden room clock tick / subtle anxious percussive tap."
    ),
    "muted_drum": GeneratorPreset(
        "muted_drum", r"Plugin presets\Generators\Drumpad\Percussions\Muted Drum 01.fst",
        "percussion", ("thriller", "horror", "heartbeat", "drama"),
        48, 68, 8400, 11000, (140, 55, 50),
        "Chest-like muffled thud for physiological heartbeat (lub-DUB) and quiet dread."
    ),
    "lofi_click": GeneratorPreset(
        "lofi_click", r"Plugin presets\Generators\Drumpad\Percussions\Lo-Fi Click 01.fst",
        "percussion", ("horror", "glitch", "thriller", "scifi"),
        54, 72, 7600, 9600, (150, 150, 145),
        "Nervous micro-click percussion for frantic ratchets and digital/PS1 grit."
    ),
    "war_drum": GeneratorPreset(
        "war_drum", r"Packs\Drums (ModeAudio)\Toms\Collider Boom Boom 01.wv",
        "percussion", ("epic", "horror", "ritual", "action"),
        52, 64, 9200, 11400, (145, 45, 35),
        "[WAV SAMPLE] Heavy ceremonial low war drum / cinematic boom strike (MIDI 56-60)."
    ),
    "industrial_metal": GeneratorPreset(
        "industrial_metal", r"Packs\SFX\SFX Anvil.wav",
        "sfx", ("horror", "climax", "industrial", "impact"),
        55, 64, 8600, 10800, (135, 145, 155),
        "[WAV SAMPLE] Harsh metallic anvil clang impact for sudden shock hitpoints (MIDI 60)."
    ),
    "crack_sfx": GeneratorPreset(
        "crack_sfx", r"Plugin presets\Generators\Drumpad\Sound FX\Crack.fst",
        "sfx", ("horror", "impact", "snap", "shock"),
        55, 68, 9400, 11800, (235, 50, 50),
        "Sharp bone/wood snap transient SFX for sudden visual impact hitpoints."
    ),
    "crash_cymbal": GeneratorPreset(
        "crash_cymbal", r"Packs\Drums\Cymbals\Grv Crash 01.wav",
        "percussion", ("epic", "action", "climax", "drama"),
        58, 64, 7800, 10000, (235, 215, 130),
        "[WAV SAMPLE] Real recorded acoustic cymbal crash accent for climax arrivals (MIDI 60)."
    ),
}


FX_PRESETS: Dict[str, FxPreset] = {
    "eq_master_cut": FxPreset(
        "eq_master_cut", r"Plugin presets\Effects\Fruity Parametric EQ 2\Mastering\20Hz + 18kHz cut.fst",
        "eq", 12800, "Clean sub-20Hz rumble & >18kHz air cut for headroom."
    ),
    "eq_low_rolloff": FxPreset(
        "eq_low_rolloff", r"Plugin presets\Effects\Fruity Parametric EQ 2\Mastering\Quick Low Roll-Off.fst",
        "eq", 12800, "Rolls off mud below 120Hz on non-bass tracks."
    ),
    "eq_vocal_carve": FxPreset(
        "eq_vocal_carve", r"Plugin presets\Effects\Fruity Parametric EQ 2\Mastering\Radio.fst",
        "eq", 5500, "Narrow/sculpted midrange character or lo-fi filter."
    ),
    "rev_small": FxPreset(
        "rev_small", r"Plugin presets\Effects\Fruity Reeverb 2\Small Studio.fst",
        "reverb", 2200, "Subtle intimate acoustic studio room (clean, never muddy)."
    ),
    "rev_hall": FxPreset(
        "rev_hall", r"Plugin presets\Effects\Fruity Reeverb 2\Large Hall.fst",
        "reverb", 2600, "Gentle concert hall air (controlled wet mix for clarity)."
    ),
    "rev_cathedral": FxPreset(
        "rev_cathedral", r"Plugin presets\Effects\Fruity Reeverb 2\Cathedral.fst",
        "reverb", 3000, "Spacious sacred hall reverb (use sparingly)."
    ),
    "rev_library": FxPreset(
        "rev_library", r"Plugin presets\Effects\Fruity Convolver\Chambers\Library (Door Closed-Back).fst",
        "reverb", 2400, "Realistic wooden room convolution impulse."
    ),
    "delay_tape": FxPreset(
        "delay_tape", r"Plugin presets\Effects\Fruity Delay 3\Tape.fst",
        "delay", 2200, "Warm fluttering analog tape echo."
    ),
    "delay_diffused": FxPreset(
        "delay_diffused", r"Plugin presets\Effects\Fruity Delay 3\Diffused.fst",
        "delay", 2600, "Lush smeared ambient echo cloud."
    ),
    "delay_pingpong": FxPreset(
        "delay_pingpong", r"Plugin presets\Effects\Fruity Delay 3\Ping pong.fst",
        "delay", 2400, "Wide stereo rhythmic bounce."
    ),
    "chorus_vintage": FxPreset(
        "chorus_vintage", r"Plugin presets\Effects\Vintage Chorus\Retro Chorus MKI.fst",
        "modulation", 3200, "Warm analog ensemble width & pitch shimmer."
    ),
    "lofi_dist": FxPreset(
        "lofi_dist", r"Plugin presets\Effects\Distructor\Distortion\Lofi.fst",
        "grit", 1800, "Subtle PS1/tape bit-crushed edge (ONLY for explicit PS1/VHS horror!)."
    ),
    "squeeze_grit": FxPreset(
        "squeeze_grit", r"Plugin presets\Effects\Fruity Squeeze\Grit.fst",
        "grit", 1500, "Crisp retro digital saturation."
    ),
    "maximus_tape": FxPreset(
        "maximus_tape", r"Plugin presets\Effects\Maximus\Mastering\Tape limiter.fst",
        "mastering", 7600, "Gentle cinematic tape glue (parallel wet mix preserves transients)."
    ),
    "maximus_warm": FxPreset(
        "maximus_warm", r"Plugin presets\Effects\Maximus\Mastering\Slight warmness.fst",
        "mastering", 8400, "Gentle low-mid warmth & mastering polish."
    ),
    "maximus_clear": FxPreset(
        "maximus_clear", r"Plugin presets\Effects\Maximus\Mastering\Clear master.fst",
        "mastering", 8400, "Transparent punchy modern master."
    ),
    "limiter_default": FxPreset(
        "limiter_default", r"Plugin presets\Effects\Fruity Limiter\Default.fst",
        "mastering", 12800, "Brickwall safety limiter preventing 0dBFS clipping."
    ),
}


GENERATOR_PRESETS.update({
    "piezo_guitar": GeneratorPreset(
        "piezo_guitar", r"Packs\Instruments\Guitar\Piezo.fst",
        "keys_plucked", ("melancholy", "drama", "noir", "ambient", "survival", "warm"),
        40, 76, 9800, 11400, (175, 130, 82),
        "[LIVE ACOUSTIC] Raw piezo acoustic-electric plucked guitar — woody TLOU/ronroco intimacy."
    ),
    "strat_mute": GeneratorPreset(
        "strat_mute", r"Packs\Instruments\Guitar\Strat Mute.fst",
        "keys_plucked", ("thriller", "noir", "suspense", "action", "dark", "tension"),
        40, 72, 9200, 11000, (110, 125, 145),
        "[LIVE ACOUSTIC] Palm-muted electric guitar — organic stealth pulse & coiled noir tension."
    ),
    "strat_tremolo": GeneratorPreset(
        "strat_tremolo", r"Packs\Instruments\Guitar\Strat Tremelo.fst",
        "pad", ("noir", "melancholy", "ambient", "drama", "thriller", "survival"),
        44, 76, 8600, 10800, (95, 120, 165),
        "[LIVE ACOUSTIC] Haunting vintage stereo tremolo electric guitar swells (TLOU / neo-noir)."
    ),
    "dark_piano": GeneratorPreset(
        "dark_piano", r"Plugin presets\Generators\FL Keys\Dark Piano.fst",
        "keys_plucked", ("noir", "melancholy", "horror", "drama", "mystery", "dark"),
        33, 84, 9000, 11000, (82, 86, 98),
        "[LIVE ACOUSTIC] Intimate darkened close-miked piano for quiet dread and fragile memory."
    ),
    "broken_piano": GeneratorPreset(
        "broken_piano", r"Plugin presets\Generators\FL Keys\Broken Piano.fst",
        "keys_plucked", ("horror", "noir", "isolation", "dark", "mystery"),
        36, 84, 8600, 10600, (105, 82, 86),
        "[LIVE ACOUSTIC] Weathered antique piano echoes for abandoned rooms, corridors, and cold reveals."
    ),
})


ACOUSTIC_PRESET_IDS = (
    "upright_bass", "electric_bass", "sub_bass", "sub_bass_2", "deep_bass",
    "grand_piano", "close_grand", "dark_piano", "broken_piano", "rhodes",
    "acoustic_nylon", "piezo_guitar", "jazz_guitar", "strat_clean", "strat_mute", "strat_tremolo",
    "warm_pad", "dark_heaven", "boc_pad", "atlantis_pad", "big_swell_pad",
    "cello", "violin_ensemble", "flute", "choir", "choir_ahh", "brass_ensemble",
    "fpc_jazz_kit", "fpc_rock_kit", "studio_kick", "studio_snare", "studio_hat",
    "studio_crash", "studio_tom_low", "studio_perc_tap", "timpani",
    "cinema_boom", "cinema_boom_splash", "sub_cymbal", "riser_cymbal", "riser_choir", "reverse_strings",
)

COLOR_PRESET_IDS = (
    "pizzicato", "woodblock", "celesta", "music_box",
    "orbital_bass", "brittle_piano", "deep_organ", "arp_action", "riser_dark", "bass_drop_sfx",
)

CLEAN_FX_IDS = (
    "eq_master_cut", "eq_low_rolloff", "rev_small", "rev_hall", "rev_cathedral",
    "rev_library", "delay_tape", "delay_diffused", "chorus_vintage", "maximus_warm", "maximus_clear",
)


def format_preset_catalog_for_prompt() -> str:
    """List available palette options and playable registers for the composer."""
    lines: List[str] = [
        "### FL STUDIO PALETTE (use exact `preset_id` strings)"
    ]
    by_role: Dict[str, List[GeneratorPreset]] = {}
    for pid in ACOUSTIC_PRESET_IDS + COLOR_PRESET_IDS:
        p = GENERATOR_PRESETS[pid]
        by_role.setdefault(p.role, []).append(p)
    for role, items in by_role.items():
        lines.append(f"\n[{role.upper()}]")
        for p in items:
            moods = ",".join(p.moods)
            lines.append(
                f"- `{p.id}` (MIDI {p.min_midi}-{p.max_midi}, moods: {moods}): {p.description}"
            )
    lines.append("\n### CLEAN STUDIO FX PRESETS (use sparingly!)")
    for fid in CLEAN_FX_IDS:
        fx = FX_PRESETS[fid]
        lines.append(f"- `{fx.id}` ({fx.category}, default_mix={fx.default_mix}): {fx.description}")
    return "\n".join(lines)
