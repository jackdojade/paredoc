#!/usr/bin/env python3
# Required Notice: Copyright 2026 Viktar Hryhoryeu
"""paredoc — Token-efficient ASD-STE100 Issue 9 analyzer, verifier, lookup, and chunker.

Designed to minimize LLM token usage by running deterministic dictionary lookups
and context-aware rule checks locally before and after LLM rewriting.
Zero external dependencies (Python 3.9+ stdlib only).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from paredoc import __version__
from paredoc.build_dict import (
    build_from_markdown,
    build_from_pdf,
    default_dict_path,
    missing_dict_instructions,
    resolve_dict_path,
)

PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parent.parent
DICT_PATH = default_dict_path()

# Unicode quote/apostrophe normalization for rule matching
APOSTROPHE_TRANS = str.maketrans({"\u2019": "'", "\u2018": "'", "\u02bc": "'", "`": "'"})

# Rule 4.2: Contractions (ASCII after apostrophe normalization)
CONTRACTION_RE = re.compile(
    r"\b(?:"
    r"don't|doesn't|didn't|won't|wouldn't|can't|couldn't|shouldn't|shan't|"
    r"isn't|aren't|wasn't|weren't|hasn't|haven't|hadn't|ain't|"
    r"mustn't|needn't|daren't|let's|"
    r"i'm|i've|i'll|i'd|"
    r"you're|you've|you'll|you'd|"
    r"we're|we've|we'll|we'd|"
    r"they're|they've|they'll|they'd|"
    r"he's|he've|he'll|he'd|"
    r"she's|she've|she'll|she'd|"
    r"it's|it'll|it'd|"
    r"that's|that'll|that'd|"
    r"there's|there're|there'll|there'd|here's|"
    r"who's|who're|who'll|who'd|"
    r"what's|what're|what'll|what'd|"
    r"where's|when's|why's|how's|"
    r"could've|would've|should've|might've|must've"
    r")\b",
    re.IGNORECASE,
)

# GR-6: Latin abbreviations
LATIN_ABBR_RE = re.compile(
    r"\b(?:e\.g\.|i\.e\.|etc\.|vs\.|cf\.|viz\.|et\s+al\.)(?!\w)", re.IGNORECASE
)

# GR-7: Gender-specific pronouns and gendered nouns (inclusive language)
GENDER_TERM_RE = re.compile(
    r"\b(?:"
    r"he|she|him|her|his|hers|himself|herself|he/she|s/he|"
    r"man|men|woman|women|mankind|manpower|man-made|manmade|"
    r"workman|workmen|foreman|foremen|craftsman|craftsmen|"
    r"salesman|salesmen|spokesman|spokesmen|policeman|policemen|"
    r"fireman|firemen|airman|airmen|stewardess|stewardesses|"
    r"chairman|chairmen|businessman|businessmen"
    r")\b",
    re.IGNORECASE,
)

# Rule 1.14: High-precision British spellings -> American English replacements
BRITISH_SPELLING_MAP: Dict[str, str] = {
    "colour": "color", "colours": "colors", "coloured": "colored", "colouring": "coloring", "colourless": "colorless",
    "favour": "favor", "favours": "favors", "favoured": "favored", "favouring": "favoring", "favourite": "favorite", "favourites": "favorites", "favourable": "favorable",
    "behaviour": "behavior", "behaviours": "behaviors", "behavioural": "behavioral",
    "honour": "honor", "honours": "honors", "honoured": "honored", "honouring": "honoring", "honourable": "honorable",
    "labour": "labor", "labours": "labors", "laboured": "labored", "labouring": "laboring",
    "neighbour": "neighbor", "neighbours": "neighbors", "neighbouring": "neighboring", "neighbourhood": "neighborhood",
    "vapour": "vapor", "vapours": "vapors", "harbour": "harbor", "harbours": "harbors",
    "odour": "odor", "odours": "odors", "rumour": "rumor", "flavour": "flavor", "flavours": "flavors",
    "rigour": "rigor", "vigour": "vigor", "humour": "humor",
    "analyse": "analyze", "analyses": "analyzes", "analysed": "analyzed", "analysing": "analyzing",
    "organisation": "organization", "organisations": "organizations", "organise": "organize", "organises": "organizes", "organised": "organized", "organising": "organizing",
    "optimise": "optimize", "optimises": "optimizes", "optimised": "optimized", "optimising": "optimizing", "optimisation": "optimization",
    "recognise": "recognize", "recognises": "recognizes", "recognised": "recognized", "recognising": "recognizing",
    "realise": "realize", "realises": "realizes", "realised": "realized", "realising": "realizing",
    "initialise": "initialize", "initialises": "initializes", "initialised": "initialized", "initialising": "initializing", "initialisation": "initialization",
    "visualise": "visualize", "visualises": "visualizes", "visualised": "visualized", "visualising": "visualizing", "visualisation": "visualization",
    "customise": "customize", "customises": "customizes", "customised": "customized", "customising": "customizing", "customisation": "customization",
    "synchronise": "synchronize", "synchronises": "synchronizes", "synchronised": "synchronized", "synchronising": "synchronizing", "synchronisation": "synchronization",
    "pressurise": "pressurize", "pressurises": "pressurizes", "pressurised": "pressurized", "pressurising": "pressurizing", "pressurisation": "pressurization",
    "oxidise": "oxidize", "oxidises": "oxidizes", "oxidised": "oxidized", "oxidising": "oxidizing", "oxidisation": "oxidization",
    "neutralise": "neutralize", "neutralises": "neutralizes", "neutralised": "neutralized", "neutralising": "neutralizing",
    "stabilise": "stabilize", "stabilises": "stabilizes", "stabilised": "stabilized", "stabilising": "stabilizing",
    "maximise": "maximize", "maximises": "maximizes", "maximised": "maximized", "maximising": "maximizing",
    "minimise": "minimize", "minimises": "minimizes", "minimised": "minimized", "minimising": "minimizing",
    "summarise": "summarize", "summarises": "summarizes", "summarised": "summarized", "summarising": "summarizing",
    "utilise": "use", "utilises": "uses", "utilised": "used", "utilising": "using",
    "authorise": "authorize", "authorises": "authorizes", "authorised": "authorized", "authorising": "authorizing", "authorisation": "authorization",
    "characterise": "characterize", "categorise": "categorize", "emphasise": "emphasize",
    "finalise": "finalize", "localise": "localize", "normalise": "normalize",
    "prioritise": "prioritize", "serialise": "serialize", "specialise": "specialize", "standardise": "standardize",
    "centre": "center", "centres": "centers", "centred": "centered", "centring": "centering",
    "metre": "meter", "metres": "meters", "millimetre": "millimeter", "millimetres": "millimeters",
    "centimetre": "centimeter", "centimetres": "centimeters", "kilometre": "kilometer", "kilometres": "kilometers",
    "micrometre": "micrometer", "micrometres": "micrometers", "nanometre": "nanometer", "nanometres": "nanometers",
    "litre": "liter", "litres": "liters", "millilitre": "milliliter", "millilitres": "milliliters",
    "fibre": "fiber", "fibres": "fibers", "tyre": "tire", "tyres": "tires",
    "calibre": "caliber", "manoeuvre": "maneuver", "manoeuvres": "maneuvers", "manoeuvred": "maneuvered",
    "aluminium": "aluminum", "programme": "program", "programmes": "programs", "programmed": "programmed",
    "catalogue": "catalog", "catalogues": "catalogs", "analogue": "analog", "dialogue": "dialog", "dialogues": "dialogs",
    "licence": "license", "licences": "licenses", "licenced": "licensed",
    "practise": "practice", "practises": "practices", "practised": "practiced",
    "defence": "defense", "defences": "defenses", "offence": "offense", "offences": "offenses",
    "grey": "gray", "greys": "grays", "cheque": "check", "cheques": "checks",
    "fuelled": "fueled", "fuelling": "fueling", "travelled": "traveled", "travelling": "traveling", "traveller": "traveler",
    "labelled": "labeled", "labelling": "labeling", "cancelled": "canceled", "cancelling": "canceling", "cancellation": "cancelation",
    "modelled": "modeled", "modelling": "modeling", "signalled": "signaled", "signalling": "signaling",
    "dialled": "dialed", "dialling": "dialing", "tunnelled": "tunneled", "tunnelling": "tunneling",
    "channelled": "channeled", "channelling": "channeling", "marshalled": "marshaled", "marshalling": "marshaling",
    "bevelled": "beveled", "bevelling": "beveling", "levelled": "leveled", "levelling": "leveling",
    "enrol": "enroll", "enrols": "enrolls", "enroled": "enrolled", "enrolment": "enrollment",
    "fulfil": "fulfill", "fulfils": "fulfills", "fulfilment": "fulfillment", "skilful": "skillful",
    "ageing": "aging", "judgement": "judgment", "judgements": "judgments",
    "acknowledgement": "acknowledgment", "acknowledgements": "acknowledgments",
    "aeroplane": "airplane", "aeroplanes": "airplanes", "spanner": "wrench", "spanners": "wrenches",
    "draught": "draft", "kerb": "curb",
}
BRITISH_RE = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in sorted(BRITISH_SPELLING_MAP, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)

# Irregular past participles & common wrong irregular forms (Rules 3.1, 3.4, 3.6)
IRREGULAR_PAST_PARTICIPLES: Set[str] = {
    "been", "done", "gone", "seen", "taken", "given", "made", "found", "put", "set",
    "cut", "shut", "hit", "hurt", "let", "read", "run", "sent", "spent", "bent", "lent",
    "built", "burnt", "burned", "felt", "kept", "left", "lost", "meant", "met", "paid",
    "said", "sold", "told", "won", "worn", "torn", "born", "borne", "broken", "chosen",
    "driven", "eaten", "fallen", "flown", "forgotten", "frozen", "gotten", "got", "grown",
    "hidden", "known", "lain", "proven", "proved", "ridden", "risen", "shaken", "shown",
    "showed", "shrunk", "spoken", "stolen", "stuck", "struck", "sunk", "sworn", "swept",
    "swum", "swung", "taught", "thought", "thrown", "understood", "woken", "written",
    "drawn", "drunk", "dug", "fed", "fought", "fled", "hung", "held", "heard", "led",
    "lit", "lighted", "wound", "bound", "ground", "spun", "split", "spread", "stood",
    "clung", "crept", "dealt", "dreamt", "knelt", "leapt", "leant", "shed", "slid",
    "sped", "stung", "swollen", "bled", "bred", "caught", "bought", "brought", "sought",
    "undone", "overridden", "overwritten", "rewritten", "offset", "reset", "preset",
}
# Simple-past forms wrongly used after have/has/had (Rule 3.1)
WRONG_IRREG_PP: Set[str] = {
    "gave", "went", "took", "saw", "wrote", "broke", "ran", "did", "came",
    "drove", "ate", "fell", "flew", "forgot", "froze", "grew", "hid", "knew",
    "rode", "rose", "shook", "spoke", "stole", "threw", "woke", "drank", "began",
    "sang", "swam", "chose", "wore", "tore", "swore", "blew",
}
# Non-participle words ending in -ed (avoid false passive / perfect hits)
NON_PP_ED: Set[str] = {
    "red", "bed", "sled", "shed", "hundred", "naked", "sacred", "wicked", "ragged",
    "rugged", "beloved", "need", "seed", "speed", "feed", "bleed", "deed", "weed",
    "reed", "greed", "steed", "tweed", "creed", "led", "embed", "coed", "indeed",
    "exceed", "proceed", "succeed", "agreed", "freed", "biped", "infrared", "unfed",
}

# Stative participles allowed in descriptive STE when no "by <agent>" is present
STATIVE_PP_ALLOWED_DESCRIPTIVE: Set[str] = {
    "installed", "attached", "connected", "disconnected", "damaged", "closed",
    "locked", "unlocked", "mounted", "located", "required", "permitted", "allowed",
    "approved", "equipped", "designed", "configured", "rated", "listed", "shown",
    "found", "fixed", "stopped", "calibrated", "sealed", "grounded", "shielded",
    "isolated", "energized", "pressurized", "depressurized", "aligned", "engaged",
    "disengaged", "activated", "deactivated", "completed", "charged", "discharged",
    "filled", "drained", "lighted", "illuminated", "depressed", "retracted",
    "extended", "secured", "tightened", "loosened", "fitted", "supported",
    "protected", "stored", "saved", "loaded", "included", "excluded", "supplied",
    "provided", "known", "needed", "expected", "intended", "recommended",
    "restricted", "limited", "defined", "selected", "opened", "removed", "placed",
    "positioned", "held", "kept", "made", "formed", "coated", "painted", "plated",
    "insulated", "bonded", "welded", "soldered", "riveted", "bolted", "screwed",
    "clamped", "threaded", "marked", "labeled", "tagged", "printed", "embedded",
    "integrated", "coupled", "linked", "paired", "mapped", "assigned", "enabled",
    "disabled", "set", "reset", "cleared", "deleted", "updated", "built", "packed",
    "wrapped", "covered", "lined", "braided", "woven", "molded", "cast", "forged",
    "machined", "drilled", "milled", "cured", "dried", "heated", "cooled", "frozen",
    "broken", "worn", "torn", "bent", "cracked", "dented", "corroded", "clogged",
    "blocked", "jammed", "stuck", "lost", "dropped", "stopped", "started", "closed",
    "exhausted", "expired", "used", "called", "named", "based", "related",
    "associated", "measured", "calculated", "recorded", "displayed", "indicated",
    "detected", "received", "transmitted", "sent", "written", "read", "given",
    "applied", "done", "turned", "moved", "released", "pushed", "pulled",
}

# Action verbs that remain passive even in descriptive mode or modal passive
DYNAMIC_PASSIVE_VERBS: Set[str] = {
    "adjusted", "performed", "carried", "executed", "conducted", "operated",
    "continued", "accounted", "replaced", "removed", "tightened", "loosened",
    "inspected", "examined", "tested", "checked", "measured", "repaired",
    "cleaned", "flushed", "drained", "filled", "bled", "lubricated", "installed",
    "disconnected", "connected", "opened", "closed", "turned", "pushed", "pulled",
    "lifted", "lowered", "moved", "sent", "applied", "discarded", "recorded",
    "calculated", "processed", "verified", "confirmed", "controlled", "monitored",
    "regulated", "maintained", "changed", "modified", "activated",
    "deactivated", "started", "stopped", "completed", "reset", "calibrated",
}

# Rules 3.2, 3.4: Forbidden modals & complex auxiliary verb constructions
COMPLEX_VERB_RE = re.compile(
    r"\b(?:"
    r"shall|should|may|might|would|ought\s+to|"
    r"have\s+to|has\s+to|had\s+to|"
    r"need\s+to|needs\s+to|needed\s+to|"
    r"(?:am|is|are|was|were)\s+(?:not\s+)?going\s+to|"
    r"(?:am|is|are|was|were)\s+(?:not\s+)?to\s+be\s+[a-z]+(?:ed|en)\b|"
    r"(?:is|are|was|were)\s+(?:not\s+)?being\s+[a-z]+(?:ed|en)\b|"
    r"will\s+have|would\s+have|could\s+have|should\s+have|"
    r"has\s+been|have\s+been|had\s+been"
    r")\b",
    re.IGNORECASE,
)
MODAL_REPLACEMENT_HINT: Dict[str, str] = {
    "may": "can",
    "might": "can",
    "shall": "must",
    "should": "must",
    "would": "will / simple tense",
}

# Speculative/possibility verbs that indicate non-past COULD (Rule 3.2 / Issue 9)
COULD_POSSIBILITY_NEXT_RE = re.compile(
    r"^\s*(?:not\s+)?(?:be|cause|damage|occur|happen|result|fail|lead|create|affect|"
    r"have|make|become|prevent|break|injure|kill|explode|burn|leak|fall|drop|rise|"
    r"short|overheat|corrode|freeze|melt|clog|jam|slip|stick|lose|gain|increase|decrease)\b",
    re.IGNORECASE,
)
PAST_CONTEXT_RE = re.compile(
    r"\b(?:was|were|did|didn't|had|previously|before|earlier|yesterday|last|ago|until|"
    r"when\s+\w+\s+(?:was|were|did|had|opened|closed|stopped|started|failed|turned))\b",
    re.IGNORECASE,
)

# Rule 3.7: Nominalizations (avoid flagging Issue 9-approved "do a test/check/inspection"!)
NOMINALIZATION_RE = re.compile(
    r"\b(?:take|takes|took|taken|make|makes|made|give|gives|gave|given|"
    r"perform|performs|performed|conduct|conducts|conducted|"
    r"execute|executes|executed|carry\s+out|carries\s+out|carried\s+out|"
    r"provide|provides|provided)\s+"
    r"(?:an?|the|any|some)?\s*"
    r"(measurement|inspection|check|test|adjustment|decision|change|selection|"
    r"indication|warning|installation|removal|replacement|repair|cleaning|"
    r"lubrication|calibration|verification|validation|examination|evaluation|"
    r"analysis|calculation|comparison|confirmation|connection|disconnection|"
    r"operation|activation|deactivation|pressurization|depressurization|"
    r"tightening|loosening|reading|recording|identification|isolation|preparation|"
    r"protection|application|reduction|increase|decrease|improvement|correction|"
    r"modification|movement|rotation|opening|closing|review|audit|configuration)\b"
    r"|\b(?:do|does|did|done)\s+(?:an?|the)\s+"
    r"(measurement|adjustment|decision|selection|indication|installation|removal|"
    r"replacement|repair|cleaning|lubrication|calibration|verification|validation|"
    r"evaluation|analysis|calculation|comparison|confirmation|connection|disconnection|"
    r"activation|deactivation|pressurization|depressurization|reduction|increase|"
    r"decrease|improvement|correction|modification|movement|rotation|opening|closing)\b",
    re.IGNORECASE,
)

# Common approved / valid technical words ending in -ing (not verb participles)
ALLOWED_ING_WORDS: Set[str] = {
    "during", "something", "nothing", "everything", "anything", "thing", "things",
    "ring", "rings", "o-ring", "o-rings", "spring", "springs", "string", "strings",
    "wing", "wings", "bearing", "bearings", "housing", "housings", "wiring",
    "coating", "coatings", "sealing", "lining", "linings", "tubing", "piping",
    "ceiling", "ceilings", "building", "buildings", "morning", "evening",
    "warning", "warnings", "opening", "openings", "closing", "closings",
    "coupling", "couplings", "fitting", "fittings", "bushing", "bushings",
    "packing", "backing", "spacing", "timing", "rating", "ratings",
    "setting", "settings", "reading", "readings", "marking", "markings",
    "grounding", "bonding", "shielding", "insulating", "lubricating",
    "cleaning", "cooling", "heating", "lighting", "landing", "steering",
    "braking", "binding", "mounting", "mountings", "logging", "operating",
    "testing", "drilling", "machining", "turning", "milling", "welding",
    "soldering", "brazing", "painting", "flushing", "draining", "filling",
    "checking", "remaining", "following", "folding", "switching", "degreasing",
    "drawing", "drawings", "cabling", "tooling", "rigging", "routing",
    "venting", "bleeding", "charging", "locking", "mating", "sliding",
    "moving", "rotating", "floating", "missing", "existing", "starting",
    "running", "blocking", "stopping", "bending", "cutting", "scraping",
    "sanding", "grinding", "polishing", "lapping", "reaming", "tapping",
    "honing", "plating", "etching", "printing", "baking", "curing",
    "drying", "washing", "rinsing", "soaking", "spraying", "brushing",
    "measuring", "monitoring", "sensing", "metering", "sampling", "filtering",
    "tuning", "trimming", "tracking", "steering", "charging", "discharging",
    "heating", "cooling", "freezing", "boiling", "melting", "casting",
    "forging", "rolling", "extruding", "stamping", "crimping", "fastening",
    "securing", "lifting", "rigging", "towing", "parking", "taxiing",
    "cruising", "climbing", "gliding", "hovering", "stalling", "icing",
    "de-icing", "anti-icing", "padding", "bedding", "cushioning", "dampening",
    "damping", "shimming", "flanging", "molding", "moulding", "sintering",
    "brazing", "bonding", "potting", "masking", "marking", "coding",
    "labelling", "labeling", "formatting", "partitioning", "debugging",
    "troubleshooting", "commissioning", "decommissioning", "networking",
    "pairing", "syncing", "staging", "heading", "headings", "footing",
    "meeting", "meetings", "training", "briefing", "debriefing", "engineering",
    "manufacturing", "processing", "shipping", "receiving", "packaging",
    "handling", "storing", "parking", "standing", "seating", "ceiling",
    "flooring", "walling", "roofing", "ducting", "trunking", "sheathing",
    "braiding", "netting", "webbing", "strapping", "taping", "plugging",
    "capping", "clamping", "bolting", "riveting", "nailing", "gluing",
    "waxing", "oiling", "greasing", "priming", "varnishing", "lacquering",
    "clearing", "cladding", "grating", "railing", "fencing", "shelving",
    "racking", "crating", "paletting", "staging", "loading", "unloading",
    "swing", "king", "bring", "sing", "cling", "sling", "fling", "sting", "wring",
}

# Safety label prefixes (never hard-fail as unapproved verbs)
SAFETY_LABELS: Set[str] = {"warning", "caution", "note", "tip", "danger", "important"}

# Closed-class POS helpers
DETERMINERS: Set[str] = {
    "the", "a", "an", "this", "that", "these", "those", "my", "your", "his", "her",
    "its", "our", "their", "no", "each", "every", "all", "any", "some", "many",
    "much", "more", "most", "few", "less", "least", "other", "another", "such",
    "both", "either", "neither", "several", "own", "same", "only", "one", "two",
    "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven",
    "twelve", "first", "second", "third", "fourth", "fifth", "next", "last",
}
PREPOSITIONS: Set[str] = {
    "in", "on", "at", "to", "for", "of", "with", "by", "from", "into", "onto",
    "upon", "over", "under", "above", "below", "between", "through", "thru",
    "during", "before", "after", "against", "along", "around", "behind", "beside",
    "near", "off", "out", "up", "down", "across", "toward", "towards", "via",
    "per", "within", "without", "about", "as", "like", "until", "till", "past",
    "among", "amid", "despite", "inside", "outside", "plus", "minus", "versus",
}
CONJUNCTIONS: Set[str] = {
    "and", "or", "but", "nor", "yet", "so", "if", "when", "whenever", "while",
    "because", "since", "although", "though", "unless", "until", "whether",
    "where", "that", "then", "than", "also", "as",
}
SUBJECT_PRONOUNS: Set[str] = {"i", "you", "we", "they", "he", "she", "it", "who"}
BE_VERBS: Set[str] = {"am", "is", "are", "was", "were", "be", "been", "being"}
HAVE_VERBS: Set[str] = {"have", "has", "had"}
DO_VERBS: Set[str] = {"do", "does", "did"}
MODALS: Set[str] = {
    "can", "cannot", "could", "will", "would", "shall", "should", "may", "might", "must",
}
NEG_AUX: Set[str] = {
    "don't", "doesn't", "didn't", "won't", "wouldn't", "can't", "couldn't",
    "shouldn't", "mustn't", "isn't", "aren't", "wasn't", "weren't", "hasn't",
    "haven't", "hadn't", "not", "never",
}
ALL_AUX: Set[str] = BE_VERBS | HAVE_VERBS | DO_VERBS | MODALS | NEG_AUX

# Common singular/plural subjects that trigger 3rd-person verbs
COMMON_SUBJECT_NOUNS: Set[str] = {
    "operator", "operators", "technician", "technicians", "pilot", "pilots",
    "user", "users", "system", "systems", "unit", "units", "device", "devices",
    "panel", "circuit", "switch", "sensor", "valve", "pump", "motor", "software",
    "app", "tool", "computer", "engine", "aircraft", "vehicle", "part", "parts",
    "component", "assembly", "mechanism", "indicator", "light", "lights",
    "screen", "display", "button", "bolt", "screw", "cover", "clamp", "seal",
    "cable", "wire", "connector", "pin", "harness", "board", "pcb", "file",
    "files", "document", "manual", "antenna", "lamp", "gauge", "meter", "probe",
    "filter", "fan", "relay", "fuse", "breaker", "battery", "module", "window",
    "dialog", "menu", "page", "program", "browser", "compound", "material",
    "surface", "shaft", "bearing", "housing", "bracket", "plate", "line", "hose",
    "pipe", "tube", "tank", "rotor", "lever", "handle", "knob", "dial", "spring",
    "pressure", "temperature", "voltage", "current", "power", "speed", "level",
    "flow", "value", "signal", "warning", "caution", "note", "error", "fault",
    "alarm", "alert", "message", "status", "mode", "setting", "settings", "log",
    "logs", "design", "model", "profile", "team", "crew", "specialist",
}

# Common hardware/UI imperative verbs (for Rules 4.5, 5.4, 5.5)
IMPERATIVE_VERBS: Set[str] = {
    "apply", "attach", "adjust", "align", "clean", "clear", "close", "click",
    "connect", "copy", "cut", "deactivate", "delete", "disconnect", "discard",
    "do", "drain", "dry", "edit", "enable", "disable", "ensure", "enter",
    "examine", "fill", "find", "flush", "follow", "get", "give", "go", "hold",
    "identify", "import", "export", "inflate", "deflate", "insert", "inspect",
    "install", "isolate", "keep", "let", "lift", "load", "locate", "lock",
    "loosen", "lower", "lubricate", "make", "measure", "mix", "monitor", "move",
    "note", "obey", "open", "operate", "pack", "paint", "paste", "perform",
    "place", "plug", "position", "pour", "press", "prevent", "print", "pull",
    "purge", "push", "put", "read", "record", "refer", "release", "remove",
    "rename", "repair", "replace", "report", "reset", "restore", "retract",
    "return", "rinse", "rotate", "run", "safety", "save", "scan", "seal",
    "search", "select", "send", "separate", "set", "show", "shut", "slide",
    "soak", "spray", "start", "stop", "store", "supply", "support", "switch",
    "tag", "take", "tap", "test", "check", "tighten", "touch", "turn", "unlock",
    "unplug", "update", "upload", "download", "use", "verify", "confirm", "wait",
    "wash", "watch", "wear", "wipe", "write", "zero", "change", "charge",
    "discharge", "extend", "reinstall", "recheck", "retest", "cover", "bolt",
    "clamp", "screw", "wire", "grease", "oil", "file", "fit",
}

# Common nouns/adjs frequently seen as unapproved v-only in dict (never fail when noun-like!)
COMMON_NOUN_WORDS: Set[str] = {
    "oil", "cover", "screw", "screws", "clamp", "clamps", "wire", "wires",
    "light", "lights", "power", "housing", "housings", "pump", "pumps",
    "switch", "switches", "motor", "motors", "file", "files", "design", "designs",
    "load", "loads", "search", "ready", "save", "saved", "size", "sizes",
    "setting", "settings", "reset", "profile", "profiles", "log", "logs",
    "filter", "filters", "coupling", "couplings", "rig", "rigs", "warning",
    "warnings", "zero", "grease", "bolt", "bolts", "clip", "clips", "strap",
    "straps", "tape", "plug", "plugs", "cap", "caps", "hinge", "hinges",
    "mount", "mounts", "port", "ports", "trace", "traces", "track", "tracks",
    "shield", "shields", "gauge", "gauges", "probe", "probes", "vent", "vents",
    "trigger", "triggers", "register", "registers", "link", "links", "mask",
    "masks", "drift", "crack", "cracks", "dent", "dents", "tear", "tears",
    "gap", "gaps", "list", "lists", "graph", "graphs", "key", "keys",
    "alert", "alerts", "drag", "label", "labels", "note", "notes", "support",
    "guide", "guides", "fuel", "service", "services", "handle", "handles",
    "seat", "seats", "rest", "relay", "relays", "form", "forms", "return",
    "returns", "drawing", "drawings", "packing", "folding", "switching",
    "degreasing", "overheat", "attachment", "attachments", "rotary", "main",
    "operational", "caution", "check", "checks", "test", "tests", "damage",
    "mark", "marks", "seal", "seals", "lock", "locks", "bond", "bonds",
    "ground", "ring", "rings", "spring", "springs", "gear", "gears", "pin",
    "pins", "nut", "nuts", "washer", "washers", "rivet", "rivets", "stud",
    "studs", "sleeve", "sleeves", "shaft", "shafts", "bearing", "bearings",
    "panel", "panels", "board", "boards", "card", "cards", "frame", "frames",
    "plate", "plates", "bracket", "brackets", "hose", "hoses", "pipe", "pipes",
    "tube", "tubes", "duct", "ducts", "tank", "tanks", "valve", "valves",
    "box", "boxes", "case", "cases", "tag", "tags", "code", "codes", "view",
    "views", "scan", "scans", "step", "steps", "run", "runs", "copy", "print",
    "export", "import", "update", "updates", "backup", "cache", "queue",
    "stack", "frame", "slot", "slots", "layer", "layers", "pad", "pads",
    "line", "lines", "edge", "edges", "face", "faces", "side", "sides",
    "top", "bottom", "front", "rear", "head", "base", "stop", "stops",
    "start", "end", "pass", "fail", "flow", "drop", "drops", "rise", "fall",
    "wear", "heat", "cool", "dry", "paint", "coat", "stain", "rust", "dust",
    "dirt", "grit", "mist", "fog", "frost", "ice", "snow", "rain", "wind",
    "wave", "pulse", "spike", "peak", "band", "zone", "map", "plan", "plot",
    "chart", "index", "count", "sum", "total", "limit", "range", "rate",
    "offset", "margin", "border", "span", "scale", "tick", "zoom", "pan",
    "focus", "blur", "tint", "shade", "glow", "flash", "alarm", "signal",
    "work", "change", "charge", "group", "type", "text", "field", "row",
    "column", "cell", "item", "node", "path", "route", "batch", "task",
    "format", "style", "theme", "font", "crop", "align", "snap", "trim",
    "split", "join", "wrap", "expand", "toggle", "preview", "debug", "watch",
    "pause", "play", "record", "capture", "share", "post", "reply", "mail",
    "sign", "login", "logout", "control", "controls", "brake", "brakes",
    "drive", "feed", "drain", "bleed", "flush", "rinse", "wash", "spray",
    "brush", "polish", "weld", "braze", "solder", "cut", "drill", "bore",
    "ream", "mill", "grind", "punch", "press", "pull", "push", "turn", "bend",
    "twist", "warp", "bulge", "nick", "burr", "pit", "hole", "leak", "leaks",
    "chip", "flake", "peel", "bump", "kink", "sag", "tilt", "lean", "roll",
    "pitch", "yaw", "shake", "knock", "tap", "hum", "buzz", "hiss", "bang",
    "pop", "click", "beep", "tone", "chime", "bell", "horn", "guard", "screen",
    "glass", "lens", "mirror", "lamp", "bulb", "beacon", "ray", "spot", "dot",
    "dash", "bar", "arc", "loop", "cube", "rod", "cord", "rope", "belt",
    "chain", "strip", "seam", "joint", "latch", "catch", "grip", "jig",
    "fixture", "dial", "clock", "timer", "counter", "pickup", "wrench",
    "pliers", "knife", "blade", "bit", "wheel", "stone", "cloth", "rag",
    "sponge", "mop", "comb", "hook", "fork", "cup", "funnel", "sieve", "mesh",
    "film", "foam", "gel", "ink", "dye", "primer", "wax", "glue", "paste",
    "putty", "sealant", "caulk", "soot", "smoke", "vapor", "steam", "spill",
    "splash", "flood", "bath", "wedge", "shim", "mat", "lid", "hood", "dome",
    "cone", "nozzle", "jet", "tip", "needle", "stem", "neck", "lip", "rim",
    "flange", "rib", "web", "skin", "body", "stand", "rack", "shelf", "bin",
    "rail", "chute", "ramp", "deck", "floor", "wall", "roof", "cell", "bank",
    "array", "cluster", "matrix", "grid", "net", "help", "hint", "info",
    "error", "errors", "status", "result", "results", "state", "level",
}

# Physical part nouns for Rule 1.3 "change (v) -> REPLACE (v)"
PHYSICAL_PART_NOUNS: Set[str] = {
    "valve", "filter", "seal", "belt", "hose", "lamp", "light", "bulb", "fuse",
    "battery", "bearing", "gasket", "packing", "part", "unit", "component",
    "assembly", "module", "board", "card", "cable", "wire", "switch", "sensor",
    "relay", "pump", "motor", "cover", "bolt", "screw", "nut", "clamp", "ring",
    "o-ring", "plug", "cap", "nozzle", "spring", "shaft", "gear", "element",
    "cartridge", "pad", "disc", "disk", "blade", "tire", "tyre", "wheel",
    "harness", "connector", "pin", "bushing", "shim", "washer", "rivet", "stud",
    "housing", "bracket", "plate", "panel", "tube", "pipe", "duct", "tank",
    "latch", "hinge", "lever", "handle", "knob", "gauge", "meter", "probe",
}
# Words after "follow" indicating non-STE meaning (Rule 1.3 -> OBEY)
FOLLOW_OBEY_NOUNS: Set[str] = {
    "instruction", "instructions", "procedure", "procedures", "step", "steps",
    "manual", "rule", "rules", "precaution", "precautions", "checklist",
    "warning", "warnings", "caution", "cautions", "guide", "guideline",
    "guidelines", "directive", "directives", "direction", "directions",
    "limit", "limits", "recommendation", "recommendations", "specification",
    "specifications", "requirement", "requirements", "schedule", "standard",
    "standards", "protocol", "protocols", "law", "laws", "regulation", "regulations",
}
# Non-battery containers for "charge (v) -> FILL / PRESSURIZE"
CHARGE_FILL_NOUNS: Set[str] = {
    "tank", "reservoir", "system", "line", "pipe", "cylinder", "bottle",
    "chamber", "accumulator", "container", "vessel", "unit", "bottle",
}
# Turn + adj/color = "BECOME" (Rule 9.2)
TURN_BECOME_ADJS: Set[str] = {
    "green", "red", "yellow", "blue", "white", "black", "amber", "orange",
    "gray", "grey", "dark", "bright", "cold", "hot", "warm", "cool", "dry",
    "wet", "hard", "soft", "bad", "solid", "liquid", "loose", "tight", "brown",
}

# Common non-STE UI/text phrases (Rule 9.2/9.3/1.3 inflected/high-precision)
EXTRA_PHRASE_RULES: List[Tuple[str, re.Pattern, str]] = [
    ("see if", re.compile(r"\bsee(?:s|ing)?\s+if\b", re.IGNORECASE), "MAKE SURE THAT / FIND OUT IF"),
    ("go below", re.compile(r"\b(?:go|goes|went|going|gone)\s+below\b", re.IGNORECASE), "BECOME LESS THAN / DECREASE TO LESS THAN"),
    ("go down", re.compile(r"\b(?:go|goes|went|going|gone)\s+down\b", re.IGNORECASE), "DECREASE (v) / MOVE DOWN"),
    ("go through", re.compile(r"\b(?:go|goes|went|going|gone)\s+through\b", re.IGNORECASE), "INCREASE TO / FLOW THROUGH / EXPERIENCE"),
    ("put out fire", re.compile(r"\b(?:put|puts|putting)\s+out\s+(?:the\s+|a\s+|an\s+|any\s+)?fire\b", re.IGNORECASE), "EXTINGUISH (v)"),
    ("give off", re.compile(r"\b(?:give|gives|gave|giving|given)\s+off\b", re.IGNORECASE), "RELEASE (v) / SEND OUT"),
]

# Rule 8.6.2: Units of measurement (abbreviated AND spelled-out!) + symbols
UNIT_WORDS = (
    r"mm|cm|m|km|in|ft|yd|mi|mg|g|kg|lb|lbs|oz|ml|mL|l|L|gal|qt|pt|"
    r"kPa|MPa|Pa|bar|psi|ksi|Nm|N·m|ft-lb|in-lb|N|kN|"
    r"W|kW|MW|mW|V|kV|mV|VDC|VAC|A|mA|µA|uA|Hz|kHz|MHz|GHz|"
    r"ohm|ohms|kΩ|MΩ|mΩ|Ω|kΩ|MΩ|mΩ|Ω|µF|uF|nF|pF|mF|F|µH|mH|H|µm|um|nm|µs|ns|"
    r"°C|°F|°|K|%|rpm|knots|mph|km/h|m/s|L/min|mL/min|gpm|cfm|dB|dBm|dBV|"
    r"bps|kbps|Mbps|Gbps|px|rem|em|KB|MB|GB|TB|KiB|MiB|GiB|"
    r"s|ms|min|h|hr|hrs|deg|rad|"
    r"kilograms?|grams?|milligrams?|pounds?|ounces?|"
    r"meters?|metres?|millimeters?|millimetres?|centimeters?|centimetres?|"
    r"kilometers?|kilometres?|micrometers?|micrometres?|nanometers?|nanometres?|"
    r"inches|inch|feet|foot|yards?|miles?|liters?|litres?|milliliters?|millilitres?|"
    r"gallons?|quarts?|pints?|kiloohms?|megaohms?|volts?|millivolts?|kilovolts?|"
    r"amperes?|amps?|milliamperes?|milliamps?|watts?|kilowatts?|megawatts?|milliwatts?|"
    r"hertz|kilohertz|megahertz|gigahertz|pascals?|kilopascals?|megapascals?|"
    r"bars?|newtons?|joules?|degrees?|seconds?|minutes?|hours?|days?|weeks?|months?|years?|"
    r"decibels?|bytes?|kilobytes?|megabytes?|gigabytes?|terabytes?|bits?|pixels?|points?"
)
NUM_UNIT_RE = re.compile(
    r"(?<![A-Za-z0-9])\d+(?:/\d+)?(?:[.,]\d+)?\s*(?:" + UNIT_WORDS + r")(?![A-Za-z0-9])"
)
# Rule 8.6.3: Time with a.m. / p.m. / timezone counts as 1 word
TIME_UNIT_RE = re.compile(
    r"\b\d{1,2}(?::\d{2})?\s*(?:a\.m\.|p\.m\.|AM|PM|UTC|GMT|EST|EDT|PST|PDT)(?![A-Za-z])"
)
# Rule 8.6.4: Alphanumeric identifier like "No. 1", "Fig. 2", "Ref. 3" counts as 1 word
ALNUM_ID_RE = re.compile(
    r"\b(?:No|Fig|Ref|Rev|Sec|Tab|Para|Item|Part|Pos|Pin|Ch|Vol|Pt|Ver)\.\s*\d+[A-Za-z0-9\-]*\b"
)
# Rule 8.6.5: Paired double-quoted text counts as 1 word
QUOTED_TEXT_RE = re.compile(r'"[^"]+"|\u201c[^\u201d]+\u201d')
# Rule 8.5: Parenthetical expression (applied repeatedly for nested parens)
PAREN_RE = re.compile(r"\([^()]*\)")

# Markdown & UI cleanup regexes
AUTOLINK_RE = re.compile(r"<(?:https?|ftp)://[^>\s]+>|<mailto:[^>\s]+>", re.IGNORECASE)
URL_RE = re.compile(
    r"(?:https?|ftp)://[^\s<>)\]]+?(?=[.,;:!?]*(?:\s|$|[)\]>\"']))"
    r"|\bwww\.[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+(?:/[^\s<>)\]]*)?(?=[.,;:!?]*(?:\s|$|[)\]>\"']))"
    r"|\bmailto:[^\s<>)\]]+",
    re.IGNORECASE,
)
EMAIL_RE = re.compile(r"\b[\w.\-+]+@[\w\-]+\.[\w.\-]+\b")
PLACEHOLDER_RE = re.compile(r"\{\{?[^{}]+\}\}?|\$\{[^{}]+\}|%[sdif]|<[A-Za-z_][A-Za-z0-9_]*>|%[A-Z_]+%")
FILEPATH_RE = re.compile(r"(?:~|\.{1,2})/[\w.\-/]+|[A-Za-z]:\\[\w.\-\\]+|%[A-Z_]+%\\[\w.\-\\]+|(?<!\w)\\[\w.\-\\]+")
FILENAME_RE = re.compile(r"\*?_?[A-Za-z0-9_\-\*]+\.(?:pdf|ccz|glb|gltf|step|stpz|u3d|wrl|ply|stl|brep|xao|emn|emp|xlsx|xls|csv|tsv|json|yaml|yml|xml|html|htm|css|js|mjs|ts|py|md|txt|svg|png|jpg|jpeg|gif|webp|zip|tar|gz|exe|dmg|app|bin|hex|gerber|dxf|dwg|sh|vbs|bat|ps1|cmd)\b", re.IGNORECASE)
DOT_EXT_RE = re.compile(r"(?<!\w)\.(?:pdf|ccz|glb|gltf|step|stpz|u3d|wrl|ply|stl|brep|xao|emn|emp|xlsx|xls|csv|tsv|json|yaml|yml|xml|html|htm|css|js|mjs|ts|py|md|txt|svg|png|jpg|jpeg|gif|webp|zip|tar|gz|exe|dmg|app|bin|hex|dxf|dwg|sh|vbs|bat|ps1|cmd)\b", re.IGNORECASE)
CLI_FLAG_RE = re.compile(r"(?<!\w)--[A-Za-z0-9][A-Za-z0-9\-]*\b")
BARE_DOMAIN_RE = re.compile(r"\b[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.(?:com|org|net|io|top|to|dev|app|ai|edu|gov|uk|de|pl|eu|co)\b")
INLINE_CODE_RE = re.compile(r"``[^`\n]+``|`[^`\n]+`")
HTML_INLINE_CODE_RE = re.compile(r"<code\b[^>]*>.*?</code>", re.IGNORECASE)
HTML_PRE_BLOCK_RE = re.compile(r"<pre\b[^>]*>.*?</pre>", re.IGNORECASE | re.DOTALL)
MD_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\((?:[^()\s]+|\([^()\s]*\))+\)")
MD_LINK_RE = re.compile(r"\[([^\]]+)\]\((?:[^()\s]+|\([^()\s]*\))+\)")
MD_REF_DEF_RE = re.compile(r"^\s*\[[^\]]+\]:\s*\S+.*$")
FENCE_OPEN_RE = re.compile(r"^(`{3,}|~{3,})")

# UI-mode extra tech/extension tokens excluded from unknown_words noise
UI_TECH_TOKENS: Set[str] = {
    "pdf", "ccz", "glb", "gltf", "step", "stpz", "u3d", "wrl", "ply", "stl",
    "brep", "xao", "emn", "emp", "xlsx", "xls", "csv", "tsv", "json", "yaml",
    "yml", "xml", "html", "htm", "css", "js", "mjs", "ts", "py", "md", "txt",
    "svg", "png", "jpg", "jpeg", "gif", "webp", "zip", "tar", "gz", "exe",
    "dmg", "app", "url", "api", "cdn", "ram", "rom", "cpu", "gpu", "ip", "id",
    "ids", "px", "pt", "mm", "cm", "ui", "ux", "pcb", "pcba", "bom", "cad",
    "eda", "ecad", "mcad", "sch", "dxf", "dwg", "utf", "ascii", "http", "https",
    "ok", "min", "max", "opt", "vs", "deg", "rpm", "hz", "khz", "mhz", "ghz",
    "vdc", "vac", "ms", "kb", "mb", "gb", "tb",
}

WORD_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9'\-]*")

# Irregular verb inflection map for multiword phrasal verbs
PHRASAL_VERB_IRREGS: Dict[str, List[str]] = {
    "go": ["go", "goes", "went", "going", "gone"],
    "give": ["give", "gives", "gave", "giving", "given"],
    "put": ["put", "puts", "putting"],
    "shut": ["shut", "shuts", "shutting"],
    "set": ["set", "sets", "setting"],
    "cut": ["cut", "cuts", "cutting"],
    "take": ["take", "takes", "took", "taking", "taken"],
    "get": ["get", "gets", "got", "gotten", "getting"],
    "make": ["make", "makes", "made", "making"],
    "come": ["come", "comes", "came", "coming"],
    "bring": ["bring", "brings", "brought", "bringing"],
    "run": ["run", "runs", "ran", "running"],
    "hold": ["hold", "holds", "held", "holding"],
    "keep": ["keep", "keeps", "kept", "keeping"],
    "find": ["find", "finds", "found", "finding"],
    "throw": ["throw", "throws", "threw", "throwing", "thrown"],
    "break": ["break", "breaks", "broke", "breaking", "broken"],
    "build": ["build", "builds", "built", "building"],
    "burn": ["burn", "burns", "burned", "burnt", "burning"],
    "blow": ["blow", "blows", "blew", "blowing", "blown"],
    "draw": ["draw", "draws", "drew", "drawing", "drawn"],
    "drive": ["drive", "drives", "drove", "driving", "driven"],
    "fall": ["fall", "falls", "fell", "falling", "fallen"],
    "hang": ["hang", "hangs", "hung", "hanging"],
    "lay": ["lay", "lays", "laid", "laying"],
    "lead": ["lead", "leads", "led", "leading"],
    "leave": ["leave", "leaves", "left", "leaving"],
    "let": ["let", "lets", "letting"],
    "lose": ["lose", "loses", "lost", "losing"],
    "pay": ["pay", "pays", "paid", "paying"],
    "read": ["read", "reads", "reading"],
    "send": ["send", "sends", "sent", "sending"],
    "show": ["show", "shows", "showed", "shown", "showing"],
    "stand": ["stand", "stands", "stood", "standing"],
    "stick": ["stick", "sticks", "stuck", "sticking"],
    "tear": ["tear", "tears", "tore", "torn", "tearing"],
    "wear": ["wear", "wears", "wore", "worn", "wearing"],
    "write": ["write", "writes", "wrote", "written", "writing"],
    "see": ["see", "sees", "saw", "seen", "seeing"],
    "do": ["do", "does", "did", "done", "doing"],
    "be": ["be", "am", "is", "are", "was", "were", "been", "being"],
    "have": ["have", "has", "had", "having"],
    "begin": ["begin", "begins", "began", "begun", "beginning"],
    "behave": ["behave", "behaves", "behaved", "behaving"],
    "catch": ["catch", "catches", "caught", "catching"],
    "choose": ["choose", "chooses", "chose", "chosen", "choosing"],
    "deal": ["deal", "deals", "dealt", "dealing"],
    "feed": ["feed", "feeds", "fed", "feeding"],
    "feel": ["feel", "feels", "felt", "feeling"],
    "grow": ["grow", "grows", "grew", "grown", "growing"],
    "lie": ["lie", "lies", "lay", "lain", "lying"],
    "mean": ["mean", "means", "meant", "meaning"],
    "meet": ["meet", "meets", "met", "meeting"],
    "rise": ["rise", "rises", "rose", "risen", "rising"],
    "shake": ["shake", "shakes", "shook", "shaken", "shaking"],
    "speak": ["speak", "speaks", "spoke", "spoken", "speaking"],
    "spend": ["spend", "spends", "spent", "spending"],
    "spread": ["spread", "spreads", "spreading"],
    "strike": ["strike", "strikes", "struck", "striking"],
    "sweep": ["sweep", "sweeps", "swept", "sweeping"],
    "switch": ["switch", "switches", "switched", "switching"],
    "turn": ["turn", "turns", "turned", "turning"],
    "carry": ["carry", "carries", "carried", "carrying"],
    "consist": ["consist", "consists", "consisted", "consisting"],
    "account": ["account", "accounts", "accounted", "accounting"],
    "depend": ["depend", "depends", "depended", "depending"],
    "result": ["result", "results", "resulted", "resulting"],
    "refer": ["refer", "refers", "referred", "referring"],
    "work": ["work", "works", "worked", "working"],
    "look": ["look", "looks", "looked", "looking"],
    "pick": ["pick", "picks", "picked", "picking"],
    "point": ["point", "points", "pointed", "pointing"],
    "pull": ["pull", "pulls", "pulled", "pulling"],
    "push": ["push", "pushes", "pushed", "pushing"],
    "fill": ["fill", "fills", "filled", "filling"],
    "step": ["step", "steps", "stepped", "stepping"],
    "stop": ["stop", "stops", "stopped", "stopping"],
    "wrap": ["wrap", "wraps", "wrapped", "wrapping"],
    "back": ["back", "backs", "backed", "backing"],
    "block": ["block", "blocks", "blocked", "blocking"],
    "call": ["call", "calls", "called", "calling"],
    "check": ["check", "checks", "checked", "checking"],
    "clean": ["clean", "cleans", "cleaned", "cleaning"],
    "clear": ["clear", "clears", "cleared", "clearing"],
    "close": ["close", "closes", "closed", "closing"],
    "cover": ["cover", "covers", "covered", "covering"],
    "drop": ["drop", "drops", "dropped", "dropping"],
    "end": ["end", "ends", "ended", "ending"],
    "hook": ["hook", "hooks", "hooked", "hooking"],
    "jump": ["jump", "jumps", "jumped", "jumping"],
    "kick": ["kick", "kicks", "kicked", "kicking"],
    "line": ["line", "lines", "lined", "lining"],
    "lock": ["lock", "locks", "locked", "locking"],
    "log": ["log", "logs", "logged", "logging"],
    "move": ["move", "moves", "moved", "moving"],
    "open": ["open", "opens", "opened", "opening"],
    "pass": ["pass", "passes", "passed", "passing"],
    "plug": ["plug", "plugs", "plugged", "plugging"],
    "power": ["power", "powers", "powered", "powering"],
    "roll": ["roll", "rolls", "rolled", "rolling"],
    "scale": ["scale", "scales", "scaled", "scaling"],
    "seal": ["seal", "seals", "sealed", "sealing"],
    "sign": ["sign", "signs", "signed", "signing"],
    "snap": ["snap", "snaps", "snapped", "snapping"],
    "sort": ["sort", "sorts", "sorted", "sorting"],
    "split": ["split", "splits", "splitting"],
    "start": ["start", "starts", "started", "starting"],
    "tie": ["tie", "ties", "tied", "tying"],
    "top": ["top", "tops", "topped", "topping"],
    "warm": ["warm", "warms", "warmed", "warming"],
    "wash": ["wash", "washes", "washed", "washing"],
    "wipe": ["wipe", "wipes", "wiped", "wiping"],
    "wire": ["wire", "wires", "wired", "wiring"],
    "zero": ["zero", "zeros", "zeroed", "zeroing"],
    "zoom": ["zoom", "zooms", "zoomed", "zooming"],
    "boot": ["boot", "boots", "booted", "booting"],
    "drag": ["drag", "drags", "dragged", "dragging"],
    "fade": ["fade", "fades", "faded", "fading"],
    "feed": ["feed", "feeds", "fed", "feeding"],
    "flip": ["flip", "flips", "flipped", "flipping"],
    "fold": ["fold", "folds", "folded", "folding"],
    "heat": ["heat", "heats", "heated", "heating"],
    "cool": ["cool", "cools", "cooled", "cooling"],
    "lift": ["lift", "lifts", "lifted", "lifting"],
    "link": ["link", "links", "linked", "linking"],
    "load": ["load", "loads", "loaded", "loading"],
    "pack": ["pack", "packs", "packed", "packing"],
    "pin": ["pin", "pins", "pinned", "pinning"],
    "pop": ["pop", "pops", "popped", "popping"],
    "pump": ["pump", "pumps", "pumped", "pumping"],
    "strip": ["strip", "strips", "stripped", "stripping"],
    "sync": ["sync", "syncs", "synced", "syncing"],
    "tap": ["tap", "taps", "tapped", "tapping"],
    "trim": ["trim", "trims", "trimmed", "trimming"],
    "use": ["use", "uses", "used", "using"],
    "watch": ["watch", "watches", "watched", "watching"],
    "wind": ["wind", "winds", "wound", "winding"],
}

# Noun+prep phrases where phrase regex must NOT match when preceded by determiner
NOUN_PREP_GUARD_PHRASES: Set[str] = {
    "switch on", "switch off", "power on", "power off", "plug in",
    "lock on", "lock out", "turn on", "turn off", "cover on",
    "light on", "light off", "button on", "back up", "set up",
    "work out", "break down", "log in", "log out", "print out",
    "read out", "cut off", "shut off", "run out", "fall off",
    "seal off", "wash out", "blow out", "roll out", "tie down",
    "hold down", "tie up", "build up", "check in", "check out",
    "line up", "pin down", "step up", "step down", "drop out",
    "mark up", "pass through", "feed back", "hook up", "pop up",
}


def _verb_forms_regex(verb: str) -> str:
    """Build regex alternation matching base + inflected forms of a verb."""
    v = verb.lower()
    if v in PHRASAL_VERB_IRREGS:
        return "(?:" + "|".join(PHRASAL_VERB_IRREGS[v]) + ")"
    forms = {v}
    if v.endswith("y") and len(v) > 2 and v[-2] not in "aeiou":
        forms.update({v[:-1] + "ies", v[:-1] + "ied", v + "ing"})
    elif v.endswith(("s", "x", "z", "ch", "sh", "o")):
        forms.update({v + "es", v + "ed", v + "ing"})
    elif v.endswith("e") and len(v) > 2:
        forms.update({v + "s", v + "d", v[:-1] + "ing"})
    else:
        forms.update({v + "s", v + "ed", v + "ing"})
        if len(v) >= 3 and v[-1] not in "wxy" and v[-2] in "aeiou" and v[-1] not in "aeiou":
            if len(v) <= 5:
                forms.update({v + v[-1] + "ed", v + v[-1] + "ing"})
    return "(?:" + "|".join(sorted(forms, key=len, reverse=True)) + ")"


def _normalize_quotes(text: str) -> str:
    return text.translate(APOSTROPHE_TRANS)


class STEDictionary:
    def __init__(self, path: Optional[Path] = None):
        resolved = Path(path).expanduser() if path is not None else resolve_dict_path()
        if not resolved.exists():
            raise FileNotFoundError(missing_dict_instructions(resolved))
        self.path = resolved
        raw = json.loads(resolved.read_text(encoding="utf-8"))
        self.standard = raw.get("standard", "ASD-STE100 Issue 9")
        self.approved_by_lemma: Dict[str, List[dict]] = {}
        self.unapproved_by_lemma: Dict[str, List[dict]] = {}
        self.inflections: Dict[str, List[str]] = raw.get("inflections", {})
        self.multiword_inflections: Dict[str, List[str]] = raw.get("multiword_inflections", {})
        self.approved_verbs: Set[str] = set(raw.get("approved_verbs", []))
        self.approved_verb_forms: Set[str] = set(self.approved_verbs)
        self.approved_nouns: Set[str] = set()
        self.approved_adjs: Set[str] = set()
        self.approved_advs: Set[str] = set()
        self.approved_preps: Set[str] = set()
        self.tn_alt_v_only: Set[str] = set()
        self.recurring_errors: Dict[str, List[dict]] = {}
        self.multiword_unapproved: List[Tuple[str, re.Pattern, List[dict], bool]] = []

        for e in raw.get("approved", []):
            lem = e["lemma"]
            self.approved_by_lemma.setdefault(lem, []).append(e)
            pos = e.get("pos", "")
            if pos == "v":
                self.approved_verbs.add(lem)
                for f in e.get("forms", []):
                    if " " not in f:
                        self.approved_verb_forms.add(f.lower())
            elif pos == "n":
                self.approved_nouns.add(lem)
            elif pos == "adj":
                self.approved_adjs.add(lem)
            elif pos == "adv":
                self.approved_advs.add(lem)
            elif pos == "prep":
                self.approved_preps.add(lem)

        # Include inflected approved verbs from inflection index
        for form, lemmas in self.inflections.items():
            for lem in lemmas:
                if lem in self.approved_verbs and " " not in form:
                    self.approved_verb_forms.add(form)

        for e in raw.get("unapproved", []):
            lem = e["lemma"]
            self.unapproved_by_lemma.setdefault(lem, []).append(e)

        # Detect unapproved v-only lemmas whose own STE alternatives mention [TN] / (TN)
        for lem, entries in self.unapproved_by_lemma.items():
            if lem in self.approved_by_lemma:
                continue
            poss = {e.get("pos", "") for e in entries}
            if poss == {"v"}:
                alt_blob = " ".join(" ".join(e.get("alternatives", [])) for e in entries)
                if "[TN]" in alt_blob or "(TN)" in alt_blob or "(n)" in alt_blob:
                    self.tn_alt_v_only.add(lem)

        # Load recurring errors (39 items from Issue 9)
        for rec in raw.get("recurring_errors", []):
            ns = rec.get("non_ste", "")
            base = re.sub(r"\s*\([^)]*\)", "", ns).strip().lower()
            if base:
                self.recurring_errors.setdefault(base, []).append(rec)

        # Build inflected multi-word unapproved phrase patterns
        seen_phrases: Set[str] = set()
        for lemma, entries in self.unapproved_by_lemma.items():
            poss = {e.get("pos", "") for e in entries}
            is_verb_phrase = "v" in poss
            phrases: List[Tuple[str, bool]] = []
            m = re.search(r"\(([^)]+)\)", lemma)
            if m:
                inner = m.group(1).strip()
                base = re.sub(r"\s*\([^)]+\)", "", lemma).strip()
                if " " in inner:
                    phrases.append((inner, False))
                elif base and inner:
                    # Handle "prevent (from)" -> allow 0-4 words between base and inner
                    phrases.append((f"{base} {inner}", True))
            elif " " in lemma:
                phrases.append((lemma, False))

            for p, allow_gap in phrases:
                p_clean = re.sub(r"\s+", " ", p).strip().lower()
                if p_clean in seen_phrases or len(p_clean) <= 2:
                    continue
                seen_phrases.add(p_clean)
                parts = p_clean.split()
                if len(parts) < 2:
                    continue
                first_pat = _verb_forms_regex(parts[0]) if is_verb_phrase else re.escape(parts[0])
                if allow_gap and len(parts) == 2:
                    pat_str = r"\b" + first_pat + r"(?:\s+\S+){0,4}\s+" + re.escape(parts[1]) + r"\b"
                else:
                    rest = r"\s+".join(re.escape(tok) for tok in parts[1:])
                    pat_str = r"\b" + first_pat + r"\s+" + rest + r"\b"
                pat = re.compile(pat_str, re.IGNORECASE)
                guard_np = p_clean in NOUN_PREP_GUARD_PHRASES
                self.multiword_unapproved.append((p_clean, pat, entries, guard_np))

    def lookup_word(self, word: str) -> Tuple[List[dict], List[dict]]:
        """Return (approved_entries, unapproved_entries) for a word or inflected form."""
        app, unapp, _ = self.lookup_word_meta(word)
        return app, unapp

    def lookup_word_meta(self, word: str) -> Tuple[List[dict], List[dict], bool]:
        """Return (approved_entries, unapproved_entries, matched_via_stem)."""
        w = word.lower().strip()
        app = list(self.approved_by_lemma.get(w, []))
        unapp = list(self.unapproved_by_lemma.get(w, []))
        via_stem = False

        if not app and w in self.inflections:
            for lemma in self.inflections[w]:
                for e in self.approved_by_lemma.get(lemma, []):
                    if e not in app:
                        app.append(e)

        if not unapp and not app:
            for stem in self._candidate_stems(w):
                if stem in self.unapproved_by_lemma:
                    for e in self.unapproved_by_lemma[stem]:
                        if e not in unapp:
                            unapp.append(e)
                    via_stem = True
                    break
        return app, unapp, via_stem

    @staticmethod
    def _candidate_stems(w: str) -> List[str]:
        stems: List[str] = []
        if len(w) <= 3:
            return stems
        if w.endswith("ies") and len(w) > 4:
            stems.append(w[:-3] + "y")
        if w.endswith("es") and len(w) > 4:
            stems.append(w[:-2])
            stems.append(w[:-1])
        if w.endswith("s") and not w.endswith("ss"):
            stems.append(w[:-1])
        if w.endswith("ed") and len(w) > 4:
            stems.append(w[:-2])
            stems.append(w[:-1])
            if w.endswith("ied"):
                stems.append(w[:-3] + "y")
            if len(w) > 5 and w[-3] == w[-4]:
                stems.append(w[:-3])
        if w.endswith("ing") and len(w) > 5:
            stems.append(w[:-3])
            stems.append(w[:-3] + "e")
            if len(w) > 6 and w[-4] == w[-5]:
                stems.append(w[:-4])
        if w.endswith("ly") and len(w) > 4:
            stems.append(w[:-2])
            if w.endswith("ily"):
                stems.append(w[:-3] + "y")
        return stems


def _strip_markdown_noise(text: str, ui_mode: bool = False) -> str:
    """Remove fenced/HTML code blocks, inline code, URLs, and markdown table borders for prose checks."""
    text = HTML_PRE_BLOCK_RE.sub("\n", text)
    out_lines: List[str] = []
    fence_char: Optional[str] = None
    fence_len = 0
    for line in text.splitlines():
        s = line.strip()
        if fence_char is not None:
            if s.startswith(fence_char * fence_len) and s.strip(fence_char) == "":
                fence_char = None
                fence_len = 0
            continue
        m_fence = FENCE_OPEN_RE.match(s)
        if m_fence:
            fence_char = m_fence.group(1)[0]
            fence_len = len(m_fence.group(1))
            continue
        # Skip markdown reference-style link definitions ([id]: https://...)
        if MD_REF_DEF_RE.match(s):
            continue
        # Skip markdown table separator rows (|---|---|)
        if re.match(r"^\|[\s:\-|]+\|$", s):
            continue
        # Skip setext heading underlines
        if re.match(r"^[=\-]{3,}$", s) and out_lines:
            out_lines.pop()
            continue
        # Strip inline code first so backticked URLs/links stay neutral code placeholders
        line = INLINE_CODE_RE.sub(" CODETERM ", line)
        line = HTML_INLINE_CODE_RE.sub(" CODETERM ", line)
        # Convert markdown images ![alt](url) -> alt, then links [label](url) -> label (handles nested badges [![alt](img)](url))
        line = MD_IMAGE_RE.sub(r"\1", line)
        line = MD_LINK_RE.sub(r"\1", line)
        # Always exclude autolinks and bare URLs (http/https/ftp/www/mailto) from prose checks
        line = AUTOLINK_RE.sub(" ", line)
        line = URL_RE.sub(" ", line)
        # Replace markdown table pipes with newlines/separators (skip raw table lines)
        if s.startswith("|") and s.endswith("|") and s.count("|") >= 2:
            continue
        if ui_mode:
            line = EMAIL_RE.sub(" ", line)
            line = FILEPATH_RE.sub(" ", line)  # Must run BEFORE PLACEHOLDER_RE so %LOCALAPPDATA%\... stays intact!
            line = PLACEHOLDER_RE.sub(" ", line)
            line = BARE_DOMAIN_RE.sub(" ", line)
            line = CLI_FLAG_RE.sub(" ", line)
            line = FILENAME_RE.sub(" ", line)
            line = DOT_EXT_RE.sub(" ", line)
        out_lines.append(line)
    return "\n".join(out_lines)


def count_ste_words(sentence: str) -> int:
    """Count words according to ASD-STE100 Rules 8.5, 8.6, and 8.7."""
    s = sentence.strip()
    if not s:
        return 0
    # Strip markdown list markers / numbering at start (e.g., "1. ", "A. ", "- ")
    s = re.sub(r"^\s*(?:[-*\u2022]|\d+[.)]|[a-zA-Z][.)])\s+", "", s)
    # Rule 8.6.5: paired quoted text counts as 1 word
    s = QUOTED_TEXT_RE.sub(" QUOTED_UNIT ", s)
    # Rule 8.5: parenthetical text counts as 1 word (handles nested parens)
    for _ in range(10):
        new_s = PAREN_RE.sub(" PAREN_UNIT ", s)
        if new_s == s:
            break
        s = new_s
    # Separate em-dash / en-dash so units next to dashes don't fuse
    s = s.replace("\u2014", " ").replace("\u2013", " ")
    # Rule 8.6.3: time with a.m./p.m./TZ counts as 1 word
    s = TIME_UNIT_RE.sub(" TIME_UNIT ", s)
    # Rule 8.6.4: alphanumeric IDs like "No. 1" count as 1 word
    s = ALNUM_ID_RE.sub(" ALNUM_UNIT ", s)
    # Rule 8.6.2: number (incl. fraction) + unit (incl. spelled-out & symbols) counts as 1 word
    s = NUM_UNIT_RE.sub(" NUM_UNIT ", s)
    # Rule 8.7: hyphenated words stay single tokens
    tokens = [t.strip(".,;:!?\"'\u201c\u201d\u2018\u2019[]{}<>()") for t in s.split()]
    tokens = [t for t in tokens if t and any(ch.isalnum() for ch in t)]
    return len(tokens)


def _split_sentences_in_block(block: str) -> List[str]:
    """Split a paragraph block into sentences while protecting abbreviations/decimals/markers."""
    protected = block
    # Protect common abbreviations (do not split after dot)
    abbr_pat = (
        r"\b(e\.g|i\.e|etc|vs|cf|viz|Fig|Tab|No|Ref|Rev|Sec|sec|Para|"
        r"p|pp|in|ft|max|min|approx|ca|Dr|Mr|Ms|St|Vol|Ch|Pt|Ver)\."
    )
    protected = re.sub(abbr_pat, r"\1<DOT>", protected)
    # Protect dotted multi-part abbreviations like a.m. / p.m. / U.S. / U.K. / et al.
    protected = re.sub(r"\b(a\.m|p\.m|U\.S|U\.K)\.", lambda m: m.group(0).replace(".", "<DOT>"), protected, flags=re.IGNORECASE)
    protected = re.sub(r"\bet\s+al\.", "et al<DOT>", protected, flags=re.IGNORECASE)
    # Protect decimal numbers
    protected = re.sub(r"(\d)\.(\d)", r"\1<DOT>\2", protected)
    # Protect inline single-letter step labels ("A. Remove", "B. Install") and leading digits ("1. Open")
    protected = re.sub(r"(^|[:;]\s+|\s+)([A-Z]|\d+)\.\s+", r"\1\2<DOT> ", protected)
    # Protect ellipses
    protected = protected.replace("...", "<ELLIP>")
    # Split on sentence-ending punctuation followed by whitespace (keep inline a.m./p.m. split if followed by Cap/new sent)
    parts = re.split(r"(?<=[.!?])\s+", protected.strip())
    result: List[str] = []
    for p in parts:
        p = p.replace("<DOT>", ".").replace("<ELLIP>", "...").strip()
        if not p:
            continue
        # Handle inline colon + numbered/lettered list ("as follows: 1. Open... 2. Push...")
        if ":" in p and re.search(r":\s+(?:\d+|[A-Z])\.\s+", p):
            head, tail = p.split(":", 1)
            result.append((head + ":").strip())
            sub_items = re.split(r"\s+(?=(?:\d+|[A-Z])\.\s+)", tail.strip())
            for item in sub_items:
                item = item.strip()
                if item:
                    result.append(item)
        else:
            result.append(p)
    return result


def split_paragraphs_and_sentences(text: str, ui_mode: bool = False) -> List[List[str]]:
    """Split text into paragraphs of sentences (backwards-compatible List[List[str]])."""
    return [sents for _ln, sents in _split_paragraphs_with_lines(text, ui_mode=ui_mode)]


def _split_paragraphs_with_lines(
    text: str, ui_mode: bool = False, already_stripped: bool = False
) -> List[Tuple[int, List[str]]]:
    """Split text into (approx_line_no, sentences) paragraphs, honoring Rule 8.4 and --ui."""
    cleaned = text if already_stripped else _strip_markdown_noise(text, ui_mode=ui_mode)
    if ui_mode:
        # In UI mode, every non-empty line is independent (no merging labels into fake 6.3/6.6 errors).
        # Also split pipe-delimited table rows ("Col A | Col B | Col C") into separate cells.
        result: List[Tuple[int, List[str]]] = []
        for idx, raw_ln in enumerate(cleaned.splitlines(), 1):
            ln = raw_ln.strip()
            if not ln:
                continue
            cells = [c.strip() for c in re.split(r"\s+\|\s+", ln)] if " | " in ln else [ln]
            for cell in cells:
                if not cell:
                    continue
                sents = _split_sentences_in_block(cell)
                if sents:
                    result.append((idx, sents))
        return result

    lines = cleaned.splitlines()
    result = []
    para_lines: List[str] = []
    para_start = 1

    def flush_para(p_lines: List[str], start_ln: int) -> None:
        stripped = [ln.strip() for ln in p_lines if ln.strip()]
        if not stripped:
            return
        if len(stripped) == 1 and stripped[0].startswith("#"):
            return
        sentences: List[str] = []
        buf: List[str] = []
        for ln in stripped:
            if ln.startswith("#"):
                if buf:
                    sentences.extend(_split_sentences_in_block(" ".join(buf)))
                    buf = []
                continue
            is_list_item = bool(re.match(r"^(?:[-*\u2022]|\d+[.)]|[a-zA-Z][.)])\s+", ln))
            if is_list_item:
                if buf:
                    sentences.extend(_split_sentences_in_block(" ".join(buf)))
                    buf = []
                sentences.extend(_split_sentences_in_block(ln))
            elif ln.endswith(":"):
                buf.append(ln)
                sentences.extend(_split_sentences_in_block(" ".join(buf)))
                buf = []
            else:
                buf.append(ln)
        if buf:
            sentences.extend(_split_sentences_in_block(" ".join(buf)))
        if sentences:
            result.append((start_ln, sentences))

    for idx, ln in enumerate(lines, 1):
        if not ln.strip():
            flush_para(para_lines, para_start)
            para_lines = []
        elif ln.strip().startswith("#"):
            flush_para(para_lines, para_start)
            para_lines = []
        else:
            if not para_lines:
                para_start = idx
            para_lines.append(ln)
    flush_para(para_lines, para_start)
    return result


def load_glossary(glossary_path: Optional[str], inline_tn: Optional[str]) -> Set[str]:
    """Load approved Technical Nouns/Verbs keeping multi-word phrases intact (no splitting!)."""
    terms: Set[str] = set()
    if glossary_path:
        p = Path(glossary_path)
        if p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                line = line.split("#", 1)[0].strip()
                if line:
                    terms.add(re.sub(r"\s+", " ", line).lower())
    if inline_tn:
        for item in inline_tn.split(","):
            item = re.sub(r"\s+", " ", item).strip()
            if item:
                terms.add(item.lower())
    return terms


def _build_glossary_masks(glossary: Set[str]) -> Tuple[Set[str], List[re.Pattern]]:
    singles: Set[str] = set()
    phrases: List[re.Pattern] = []
    for term in sorted(glossary, key=len, reverse=True):
        if " " in term:
            phrases.append(re.compile(r"\b" + re.escape(term) + r"\b", re.IGNORECASE))
        else:
            singles.add(term)
    return singles, phrases


def _mask_quoted_for_spelling(sent: str) -> str:
    """Replace double-quoted text so Rule 1.14 keeps quoted UI/screen text untouched."""
    return QUOTED_TEXT_RE.sub(" ", sent)


def _strip_leading_marker(sent: str) -> str:
    return re.sub(r"^\s*(?:[-*\u2022]|\d+[.)]|[A-Za-z][.)])\s+", "", sent).strip()


def _tokenize_with_spans(sent: str) -> List[Tuple[str, str, int, int]]:
    """Return list of (raw, lower, start, end) tokens."""
    out: List[Tuple[str, str, int, int]] = []
    for m in WORD_TOKEN_RE.finditer(sent):
        raw = m.group(0)
        low = raw.lower().strip("'")
        if low:
            out.append((raw, low, m.start(), m.end()))
    return out


def _is_past_participle(word: str) -> bool:
    w = word.lower()
    if w in NON_PP_ED:
        return False
    if w in IRREGULAR_PAST_PARTICIPLES:
        return True
    if w.endswith("ed") and len(w) > 3:
        return True
    return False


def _is_noun_context_after_have(tokens: List[Tuple[str, str, int, int]], idx: int, ste_dict: STEDictionary) -> bool:
    """Distinguish 'have damaged parts' (ADJ+N) from 'has adjusted the linkage' (PERF)."""
    if idx + 1 >= len(tokens):
        return False
    _, nxt, _, _ = tokens[idx + 1]
    if nxt in DETERMINERS or nxt in PREPOSITIONS or nxt in CONJUNCTIONS or nxt in ALL_AUX:
        return False
    # If next token is a noun (plural or known noun/TN) not preceded by "been", treat as ADJ+N
    if nxt in ste_dict.approved_nouns or nxt in COMMON_NOUN_WORDS:
        return True
    if nxt.endswith("s") and len(nxt) > 3 and nxt not in {"is", "as", "was", "has", "this"}:
        return True
    return False


def _classify_word_pos(
    raw: str,
    low: str,
    tokens: List[Tuple[str, str, int, int]],
    idx: int,
    sent: str,
    ste_dict: STEDictionary,
    ui_mode: bool = False,
) -> str:
    """Classify a token occurrence as 'verb', 'noun', or 'uncertain' using local syntax."""
    n = len(tokens)
    prev_low = tokens[idx - 1][1] if idx > 0 else ""
    next_low = tokens[idx + 1][1] if idx + 1 < n else ""
    prev2_low = tokens[idx - 2][1] if idx > 1 else ""
    _, _, start_pos, end_pos = tokens[idx]
    tail_char = sent[end_pos:end_pos + 1]

    # 1. Safety / UI label prefix: "CAUTION:", "NOTE:", "WARNING:"
    if low in SAFETY_LABELS and (tail_char == ":" or (n == 1)):
        return "noun"
    # UI label followed by colon (e.g., "File:", "Design:", "Settings:", "Log:")
    if tail_char == ":" and idx <= 2:
        return "noun"

    # 2. Ready as adjective (predicate / "ready to ...")
    if low == "ready":
        if next_low in {"to", "for"} or prev_low in BE_VERBS | {"not", "now", "when", "is", "are"} or tail_char in {"", ".", ",", ":", ";", "-", "\u2014"}:
            return "noun"
        if "ready" in sent.lower() and (n <= 6 or prev_low.endswith("-only")):
            return "noun"

    # 3. After determiner (the/a/an/this/your/all/two/...) -> noun/modifier
    if prev_low in DETERMINERS:
        # Demonstrative pronoun subject: "This ensures safety.", "That prevents damage."
        if prev_low in {"this", "that"} and low not in COMMON_NOUN_WORDS and low not in ste_dict.approved_nouns:
            if low.endswith("s") and not low.endswith("ss") and len(low) > 3:
                return "verb"
            if low in ste_dict.approved_verbs or low in ste_dict.recurring_errors:
                return "verb"
        # Except "all ensure" / "both rotate"
        if prev_low in {"all", "both"} and low not in COMMON_NOUN_WORDS and not low.endswith("s"):
            return "verb"
        return "noun"

    # 4. After preposition (except 'to' infinitive, 'by' before -ing)
    if prev_low in PREPOSITIONS and prev_low != "to":
        if prev_low == "by" and low.endswith("ing") and low not in ALLOWED_ING_WORDS:
            return "verb"
        return "noun"

    # 5. Infinitive marker 'to'
    if prev_low == "to":
        if low.endswith("s") and low not in {"pass", "press", "access", "process", "cross", "loss", "focus"} and len(low) > 3:
            return "noun"
        if low in {"ground", "settings", "files", "design", "home", "search", "help", "support", "profile", "power", "service", "work", "zero"} and prev2_low in {"connect", "connected", "attach", "attached", "go", "return", "refer", "switch", "back", "send", "move", "apply", "expose", "link", "equal", "set"}:
            return "noun"
        # "to power supply" / "to oil tank"
        if next_low and (next_low in COMMON_NOUN_WORDS or next_low in ste_dict.approved_nouns) and next_low not in DETERMINERS:
            if low in COMMON_NOUN_WORDS and prev2_low in {"connect", "go", "return", "apply", "move", "send", "damage", "leak", "flow", "access"}:
                return "noun"
        return "verb"

    # 6. After modal / do-aux / 'please' / 'never' / 'always' / 'let'
    if prev_low in DO_VERBS and low == "work" and (not next_low or next_low in PREPOSITIONS | CONJUNCTIONS):
        return "noun"
    if prev_low in MODALS | DO_VERBS | {"don't", "doesn't", "didn't", "won't", "can't", "cannot", "couldn't", "shouldn't", "mustn't", "wouldn't", "please", "never", "always", "let", "let's"}:
        return "verb"
    if prev_low == "not" and prev2_low in MODALS | DO_VERBS | {"to"}:
        return "verb"

    # 7. After subject pronoun ("you work", "they rotate", "it extinguishes")
    if prev_low in SUBJECT_PRONOUNS:
        return "verb"

    # 8. After be/have verbs: distinguish progressive/passive verb from predicate noun/adj
    if prev_low in BE_VERBS | {"isn't", "aren't", "wasn't", "weren't"}:
        if low.endswith("ing") and low not in ALLOWED_ING_WORDS:
            return "verb"
        if low.endswith("ed") and low not in {"red", "saved"}:
            if low in COMMON_NOUN_WORDS and (not next_low or next_low in PREPOSITIONS | CONJUNCTIONS):
                return "uncertain"
            return "verb"
        if low in COMMON_NOUN_WORDS or low in ste_dict.approved_nouns or low.endswith("s"):
            return "noun"
        return "uncertain"
    if prev_low in HAVE_VERBS:
        if low.endswith("ed"):
            return "verb"
        return "noun"

    # 9. Immediately followed by a finite verb/aux/modal -> subject noun! ("Oil is...", "Power goes...", "Filters keep...")
    if next_low in BE_VERBS | HAVE_VERBS | MODALS | DO_VERBS | {"shows", "prevents", "gives", "contains", "makes", "becomes", "causes", "sends", "goes", "comes", "stays", "remains", "stops", "starts", "moves", "opens", "closes", "turns", "flows", "drops", "rises", "breaks", "leaks", "fails", "works", "runs", "fits", "uses", "needs", "lets", "gets", "puts", "sets", "cuts", "keeps", "controls"}:
        return "noun"

    # 10. Plural noun or common noun modifier followed by noun/verb/end
    if low in ALLOWED_ING_WORDS:
        return "noun"

    # Sentence-initial / clause-initial imperative check
    is_clause_start = (idx == 0)
    if not is_clause_start:
        between = sent[tokens[idx - 1][3]:start_pos]
        if "," in between or ":" in between or ";" in between:
            is_clause_start = True

    if is_clause_start:
        # Standalone short UI label/button or noun phrase without determiner object
        if ui_mode and n <= 3 and not sent.endswith("."):
            if next_low in DETERMINERS | SUBJECT_PRONOUNS:
                return "verb"
            return "noun"
        # Followed by determiner/pronoun/number -> strong imperative! ("Test the system.", "Cover the unit.", "Wear protective clothing.")
        if next_low in DETERMINERS | {"it", "them", "this", "that", "these", "those", "your", "all", "each", "both", "any", "protective", "damaged", "removed", "new", "old", "empty", "full"}:
            # Guard "Warning lights..." / "Main power..." / "Power cable..."
            if low in {"warning", "caution", "main", "power", "oil", "fuel", "cover", "test", "filter", "pump", "motor", "housing", "file", "files", "design", "search", "log", "logs", "setting", "settings", "save", "load", "reset"} and next_low in COMMON_NOUN_WORDS | ste_dict.approved_nouns:
                return "noun"
            return "verb"
        # If clause starts with a known noun/adj modifier + noun (e.g., "Cover assembly", "Oil pressure", "File size")
        if next_low in COMMON_NOUN_WORDS | ste_dict.approved_nouns:
            # Check if 3rd token is a verb/aux (noun subject phrase)
            if idx + 2 < n and tokens[idx + 2][1] in BE_VERBS | HAVE_VERBS | MODALS | {"is", "are", "was", "were", "come", "comes", "go", "goes", "shows", "flow", "flows", "drop", "drops", "prevent", "prevents"}:
                return "noun"
            if low in COMMON_NOUN_WORDS and n <= 4:
                return "noun"
        # Single-word imperative vs UI label
        if n == 1:
            if ui_mode or low in COMMON_NOUN_WORDS:
                return "noun"
            return "uncertain"

    # 11. Preceded by adjective/noun modifier -> noun! ("hydraulic oil", "top cover", "four screws", "PCB file", "default settings")
    if prev_low in ste_dict.approved_adjs or prev_low in COMMON_NOUN_WORDS or prev_low in ste_dict.approved_nouns:
        if prev_low in COMMON_SUBJECT_NOUNS and low.endswith("s") and not low.endswith("ss") and low not in COMMON_NOUN_WORDS:
            # "The indicator turns green", "The light extinguishes", "Each antenna consists"
            return "verb"
        if low in COMMON_NOUN_WORDS or low in ste_dict.tn_alt_v_only:
            return "noun"

    # 12. Preceded by a digit (e.g., "4 screws", "3D model", "2 files")
    if idx > 0:
        between_txt = sent[tokens[idx - 1][3]:start_pos]
        if any(ch.isdigit() for ch in sent[:start_pos].split()[-1:] and sent[:start_pos].split()[-1] or ""):
            if re.search(r"\d\s*$", sent[:start_pos]):
                return "noun"

    # 13. Known subject + 3rd-person singular -s verb ("antenna consists", "indicator turns", "light extinguishes")
    if prev_low in COMMON_SUBJECT_NOUNS and low.endswith("s") and not low.endswith("ss") and low not in COMMON_NOUN_WORDS:
        return "verb"

    # 14. In UI mode, plural or common hardware/UI words with no verb trigger -> noun
    if low in COMMON_NOUN_WORDS:
        if low.endswith("s") and len(low) > 3 and prev_low not in COMMON_SUBJECT_NOUNS:
            return "noun"
        if ui_mode:
            return "noun"
        return "uncertain"

    return "uncertain"


def _check_noun_clusters(
    sent: str,
    tokens: List[Tuple[str, str, int, int]],
    ste_dict: STEDictionary,
    ui_mode: bool,
) -> List[str]:
    """Rule 2.1: Detect >3 consecutive nouns/noun-modifiers (high-precision)."""
    if ui_mode and len(tokens) <= 4:
        return []
    limit = 4 if ui_mode else 3
    clusters: List[str] = []
    cur: List[Tuple[str, str, int, int]] = []

    def is_noun_like(raw: str, low: str, idx: int) -> bool:
        if low in DETERMINERS | PREPOSITIONS | CONJUNCTIONS | SUBJECT_PRONOUNS | ALL_AUX | SAFETY_LABELS:
            return False
        if low in {"not", "never", "always", "also", "then", "here", "there", "very", "too", "only", "more", "most", "both", "each", "every", "such", "how", "what", "when", "where", "why", "who", "which", "that", "very", "many", "much", "few", "all", "any", "some", "no"}:
            return False
        if low in ste_dict.approved_advs:
            return False
        # Break on clear sentence-initial imperative / finite verbs
        if idx == 0 and low in IMPERATIVE_VERBS and low not in {"runway", "test", "power", "cover", "oil", "fuel", "filter", "pump", "motor", "housing", "file", "design", "search", "load", "save", "reset", "warning", "caution", "safety", "control", "service", "ground", "seal", "lock", "switch", "light", "battery", "engine", "aircraft", "parking", "landing", "cooling", "heating"}:
            return False
        if low in ste_dict.approved_verb_forms and low not in ste_dict.approved_nouns and low not in COMMON_NOUN_WORDS:
            return False
        # Break on -ed/-ing non-noun verbs (unless known noun modifier)
        if low.endswith("ed") and low not in {"red", "bed", "led", "speed", "feed", "seed", "need", "bleed"}:
            return False
        if low.endswith("ing") and low not in ALLOWED_ING_WORDS:
            return False
        # Break on adjectives that aren't noun modifiers (keep light/front/rear/main/high/low/etc. out if standalone adj)
        if low in ste_dict.approved_adjs and low not in ste_dict.approved_nouns and low not in COMMON_NOUN_WORDS:
            return False
        # Break on 3rd-person singular verbs after a noun ("indicator turns green", "values are", "antenna consists")
        if low.endswith("s") and len(low) > 3 and idx > 0 and low not in COMMON_NOUN_WORDS and low not in ste_dict.approved_nouns:
            if low.endswith(("es", "ts", "ks", "ps", "ds", "gs", "ns", "rs", "ls", "ms")):
                # Keep plural noun suffixes (-tions, -ments, -ings, -ers, -ors, -ies, -ers, -ts like bolts/parts/lights/screws)
                if not low.endswith(("tions", "sions", "ments", "ances", "ences", "ities", "ness", "ings", "bolts", "parts", "lights", "screws", "clamps", "wires", "switches", "filters", "files", "logs", "settings", "valves", "pumps", "motors", "units", "items", "pins", "nuts", "seals", "rings", "gears", "shafts", "panels", "plates", "boards", "cards", "cables", "tubes", "pipes", "hoses", "ducts", "tanks", "boxes", "cases", "marks", "signs", "codes", "steps", "rules", "tools", "areas", "zones", "modes", "types", "lines", "edges", "sides", "faces", "holes", "slots", "tasks", "pages", "views", "ports", "nodes", "terms", "specs", "tests", "checks", "leaks", "cracks", "dents", "errors", "faults", "alarms", "alerts", "signals", "values", "limits", "ranges", "rates", "levels", "speeds", "forces", "loads", "weights", "sizes", "systems", "devices", "sensors", "gauges", "meters", "probes", "relays", "fuses", "breakers", "buttons", "screens", "displays", "windows", "dialogs", "menus", "layers", "frames", "tracks", "traces", "covers", "housings", "brackets", "bearings", "bushings", "sleeves", "washers", "rivets", "studs", "springs", "hinges", "latches", "flanges", "nozzles", "vents", "plugs", "caps", "clips", "straps", "guides", "guards", "shields", "lenses", "mirrors", "lamps", "bulbs", "handles", "levers", "knobs", "dials", "keys", "labels", "tags", "notes", "tips", "hints", "users", "pilots", "operators", "technicians", "persons", "people", "areas", "fumes", "agents", "parts", "details", "instructions", "procedures", "precautions", "materials", "surfaces", "systems", "manuals", "results", "records", "reports", "tables", "charts", "graphs", "maps", "diagrams", "figures", "images", "photos", "icons", "forms", "links", "paths", "routes", "groups", "lists", "rows", "columns", "cells", "fields", "assets", "components", "assemblies", "modules", "elements", "connectors", "terminals", "contacts")):
                    return False
        # Require noun signal (known noun, TN, suffix, or capitalized non-sentence-start)
        if low in ste_dict.approved_nouns or low in COMMON_NOUN_WORDS:
            return True
        if low.endswith(("tion", "sion", "ment", "ance", "ence", "ity", "ness", "ship", "ism", "ist", "er", "or", "ing")):
            return True
        if raw[0].isupper() and idx > 0:
            # Skip Title-Case proper noun sequences (likely document/org titles!)
            return False
        if low in {"runway", "aircraft", "fuel", "air", "water", "hydraulic", "electric", "electronic", "engine", "transmission", "landing", "gear", "takeoff", "flight", "cabin", "wing", "tail", "nose", "brake", "cabin", "cockpit", "avionics", "radio", "radar", "battery", "chassis", "console", "firewall", "exhaust", "intake", "bleed", "relief", "bypass", "shutoff", "drain", "vent", "fill", "safety", "marker", "bit-matrix", "matrix", "group", "detection", "distance", "calibration", "resistance", "connection"}:
            return True
        # Out-of-dictionary lowercase alphanumeric tech nouns inside a cluster
        if low not in ste_dict.approved_by_lemma and low not in ste_dict.unapproved_by_lemma and len(low) >= 3:
            return True
        return False

    for i, tok in enumerate(tokens):
        raw, low, st, en = tok
        if cur:
            # Break on punctuation between tokens
            between = sent[cur[-1][3]:st]
            if any(ch in between for ch in ",.;:!?()[]{}\"/\\—–"):
                if len(cur) > limit:
                    clusters.append(" ".join(t[0] for t in cur))
                cur = []
        if is_noun_like(raw, low, i):
            cur.append(tok)
        else:
            if len(cur) > limit:
                clusters.append(" ".join(t[0] for t in cur))
            cur = []
    if len(cur) > limit:
        clusters.append(" ".join(t[0] for t in cur))
    return clusters


def analyze_text(
    text: str,
    ste_dict: STEDictionary,
    mode: str = "procedural",
    glossary: Optional[Set[str]] = None,
    include_examples: bool = False,
    ui_mode: bool = False,
) -> dict:
    max_words = 20 if mode == "procedural" else 25
    glossary = glossary or set()
    glossary_singles, glossary_phrases = _build_glossary_masks(glossary)

    # Strip markdown code blocks/URLs BEFORE normalizing quotes so backtick fences/inline code stay intact
    clean_full = _normalize_quotes(_strip_markdown_noise(text, ui_mode=ui_mode))
    paragraphs = _split_paragraphs_with_lines(clean_full, ui_mode=ui_mode, already_stripped=True)

    structural_issues: List[dict] = []
    style_notes: List[dict] = []
    unapproved_found: Dict[str, List[dict]] = {}
    unapproved_meta: Dict[str, bool] = {}  # True if matched via stem
    dual_traps: Dict[str, dict] = {}
    unknown_words: Set[str] = set()
    ing_flags: Set[str] = set()
    phrase_hits: Dict[str, List[dict]] = {}
    extra_phrase_hits: Dict[str, str] = {}
    phrase_consumed_words: Set[str] = set()
    struct_flagged_tokens: Set[str] = set()
    ing_hard_flagged: Set[str] = set()

    def add_issue(rule: str, loc: str, msg: str, token: Optional[str] = None) -> None:
        structural_issues.append({"rule": rule, "loc": loc, "msg": msg})
        if token:
            struct_flagged_tokens.add(token.lower())

    def add_style(rule: str, loc: str, msg: str) -> None:
        style_notes.append({"rule": rule, "loc": loc, "msg": msg})

    def flag_unapproved(word: str, entries: List[dict], via_stem: bool = False) -> None:
        if word not in unapproved_found:
            unapproved_found[word] = entries
            unapproved_meta[word] = via_stem

    # Mask multi-word glossary phrases on full text copy for phrase matching
    for gpat in glossary_phrases:
        clean_full = gpat.sub(" GLOSTERM ", clean_full)

    # Track exact occurrence indices for glossary masking inside each sentence
    total_sentences = 0
    for p_idx, (_line_no, sents) in enumerate(paragraphs, 1):
        if not ui_mode and len(sents) > 6:
            add_issue("6.6", f"P{p_idx}", f"Paragraph has {len(sents)} sentences (max 6).")

        for s_idx, sent in enumerate(sents, 1):
            total_sentences += 1
            loc = f"P{p_idx}.S{s_idx}"
            sent_masked = sent
            for gpat in glossary_phrases:
                sent_masked = gpat.sub(" GLOSTERM ", sent_masked)

            # Skip pure standalone URL/path/code lines
            raw_sent_toks = _tokenize_with_spans(sent_masked)
            if not any(rt not in {"GLOSTERM", "CODETERM"} for rt, *_ in raw_sent_toks):
                continue

            # Rule 5.1 / 6.3: Sentence length
            wc = count_ste_words(sent)
            if wc > max_words:
                rule_id = "5.1" if mode == "procedural" else "6.3"
                preview = sent[:80] + ("..." if len(sent) > 80 else "")
                add_issue(rule_id, loc, f"{wc}w (max {max_words}): \"{preview}\"")

            # Rule 8.1: Semicolon (hard fail)
            if ";" in sent_masked:
                add_issue("8.1", loc, "Semicolon (;) not permitted; use two sentences.")

            # Rule 8.1/8.2: Em-dash (soft style note — not forbidden by Issue 9, often signals long clause)
            if "\u2014" in sent_masked:
                add_style("8.1/dash", loc, "Em-dash (\u2014): consider splitting sentence or using colon/parentheses.")

            # Rule 4.2: Contractions (apostrophes already normalized!)
            for m in CONTRACTION_RE.finditer(sent_masked):
                add_issue("4.2", loc, f"Contraction '{m.group(0)}' not permitted.", m.group(0))

            # GR-6: Latin abbreviations
            for m in LATIN_ABBR_RE.finditer(sent_masked):
                abbr = m.group(0)
                add_issue("GR-6", loc, f"Latin abbr '{abbr}' -> use English.", abbr.rstrip("."))

            # GR-7: Gendered pronouns / nouns
            for m in GENDER_TERM_RE.finditer(sent_masked):
                add_issue("GR-7", loc, f"Gendered term '{m.group(0)}' -> use neutral term.", m.group(0))

            # Rule 1.14: British spelling (outside double-quoted UI/screen text!)
            unquoted_sent = _mask_quoted_for_spelling(sent_masked)
            for m in BRITISH_RE.finditer(unquoted_sent):
                w = m.group(0)
                us = BRITISH_SPELLING_MAP.get(w.lower(), "US spelling")
                add_issue("1.14", loc, f"UK spelling '{w}' -> '{us}'.", w)

            # Rules 3.2 / 3.4: Forbidden modals & complex auxiliaries
            for m in COMPLEX_VERB_RE.finditer(sent_masked):
                phrase = m.group(0)
                first = phrase.split()[0].lower()
                hint = MODAL_REPLACEMENT_HINT.get(first) if len(phrase.split()) == 1 else None
                msg = f"Non-STE modal/aux '{phrase}' -> use '{hint}'." if hint else f"Non-STE modal/aux '{phrase}'."
                add_issue("3.2/3.4", loc, msg, first if len(phrase.split()) == 1 else None)

            # Rule 3.2 / Issue 9: 'could' nuance (past of CAN OK in descriptive; flag possibility/procedural)
            for m in re.finditer(r"\bcould\b", sent_masked, re.IGNORECASE):
                after = sent_masked[m.end():m.end() + 30]
                if mode == "procedural":
                    add_issue("3.2/3.4", loc, "Modal 'could' in procedural -> use 'can' or imperative.", "could")
                elif COULD_POSSIBILITY_NEXT_RE.search(after) and not PAST_CONTEXT_RE.search(sent_masked[:m.start()]):
                    add_issue("3.2/3.4", loc, "Possibility 'could' -> use 'can'.", "could")
                else:
                    add_style("3.2/3.4", loc, "'could' (OK only as simple past of 'can').")

            # Rule 3.1 / 3.4: Present/past perfect (has/have/had + past participle or wrong irreg)
            toks = _tokenize_with_spans(sent_masked)
            for i, (raw, low, st, en) in enumerate(toks):
                if low in HAVE_VERBS:
                    j = i + 1
                    while j < len(toks) and toks[j][1] in {"not", "never", "already", "always", "also", "just", "now"}:
                        j += 1
                    if j < len(toks):
                        nxt = toks[j][1]
                        if nxt in WRONG_IRREG_PP:
                            add_issue("3.1", loc, f"Incorrect verb form '{raw} {toks[j][0]}'.")
                        elif nxt == "been":
                            if i > 0 and toks[i - 1][1] == "must":
                                add_issue("3.4", loc, f"Perfect auxiliary 'must {raw} been' -> use simple tense.")
                        elif _is_past_participle(nxt) and not _is_noun_context_after_have(toks, j, ste_dict):
                            add_issue("3.4", loc, f"Perfect tense '{raw} {toks[j][0]}' -> use simple tense.")

            # Rule 3.5: Progressive verb (be + V-ing)
            for m in re.finditer(
                r"\b(am|is|are|was|were)\s+(?:not\s+|always\s+|also\s+|still\s+|currently\s+|now\s+)?([a-z]+ing)\b",
                sent_masked,
                re.IGNORECASE,
            ):
                aux, v_ing = m.group(1), m.group(2)
                vl = v_ing.lower()
                after = sent_masked[m.end():m.end() + 25].lstrip()
                has_obj = bool(re.match(r"^(?:the|a|an|this|that|these|those|your|its|our|all|it|them)\b", after, re.IGNORECASE))
                if vl in ALLOWED_ING_WORDS and not has_obj:
                    continue
                if vl in {"missing", "existing", "remaining", "following"} and not has_obj:
                    continue
                add_issue("3.5", loc, f"Progressive verb '{aux} {v_ing}' -> use simple tense.", vl)
                ing_hard_flagged.add(vl)

            # Rule 3.5: Clause-leading gerund/participle verb (e.g. "Using the tool, ...", recurring error #39)
            for m in re.finditer(
                r"(?:^|[,;:]\s+|^\s*(?:[-*\u2022]|\d+[.)]|[A-Za-z][.)])\s+)\s*([A-Za-z]+ing)\s+(?:the|a|an|this|that|these|those|your|its|our|all|any|some|no|each|both|it|them|more|\d+)\b",
                sent_masked,
                re.IGNORECASE,
            ):
                g = m.group(1)
                gl = g.lower()
                if gl in {"during", "including", "excluding", "following", "remaining"}:
                    continue
                if gl in ALLOWED_ING_WORDS and gl != "using":
                    continue
                add_issue("3.5", loc, f"Clause-leading -ing verb '{g}' -> use imperative/'with'.", gl)
                ing_hard_flagged.add(gl)

            # Rule 3.5: Standalone UI progress label ("Installing…", "Loading...")
            m_prog = re.match(r"^\s*([A-Za-z]+ing)\s*(?:\u2026|\.{3})\s*$", sent_masked)
            if m_prog:
                vl = m_prog.group(1).lower()
                add_issue("3.5", loc, f"Progress -ing verb '{m_prog.group(1)}\u2026' -> use simple tense/status.", vl)
                ing_hard_flagged.add(vl)

            # Rule 3.6: Passive voice (be + PP / modal + be + PP)
            in_state_clause = bool(re.match(r"^(?:if|when|whenever|unless|while|before|after)\b", _strip_leading_marker(sent_masked), re.IGNORECASE))
            for i, (raw, low, st, en) in enumerate(toks):
                if low not in BE_VERBS or low == "being":
                    continue
                prev_low = toks[i - 1][1] if i > 0 else ""
                is_modal_passive = prev_low in MODALS or (i >= 2 and prev_low == "not" and toks[i - 2][1] in MODALS)
                j = i + 1
                while j < len(toks) and toks[j][1] in {"not", "always", "also", "never", "only", "now", "then", "already"}:
                    j += 1
                if j >= len(toks):
                    continue
                pp_raw, pp_low = toks[j][0], toks[j][1]
                if not _is_past_participle(pp_low):
                    continue
                has_by_agent = (j + 1 < len(toks) and toks[j + 1][1] == "by")
                if has_by_agent:
                    add_issue("3.6", loc, f"Passive voice '{raw} {pp_raw} by' -> use active voice.")
                elif is_modal_passive and (mode == "procedural" or pp_low in DYNAMIC_PASSIVE_VERBS):
                    # Avoid double-counting if already in "must be <PP>" handled below
                    add_issue("3.6", loc, f"Modal passive '{prev_low} {raw} {pp_raw}' -> use active/imperative.")
                elif mode == "procedural" and not in_state_clause and pp_low not in {"installed", "attached", "connected", "equipped", "designed", "located", "required", "permitted", "approved", "listed", "shown", "rated", "configured", "powered", "energized", "locked", "unlocked", "sealed", "grounded", "shielded", "damaged", "cracked", "dented", "corroded", "worn", "broken", "lost", "empty", "clogged", "jammed", "stuck", "used", "called", "named", "found", "included", "supplied", "provided", "enabled", "disabled", "saved", "loaded", "stored", "made"}:
                    if not re.search(r"\bmake\s+sure\s+that\b", sent_masked[:st], re.IGNORECASE):
                        add_issue("3.6", loc, f"Passive voice '{raw} {pp_raw}' -> use active/imperative.")

            # Rule 3.7: Nominalizations (excluding Issue 9-approved "do a test/check/inspection")
            for m in NOMINALIZATION_RE.finditer(sent_masked):
                add_issue("3.7", loc, f"Nominalization '{m.group(0)}' -> use direct verb.")
            for m in re.finditer(
                r"\b(?:before|after|during)\s+the\s+(removal|installation|replacement|adjustment|inspection|cleaning|lubrication|calibration|disassembly|assembly)\s+of\b",
                sent_masked,
                re.IGNORECASE,
            ):
                add_issue("3.7", loc, f"Nominalization '{m.group(0)}' -> use verb clause (e.g. 'before you ...').")

            # Rule 2.1: Multi-word noun clusters (>3 consecutive nouns)
            for cl in _check_noun_clusters(sent_masked, toks, ste_dict, ui_mode=ui_mode):
                add_issue("2.1", loc, f"Noun cluster >3w: '{cl}'.")

            # Rule 7.1: CAUTION containing personal injury/death terms
            sent_lead = _strip_leading_marker(sent_masked)
            if re.match(r"^CAUTION\s*:", sent_lead, re.IGNORECASE):
                if re.search(r"\b(?:killed?|death|dead|fatal|injur(?:y|ed|e|ies)|hurt|burn(?:s|ed)?|poison(?:ed|ing|ous)?|electrocut(?:ed|ion)|explod(?:e|es|ed)|explosion|blind(?:ed|ness)?|suffocat(?:e|ed|ion)|chok(?:e|ed|ing))\b", sent_lead, re.IGNORECASE):
                    add_issue("7.1", loc, "CAUTION mentions injury/death -> use WARNING.")

            # Rule 5.5: NOTE containing imperative or obligation
            m_note = re.match(r"^NOTE\s*:\s*(.+)$", sent_lead, re.IGNORECASE)
            if m_note:
                note_body = m_note.group(1).strip()
                ntoks = _tokenize_with_spans(note_body)
                if re.search(r"\b(?:must|should|shall|have\s+to|has\s+to|do\s+not|don't|never)\b", note_body, re.IGNORECASE):
                    add_issue("5.5", loc, "NOTE contains instruction/obligation; notes give info only.")
                elif ntoks and ntoks[0][1] in IMPERATIVE_VERBS and len(ntoks) >= 2 and ntoks[1][1] in DETERMINERS | {"it", "them", "this", "that", "sure", "careful"}:
                    add_issue("5.5", loc, f"NOTE contains command '{ntoks[0][0]}'; notes give info only.")

            # Rule 5.4: Trailing condition after imperative command (procedural only, non-UI)
            if mode == "procedural" and not ui_mode and not re.match(r"^(?:WARNING|CAUTION|NOTE)\s*:", sent_lead, re.IGNORECASE):
                lead_toks = _tokenize_with_spans(sent_lead)
                if lead_toks and lead_toks[0][1] in IMPERATIVE_VERBS and not re.match(r"^(?:if|when|whenever|unless|make\s+sure|be\s+sure)\b", sent_lead, re.IGNORECASE):
                    m_cond = re.search(
                        r"\b(if|when|whenever|unless)\s+(?:the|a|an|this|that|these|those|it|they|you|we|there|your|its|no|any|all)\b",
                        sent_lead[lead_toks[0][3]:],
                        re.IGNORECASE,
                    )
                    if m_cond:
                        add_issue("5.4", loc, f"Trailing '{m_cond.group(1)}' clause -> put condition first.")

            # Rule 5.3: 'must' non-imperative in procedural (outside WARNING/CAUTION)
            if mode == "procedural" and not ui_mode and not re.match(r"^(?:WARNING|CAUTION)\s*:", sent_lead, re.IGNORECASE):
                m_must = re.search(r"\bmust\b", sent_masked, re.IGNORECASE)
                if m_must and not re.search(r"\b(?:which|that|where|who)\b.{0,20}\bmust\b", sent_masked, re.IGNORECASE):
                    # Soft-note bare 'must' unless it's 'you must' (direct instruction) or 'must be' already caught
                    if re.search(r"\byou\s+must\b", sent_masked, re.IGNORECASE):
                        add_issue("5.3", loc, "Use imperative instead of 'you must'.")
                    elif not re.search(r"\bmust\s+be\b", sent_masked, re.IGNORECASE):
                        add_style("5.3", loc, "'must' in procedural -> use imperative if this is a command.")

            # Rule 4.5: Unambiguous missing article before singular noun cluster (skip --ui)
            if not ui_mode and mode == "procedural":
                lead_toks = _tokenize_with_spans(sent_lead)
                if len(lead_toks) >= 2 and lead_toks[0][1] in {"turn", "open", "close", "remove", "install", "push", "pull", "disconnect", "connect", "replace", "inspect", "adjust", "move", "release", "attach", "press", "lift", "lower", "tag"}:
                    nxt = lead_toks[1][1]
                    if nxt not in DETERMINERS | PREPOSITIONS | CONJUNCTIONS | {"it", "them", "this", "that", "out", "in", "on", "off", "up", "down", "back", "away", "only"} and not nxt.endswith("s"):
                        last_w = lead_toks[2][1] if len(lead_toks) >= 3 and lead_toks[2][1] not in PREPOSITIONS | CONJUNCTIONS else nxt
                        if last_w in PHYSICAL_PART_NOUNS | {"assembly", "system", "unit", "device", "window", "door", "lid", "hatch", "screen", "display", "button", "file"}:
                            # Ensure not followed by ID number like "circuit breaker 36L7" (that's ID check)
                            if not any(ch.isdigit() for ch in sent_lead.split()[:4] and " ".join(sent_lead.split()[:4]) or ""):
                                add_issue("4.5", loc, f"Possible missing article after '{lead_toks[0][0]}'.")

            # GR-1: Omitted 'that' after make sure / be sure / ensure / recommend / confirm / verify / show
            for m_gr1 in re.finditer(
                r"\b(make\s+sure|makes\s+sure|made\s+sure|be\s+sure|ensure|ensures|ensured|recommend|recommends|recommended|confirm|confirms|confirmed|verify|verifies|verified|show|shows|showed)\s+(?!that\b|to\b|of\b|for\b|about\b|with\b|in\b|on\b|at\b|by\b|from\b|if\b|whether\b|how\b|what\b|when\b|where\b|why\b|who\b|which\b|not\b|all\b|both\b|each\b|no\b)(the|a|an|this|these|those|it|they|you|we|he|she|there|your|its|our|their)\b",
                sent_masked,
                re.IGNORECASE,
            ):
                tail = sent_masked[m_gr1.end():]
                tail_toks = _tokenize_with_spans(tail)[:6]
                # Require a finite verb / aux / modal in the following clause (avoids "verify the value.")
                has_clause_verb = any(
                    t[1] in BE_VERBS | HAVE_VERBS | MODALS | DO_VERBS | {"prepare", "close", "open", "work", "operate", "move", "flow", "stop", "start", "stay", "remain", "match", "exceed", "pass", "fail", "show", "read", "run", "fit", "turn", "use", "obey", "set", "keep", "put", "take", "give", "get", "go", "come", "drop", "rise", "fall", "leak", "break", "hold", "have", "do"}
                    or (t[1].endswith("s") and len(t[1]) > 3 and t[1] not in COMMON_NOUN_WORDS | ste_dict.approved_nouns)
                    for t in tail_toks
                )
                if has_clause_verb:
                    add_issue("GR-1", loc, f"Omitted 'that' after '{m_gr1.group(1)}'.")

            # Rule 1.3 / 9.2 context-specific high-precision verb/meaning checks
            for i, (raw, low, st, en) in enumerate(toks):
                pos_cls = _classify_word_pos(raw, low, toks, i, sent_masked, ste_dict, ui_mode=ui_mode)
                nxt = toks[i + 1][1] if i + 1 < len(toks) else ""
                prev = toks[i - 1][1] if i > 0 else ""

                # 'follow' + instructions/procedure/rules -> OBEY (Rule 1.3)
                if low in {"follow", "follows", "followed"} and pos_cls == "verb":
                    # Check next 1-3 words for FOLLOW_OBEY_NOUNS
                    win = {t[1] for t in toks[i + 1:i + 5]}
                    if win & FOLLOW_OBEY_NOUNS:
                        add_issue("1.3", loc, f"'{raw}' (with instructions/rules) -> OBEY (v).", low)

                # 'change' + physical part -> REPLACE (Rule 1.3)
                if low in {"change", "changes", "changed"} and pos_cls == "verb":
                    win = {t[1] for t in toks[i + 1:i + 4]}
                    if win & PHYSICAL_PART_NOUNS:
                        add_issue("1.3", loc, f"'{raw}' (physical part) -> REPLACE (v).", low)

                # 'charge' + tank/reservoir/system -> FILL / PRESSURIZE (Rule 1.3)
                if low in {"charge", "charges", "charged"} and pos_cls == "verb":
                    win = {t[1] for t in toks[i + 1:i + 4]}
                    if (win & CHARGE_FILL_NOUNS) and "battery" not in win and "batteries" not in win:
                        add_issue("1.3", loc, f"'{raw}' (fluid/gas container) -> FILL / PRESSURIZE (v).", low)

                # 'turn(s|ed)' + color/adj -> BECOME (Rule 9.2)
                if low in {"turn", "turns", "turned"} and nxt in TURN_BECOME_ADJS:
                    add_issue("9.2", loc, f"'{raw} {toks[i+1][0]}' -> BECOME {toks[i+1][0].upper()}.", low)

                # 'above' / 'below' for numerical value comparisons (Rule 1.3 -> MORE THAN / LESS THAN)
                if low in {"above", "below"}:
                    tail_str = sent_masked[en:en + 32]
                    if re.match(r"^\s*(?:\d|the\s+(?:specified|maximum|minimum|limit|threshold)|zero\b)", tail_str, re.IGNORECASE):
                        alt = "MORE THAN" if low == "above" else "LESS THAN"
                        add_issue("1.3", loc, f"'{raw}' (numeric value) -> {alt}.", low)

                # 'gear' as personal equipment (Rule 1.10)
                if low == "gear" and prev in {"your", "their", "our", "his", "her", "personal", "safety", "protective", "flight", "field", "work"}:
                    add_issue("1.10", loc, "'gear' (equipment) -> EQUIPMENT / CLOTHING.", low)

                # 'wear' for clothing/PPE (Rule 1.3 / 9.2 -> PUT ON)
                if low in {"wear", "wears", "wore"} and pos_cls == "verb":
                    win = {t[1] for t in toks[i + 1:i + 4]}
                    if win & {"clothing", "clothes", "gloves", "glove", "goggles", "glasses", "mask", "helmet", "boots", "suit", "apron", "equipment", "protective", "safety", "ear", "hearing", "respirator", "vest", "harness"}:
                        add_issue("1.3", loc, f"'{raw}' (clothing/PPE) -> PUT ON (v).", low)

                # 'activate' for physical machines (Rule 1.3 -> START)
                if low in {"activate", "activates", "activated"} and pos_cls == "verb":
                    win = {t[1] for t in toks[i + 1:i + 4]}
                    if win & {"motor", "pump", "engine", "fan", "heater", "valve", "compressor", "actuator", "unit", "machine", "generator", "blower", "drill", "switch"}:
                        add_issue("1.3", loc, f"'{raw}' (physical equipment) -> START (v).", low)

                # 'contact' for physical touching (Rule 1.3 -> TOUCH)
                if low in {"contact", "contacts", "contacted"} and pos_cls == "verb":
                    win = {t[1] for t in toks[i + 1:i + 4]}
                    if win & {"surface", "floor", "wall", "housing", "plate", "part", "body", "frame", "panel", "edge", "stop", "pin", "seat", "seal", "ground", "metal", "glass", "skin", "eye", "eyes"}:
                        add_issue("1.3", loc, f"'{raw}' (physical contact) -> TOUCH (v).", low)

                # 'extinguish' applied to a light/indicator instead of fire (Rule 1.3)
                if low in {"extinguish", "extinguishes", "extinguished"}:
                    if re.search(r"\b(?:light|lights|lamp|lamps|indicator|indicators|led|leds)\b", sent_masked, re.IGNORECASE):
                        add_issue("1.3", loc, f"'{raw}' (for light/indicator) -> GO OFF.", low)

                # '-free' compounds like dustfree / oilfree (Rule 1.3)
                if re.match(r"^(?:dust|oil|grease|moisture|water|dirt|rust|air|gas|lead|leak|error|smoke|oil)-?free$", low):
                    add_issue("1.3", loc, f"'{raw}' -> CLEAN / WITHOUT ...", low)

            # Extra high-precision phrasal rules
            for phr, pat, alt in EXTRA_PHRASE_RULES:
                m_ep = pat.search(sent_masked)
                if m_ep:
                    extra_phrase_hits[phr] = alt
                    for t in WORD_TOKEN_RE.findall(m_ep.group(0)):
                        phrase_consumed_words.add(t.lower())

            # Multi-word unapproved dictionary phrases (with inflections & noun+prep guard!)
            for phrase, pat, entries, guard_np in ste_dict.multiword_unapproved:
                m_ph = pat.search(sent_masked)
                if not m_ph:
                    continue
                if guard_np:
                    before = sent_masked[:m_ph.start()].rstrip().split()
                    prev_w = before[-1].lower().strip(".,;:!?\"'()") if before else ""
                    if prev_w in DETERMINERS or prev_w in ste_dict.approved_adjs:
                        continue
                # Skip if already caught as extra phrase
                if phrase in extra_phrase_hits:
                    continue
                phrase_hits[phrase] = entries
                for t in WORD_TOKEN_RE.findall(m_ph.group(0)):
                    phrase_consumed_words.add(t.lower())

    # Word-level scan (context-aware across every sentence!)
    seen_word_state: Dict[str, str] = {}  # low -> highest severity seen ("hard", "trap", "ok", "unk")
    word_occurrences_hard: Set[str] = set()
    word_occurrences_noun_only: Set[str] = set()

    for _p_idx, (_line_no, sents) in enumerate(paragraphs, 1):
        for sent in sents:
            # Skip words inside paired double quotes (quoted UI/placard labels cannot be changed; Rules 1.14/8.6.5)
            sent_masked = _mask_quoted_for_spelling(sent)
            for gpat in glossary_phrases:
                sent_masked = gpat.sub(" GLOSTERM ", sent_masked)
            toks = _tokenize_with_spans(sent_masked)
            for i, (raw_tok, low, _st, _en) in enumerate(toks):
                if raw_tok in {"GLOSTERM", "CODETERM"}:
                    continue
                # Skip pure acronyms/codes/part numbers BEFORE updating seen_tokens!
                if any(ch.isdigit() for ch in raw_tok):
                    continue
                if raw_tok.isupper() and len(raw_tok) >= 2 and low not in ste_dict.approved_by_lemma and low not in ste_dict.unapproved_by_lemma:
                    continue
                if low in glossary_singles:
                    continue
                # Handle possessive 's
                base_low = low[:-2] if low.endswith("'s") else low
                if base_low in glossary_singles:
                    continue
                # Skip tokens already hard-flagged structurally or consumed by a phrase hit
                if low in struct_flagged_tokens or base_low in struct_flagged_tokens:
                    continue
                if low in phrase_consumed_words or base_low in phrase_consumed_words:
                    continue
                if ui_mode and base_low in UI_TECH_TOKENS:
                    continue
                # Do not report single-letter tokens or safety label words
                if len(base_low) <= 1:
                    continue

                app, unapp, via_stem = ste_dict.lookup_word_meta(base_low)
                pos_cls = _classify_word_pos(raw_tok, base_low, toks, i, sent_masked, ste_dict, ui_mode=ui_mode)

                # Track -ing advisory (Rule 3.5) only when not already hard-flagged & not allowed
                if base_low.endswith("ing") and len(base_low) > 4 and base_low not in ALLOWED_ING_WORDS:
                    if not app and base_low not in ing_hard_flagged:
                        if not (unapp and pos_cls == "verb"):
                            ing_flags.add(base_low)

                if unapp and not app:
                    poss = {e.get("pos", "") for e in unapp}
                    is_v_only = (poss == {"v"})
                    if is_v_only and pos_cls == "noun":
                        # Used clearly as a noun/TN/UI label -> DO NOT hard-fail!
                        word_occurrences_noun_only.add(base_low)
                        continue
                    if is_v_only and pos_cls == "uncertain" and (
                        base_low in COMMON_NOUN_WORDS
                        or base_low in ste_dict.tn_alt_v_only
                        or base_low in ALLOWED_ING_WORDS
                        or any(e["lemma"] in ste_dict.tn_alt_v_only for e in unapp)
                    ):
                        # Uncertain context on a TN-capable v-only word -> soft POS trap!
                        dual_traps.setdefault(base_low, {"approved": [], "unapproved": unapp, "notes": ["OK only as TN; do not use as verb"]})
                        continue
                    # Also soft-warn if matched via stem on a word in COMMON_NOUN_WORDS when not verb
                    if via_stem and is_v_only and pos_cls != "verb" and base_low in COMMON_NOUN_WORDS:
                        dual_traps.setdefault(base_low, {"approved": [], "unapproved": unapp, "notes": ["OK only as TN; do not use as verb"]})
                        continue
                    # Hard-fail unapproved word (clear verb use or non-v-only unapproved word!)
                    word_occurrences_hard.add(base_low)
                    flag_unapproved(base_low, unapp, via_stem=via_stem)

                elif app and unapp:
                    # Dual POS word (e.g., check (n) vs check (v), test (n) vs test (v), work (n) vs work (v))
                    unapp_poss = {e.get("pos", "") for e in unapp}
                    if pos_cls == "verb" and "v" in unapp_poss:
                        # Recurring error or clear unapproved verb use -> hard fail!
                        if base_low in ste_dict.recurring_errors or base_low in {"test", "check", "damage", "work", "wear", "follow"}:
                            v_entries = [e for e in unapp if e.get("pos") == "v"] or unapp
                            word_occurrences_hard.add(base_low)
                            flag_unapproved(base_low, v_entries, via_stem=via_stem)
                            continue
                    # Suppress noisy trap if clearly noun usage in UI mode on common noun
                    if ui_mode and pos_cls == "noun" and base_low in COMMON_NOUN_WORDS:
                        continue
                    dual_traps.setdefault(base_low, {"approved": app, "unapproved": unapp})

                elif app:
                    other_notes = []
                    for e in app:
                        for mn in e.get("meanings", []):
                            ml = mn.lower()
                            if "for other meanings" in ml or "do not use" in ml or "use only" in ml or "only for" in ml:
                                other_notes.append(f"{e['word']} ({e['pos']}): {mn}")
                    if other_notes:
                        dual_traps.setdefault(base_low, {"approved": app, "unapproved": [], "notes": other_notes})

                else:
                    # Not in dictionary -> candidate TN / TV
                    if base_low not in seen_word_state and base_low not in struct_flagged_tokens:
                        # Skip if exact recurring error (e.g., 'using') was somehow absent from dict
                        if base_low in ste_dict.recurring_errors and base_low == "using" and pos_cls == "verb":
                            rec = ste_dict.recurring_errors[base_low][0]
                            add_issue("3.5", "DOC", f"Recurring error '{base_low}' -> {rec.get('ste', 'USE/WITH')}.", base_low)
                        else:
                            unknown_words.add(raw_tok)
                seen_word_state[base_low] = "seen"

    # Cross-section deduplication: never repeat hard-flagged words in traps/ing/unknown!
    for w in list(dual_traps.keys()):
        if w in unapproved_found or w in struct_flagged_tokens or w in phrase_consumed_words:
            del dual_traps[w]
    ing_flags -= set(unapproved_found.keys()) | ing_hard_flagged | struct_flagged_tokens | phrase_consumed_words
    unknown_words = {
        u for u in unknown_words
        if u.lower() not in unapproved_found
        and u.lower() not in struct_flagged_tokens
        and u.lower() not in phrase_consumed_words
        and u.lower() not in ing_hard_flagged
    }
    # Merge extra phrase hits into unapproved_phrases
    merged_phrases: Dict[str, dict] = {}

    def summarize_unapproved(entries: List[dict], via_stem: bool = False) -> dict:
        alts: List[str] = []
        examples: List[str] = []
        pos_list: List[str] = []
        for e in entries:
            p = e.get("pos", "")
            if p and p not in pos_list:
                pos_list.append(p)
            for a in e.get("alternatives", []):
                if a not in alts:
                    alts.append(a)
            if include_examples and e.get("ste_examples"):
                examples.append(e["ste_examples"][0])
        res: dict = {"pos": pos_list, "alternatives": alts[:6]}
        if via_stem:
            res["stemmed"] = True
        if include_examples and examples:
            res["ste_example"] = examples[0]
        return res

    for phr, entries in sorted(phrase_hits.items()):
        merged_phrases[phr] = summarize_unapproved(entries)
    for phr, alt in sorted(extra_phrase_hits.items()):
        merged_phrases.setdefault(phr, {"pos": ["phr"], "alternatives": [alt]})

    return {
        "mode": mode,
        "max_words_per_sentence": max_words,
        "stats": {
            "paragraphs": len(paragraphs),
            "sentences": total_sentences,
            "structural_issues": len(structural_issues),
            "style_notes": len(style_notes),
            "unapproved_words": len(unapproved_found),
            "unapproved_phrases": len(merged_phrases),
            "pos_meaning_traps": len(dual_traps),
            "ing_forms": len(ing_flags),
            "unknown_words": len(unknown_words),
        },
        "structural_issues": structural_issues,
        "style_notes": style_notes,
        "unapproved_phrases": merged_phrases,
        "unapproved_words": {
            k: summarize_unapproved(v, unapproved_meta.get(k, False))
            for k, v in sorted(unapproved_found.items())
        },
        "pos_meaning_traps": {
            k: {
                "approved_pos": [f"{e['word']} ({e['pos']})" for e in v["approved"]],
                "unapproved_pos": [
                    f"{e['word']} ({e['pos']}) -> {', '.join(e.get('alternatives', [])[:3])}"
                    for e in v["unapproved"]
                ],
                "notes": v.get("notes", []),
            }
            for k, v in sorted(dual_traps.items())
        },
        "ing_forms": sorted(ing_flags),
        "unknown_words": sorted(unknown_words, key=str.lower),
    }


def _compact_json_report(report: dict) -> dict:
    """Drop empty lists/dicts to minimize JSON token footprint while keeping schema parseable."""
    out = {
        "mode": report["mode"],
        "max_words_per_sentence": report["max_words_per_sentence"],
        "stats": {k: v for k, v in report["stats"].items() if v or k in ("paragraphs", "sentences", "structural_issues", "unapproved_words", "unapproved_phrases")},
    }
    for k in ("structural_issues", "style_notes", "unapproved_phrases", "unapproved_words", "pos_meaning_traps", "ing_forms", "unknown_words"):
        val = report.get(k)
        if val:
            out[k] = val
    return out


def format_compact_report(
    report: dict,
    verify_mode: bool = False,
    verbose: bool = False,
    compact: bool = False,
    auto: bool = False,
) -> str:
    """Format analysis in a token-efficient plain-text layout for LLMs and writers."""
    st = report["stats"]
    lines: List[str] = []
    header = "STE-VERIFY" if verify_mode else "STE-ANALYZE"
    lines.append(
        f"[{header}] mode={report['mode']} max={report['max_words_per_sentence']}w "
        f"paras={st['paragraphs']} sents={st['sentences']} "
        f"issues={st['structural_issues']} unapproved={st['unapproved_words'] + st['unapproved_phrases']} "
        f"traps={st['pos_meaning_traps']} ing={st['ing_forms']} unknown={st['unknown_words']}"
    )

    if report["structural_issues"]:
        lines.append("STRUCTURAL ISSUES:" if not verbose else "\nSTRUCTURAL ISSUES:")
        for iss in report["structural_issues"]:
            lines.append(f"- [{iss['rule']}] {iss['loc']}: {iss['msg']}")

    if report["unapproved_phrases"]:
        lines.append("UNAPPROVED PHRASES:" if not verbose else "\nUNAPPROVED PHRASES -> STE ALTERNATIVES:")
        for phr, info in report["unapproved_phrases"].items():
            alts = " | ".join(info["alternatives"][:3 if compact else 6]) if info["alternatives"] else "Rewrite"
            lines.append(f"- {phr} ({'/'.join(info['pos'])}) -> {alts}")

    if report["unapproved_words"]:
        lines.append("UNAPPROVED WORDS:" if not verbose else "\nUNAPPROVED WORDS -> STE ALTERNATIVES:")
        for w, info in report["unapproved_words"].items():
            alts = " | ".join(info["alternatives"][:3 if compact else 6]) if info["alternatives"] else "Rewrite"
            pos_str = "/".join(info["pos"])
            if info.get("stemmed"):
                pos_str = f"~{pos_str}"
            ex = f" [ex: {info['ste_example']}]" if info.get("ste_example") else ""
            lines.append(f"- {w} ({pos_str}) -> {alts}{ex}")

    if report.get("style_notes") and not compact:
        lines.append("STYLE NOTES:" if not verbose else "\nSTYLE NOTES (non-blocking):")
        for sn in report["style_notes"]:
            lines.append(f"- [{sn['rule']}] {sn['loc']}: {sn['msg']}")

    if report["pos_meaning_traps"] and not compact:
        lines.append("POS / MEANING TRAPS:" if not verbose else "\nPOS / MEANING TRAPS (check usage):")
        for w, info in report["pos_meaning_traps"].items():
            parts = []
            if info["approved_pos"]:
                parts.append("OK:" + ",".join(info["approved_pos"]))
            if info["unapproved_pos"]:
                parts.append("NO:" + ";".join(info["unapproved_pos"]))
            if info["notes"]:
                parts.append("NOTE:" + ";".join(info["notes"]))
            lines.append(f"- {w}: " + " | ".join(parts))

    if report["ing_forms"] and not compact:
        lbl = "-ING FORMS:" if not verbose else "\n-ING FORMS (Rule 3.5: only allowed as TN or TN modifier):"
        lines.append(lbl + " " + ", ".join(report["ing_forms"]))

    if report["unknown_words"] and not compact:
        lbl = "OUT-OF-DICTIONARY:" if not verbose else "\nOUT-OF-DICTIONARY WORDS (keep only if valid TN [Rule 1.5] or TV [Rule 1.12]):"
        lines.append(lbl + " " + ", ".join(report["unknown_words"]))

    if compact and not auto:
        pending_parts = []
        if st["pos_meaning_traps"]:
            pending_parts.append(f"traps={st['pos_meaning_traps']}")
        if st["ing_forms"]:
            pending_parts.append(f"ing={st['ing_forms']}")
        if st["unknown_words"]:
            pending_parts.append(f"unknown={st['unknown_words']}")
        if report.get("style_notes"):
            pending_parts.append(f"style_notes={len(report['style_notes'])}")
        if pending_parts:
            lines.append(
                "REVIEW ITEMS: " + " ".join(pending_parts) + " (re-run without --compact to inspect)"
            )

    hard = st["structural_issues"] + st["unapproved_words"] + st["unapproved_phrases"]
    if hard == 0:
        if auto:
            lines.append(
                "RESULT: PASS"
                if not verbose
                else "\nRESULT: PASS (0 hard violations; verify POS traps and TN/TV words if listed)."
            )
        else:
            lines.append(
                "RESULT: PASS (0 automated hard violations; human review required — "
                "confirm meaning, POS traps, TN/TV terms, safety, and uncheckable STE rules; pass --auto to omit)."
            )
    elif verify_mode:
        if auto:
            lines.append(
                "RESULT: FAIL"
                if not verbose
                else "\nRESULT: FAIL (fix listed violations and re-run verify)."
            )
        else:
            lines.append(
                "RESULT: FAIL (fix flagged violations, re-run verify, then perform human review; pass --auto to omit)."
            )
    elif not auto:
        lines.append(
            "REVIEW: Automated pre-check only; human review required for final STE compliance (pass --auto to omit)."
        )

    return "\n".join(lines)


def cmd_lookup(args: argparse.Namespace, ste_dict: STEDictionary) -> int:
    for word in args.words:
        app, unapp = ste_dict.lookup_word(word)
        print(f"=== {word} ===")
        if not app and not unapp:
            print("  Not in STE dictionary (TN [1.5] / TV [1.12] only).")
            continue
        for e in app:
            forms = f" | forms: {', '.join(e['forms'])}" if len(e.get("forms", [])) > 1 else ""
            no_other = " [no other forms]" if e.get("no_other_forms") else ""
            print(f"  APPROVED: {e['word']} ({e['pos']}){forms}{no_other}")
            for m in e.get("meanings", []):
                print(f"    meaning: {m}")
            if args.examples:
                for ex in e.get("ste_examples", [])[:2]:
                    print(f"    STE: {ex}")
        for e in unapp:
            alts = " | ".join(e.get("alternatives", []))
            print(f"  UNAPPROVED: {e['word']} ({e['pos']}) -> {alts}")
            if args.examples:
                for ex in e.get("ste_examples", [])[:2]:
                    print(f"    STE: {ex}")
                for ex in e.get("non_ste_examples", [])[:1]:
                    print(f"    Non-STE: {ex}")
    return 0


def read_input_text(args: argparse.Namespace) -> str:
    # Check 'is not None' so --text "" does NOT hang waiting on stdin!
    if getattr(args, "text", None) is not None:
        return args.text
    if getattr(args, "file", None):
        return Path(args.file).read_text(encoding="utf-8")
    return sys.stdin.read()


def cmd_analyze(args: argparse.Namespace, ste_dict: STEDictionary) -> int:
    text = read_input_text(args)
    glossary = load_glossary(args.glossary, args.tn)
    report = analyze_text(
        text,
        ste_dict,
        mode=args.mode,
        glossary=glossary,
        include_examples=args.examples,
        ui_mode=args.ui,
    )
    if args.json:
        payload = report if args.verbose else _compact_json_report(report)
        payload["review_mode"] = "auto" if args.auto else "human_review"
        print(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))
    else:
        print(
            format_compact_report(
                report,
                verify_mode=False,
                verbose=args.verbose,
                compact=args.compact,
                auto=args.auto,
            )
        )
    return 0


def cmd_verify(args: argparse.Namespace, ste_dict: STEDictionary) -> int:
    text = read_input_text(args)
    glossary = load_glossary(args.glossary, args.tn)
    report = analyze_text(
        text,
        ste_dict,
        mode=args.mode,
        glossary=glossary,
        include_examples=False,
        ui_mode=args.ui,
    )
    if args.json:
        payload = report if args.verbose else _compact_json_report(report)
        payload["review_mode"] = "auto" if args.auto else "human_review"
        print(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))
    else:
        print(
            format_compact_report(
                report,
                verify_mode=True,
                verbose=args.verbose,
                compact=args.compact,
                auto=args.auto,
            )
        )
    hard_errors = (
        report["stats"]["structural_issues"]
        + report["stats"]["unapproved_words"]
        + report["stats"]["unapproved_phrases"]
    )
    return 0 if hard_errors == 0 else 1


def cmd_init(args: argparse.Namespace) -> int:
    """Build or inspect the local BYO-spec paredoc_dict.json."""
    if args.status:
        path = resolve_dict_path(args.output)
        if not path.is_file():
            print(missing_dict_instructions(path), file=sys.stderr)
            return 1
        data = json.loads(path.read_text(encoding="utf-8"))
        print(f"BYO-spec dictionary: {path} ({path.stat().st_size / 1024:.1f} KB)")
        print(f"Standard: {data.get('standard', 'unknown')}")
        print(json.dumps(data.get("stats", {}), indent=2))
        return 0

    out_path = Path(args.output).expanduser() if args.output else default_dict_path()
    try:
        if args.from_pdf:
            payload, unparsed, backend = build_from_pdf(
                Path(args.from_pdf).expanduser(),
                out_path,
                prefer_generic=args.generic,
                keep_md=Path(args.keep_md).expanduser() if args.keep_md else None,
            )
            print(f"Built BYO-spec dictionary via {backend}: {out_path} ({out_path.stat().st_size / 1024:.1f} KB)")
        elif args.from_md:
            payload, unparsed = build_from_markdown(Path(args.from_md).expanduser(), out_path)
            print(f"Built BYO-spec dictionary from Markdown: {out_path} ({out_path.stat().st_size / 1024:.1f} KB)")
        else:
            print(
                "Specify --from-md <file.md>, --from-pdf <file.pdf>, or --status.\n\n"
                + missing_dict_instructions(out_path),
                file=sys.stderr,
            )
            return 2
    except (FileNotFoundError, RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(payload["stats"], indent=2))
    if unparsed:
        print(f"Unparsed rows ({len(unparsed)}):")
        for row in unparsed[:20]:
            print("  ", row)
    return 0


def _chunk_text_with_lines(text: str, max_chunk_words: int, ui_mode: bool = False) -> List[Tuple[int, int, str, int]]:
    """Split text into chunks returning (start_line, end_line, chunk_text, ste_word_count)."""
    raw_lines = text.splitlines()
    if not raw_lines:
        return []
    blocks: List[Tuple[int, int, str, int]] = []
    cur_start = 1
    cur_lines: List[str] = []

    def flush(st_ln: int, end_ln: int, ls: List[str]) -> None:
        blk = "\n".join(ls).strip()
        if blk:
            prose = _strip_markdown_noise(blk, ui_mode=ui_mode)
            wc = count_ste_words(prose)
            blocks.append((st_ln, end_ln, blk, wc))

    fence_char: Optional[str] = None
    fence_len = 0
    for i, ln in enumerate(raw_lines, 1):
        s = ln.strip()
        if ui_mode:
            if s:
                blocks.append((i, i, s, count_ste_words(_strip_markdown_noise(s, ui_mode=True))))
            continue
        if fence_char is not None:
            if not cur_lines:
                cur_start = i
            cur_lines.append(ln)
            if s.startswith(fence_char * fence_len) and s.strip(fence_char) == "":
                fence_char = None
                fence_len = 0
            continue
        m_fence = FENCE_OPEN_RE.match(s)
        if m_fence:
            fence_char = m_fence.group(1)[0]
            fence_len = len(m_fence.group(1))
            if not cur_lines:
                cur_start = i
            cur_lines.append(ln)
            continue
        if not s:
            flush(cur_start, i - 1, cur_lines)
            cur_lines = []
        else:
            if not cur_lines:
                cur_start = i
            cur_lines.append(ln)
    if not ui_mode:
        flush(cur_start, len(raw_lines), cur_lines)

    chunks: List[Tuple[int, int, str, int]] = []
    c_start = 0
    c_end = 0
    c_texts: List[str] = []
    c_words = 0
    for st_ln, end_ln, blk, wc in blocks:
        if c_texts and (blk.lstrip().startswith("#") or c_words + wc > max_chunk_words):
            chunks.append((c_start, c_end, "\n\n".join(c_texts), c_words))
            c_start, c_end, c_texts, c_words = st_ln, end_ln, [blk], wc
        else:
            if not c_texts:
                c_start = st_ln
            c_end = end_ln
            c_texts.append(blk)
            c_words += wc
    if c_texts:
        chunks.append((c_start, c_end, "\n\n".join(c_texts), c_words))
    return chunks


def cmd_chunk(args: argparse.Namespace, ste_dict: STEDictionary) -> int:
    """Split a long document into token-efficient chunks with shared dict header + per-chunk deltas."""
    text = read_input_text(args)
    glossary = load_glossary(args.glossary, args.tn)
    max_chunk_words = args.max_words
    chunks = _chunk_text_with_lines(text, max_chunk_words, ui_mode=args.ui)

    # Run doc-wide analysis ONCE so vocab/traps/unknowns are NOT duplicated per chunk!
    doc_rep = analyze_text(
        text,
        ste_dict,
        mode=args.mode,
        glossary=glossary,
        include_examples=args.examples,
        ui_mode=args.ui,
    )

    chunk_deltas = []
    for idx, (st_ln, end_ln, ch_text, ch_wc) in enumerate(chunks, 1):
        rep = analyze_text(
            ch_text,
            ste_dict,
            mode=args.mode,
            glossary=glossary,
            include_examples=False,
            ui_mode=args.ui,
        )
        # Emit ONLY local structural issues + local word/phrase keys (alternatives live once in shared header!)
        delta = {
            "chunk": idx,
            "lines": f"{st_ln}-{end_ln}",
            "words": ch_wc,
            "issues": rep["structural_issues"],
            "phrases": sorted(rep["unapproved_phrases"].keys()),
            "words_hit": sorted(rep["unapproved_words"].keys()),
        }
        chunk_deltas.append(delta)

    if args.json:
        shared = _compact_json_report(doc_rep)
        shared.pop("structural_issues", None)  # Avoid duplicating per-chunk issues
        payload = {
            "total_chunks": len(chunks),
            "max_chunk_words": max_chunk_words,
            "review_mode": "auto" if args.auto else "human_review",
            "shared": shared,
            "chunks": [
                {k: v for k, v in d.items() if v or k in ("chunk", "lines", "words")}
                for d in chunk_deltas
            ],
        }
        print(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))
        return 0

    st = doc_rep["stats"]
    out: List[str] = [
        f"[STE-CHUNK] chunks={len(chunks)} mode={args.mode} max={doc_rep['max_words_per_sentence']}w "
        f"issues={st['structural_issues']} unapproved={st['unapproved_words'] + st['unapproved_phrases']} "
        f"traps={st['pos_meaning_traps']} ing={st['ing_forms']} unknown={st['unknown_words']}"
    ]
    # Shared glossary/dictionary section ONCE
    if doc_rep["unapproved_phrases"]:
        out.append("PHRASES:")
        for phr, info in doc_rep["unapproved_phrases"].items():
            alts = "|".join(info["alternatives"][:3]) if info["alternatives"] else "Rewrite"
            out.append(f"- {phr}->{alts}")
    if doc_rep["unapproved_words"]:
        out.append("WORDS:")
        for w, info in doc_rep["unapproved_words"].items():
            alts = "|".join(info["alternatives"][:3]) if info["alternatives"] else "Rewrite"
            out.append(f"- {w}->{alts}")
    if not args.compact:
        if doc_rep["pos_meaning_traps"]:
            out.append("TRAPS: " + ",".join(sorted(doc_rep["pos_meaning_traps"].keys())))
        if doc_rep["ing_forms"]:
            out.append("ING: " + ",".join(doc_rep["ing_forms"]))
        if doc_rep["unknown_words"]:
            out.append("TN/TV: " + ",".join(doc_rep["unknown_words"]))

    # Per-chunk compact deltas (no repeated alternatives or boilerplate!)
    for d in chunk_deltas:
        tags = []
        if d["phrases"]:
            tags.append("phr:" + ",".join(d["phrases"]))
        if d["words_hit"]:
            tags.append("w:" + ",".join(d["words_hit"]))
        suffix = (" | " + " ".join(tags)) if tags else ""
        out.append(f"C{d['chunk']}/{len(chunks)} L{d['lines']} ({d['words']}w){suffix}")
        for iss in d["issues"]:
            out.append(f"  [{iss['rule']}] {iss['loc']}: {iss['msg']}")

    if not args.auto:
        out.append(
            "REVIEW: Automated pre-check only; human review required for final STE compliance (pass --auto to omit)."
        )

    print("\n".join(out))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="paredoc",
        description=(
            "paredoc: independent, local BYO-spec ASD-STE100 Issue 9 authoring-aid analyzer, "
            "verifier, and dictionary tool (not endorsed or certified by ASD/STEMG)."
        ),
    )
    parser.add_argument("--version", action="version", version=f"paredoc {__version__}")
    sub = parser.add_subparsers(dest="cmd", required=True)

    pi = sub.add_parser(
        "init",
        help="Build or check your local BYO-spec dictionary index from an official ASD-STE100 Issue 9 copy.",
    )
    pi_src = pi.add_mutually_exclusive_group()
    pi_src.add_argument("--from-md", help="Path to converted ASD-STE100 Issue 9 Markdown (reapmd or generic tables).")
    pi_src.add_argument("--from-pdf", help="Path to official ASD-STE100 Issue 9 PDF (uses reapmd if installed, else generic fallback).")
    pi_src.add_argument("--status", action="store_true", help="Check whether a local BYO-spec dictionary is ready.")
    pi.add_argument("--output", help=f"Destination JSON path (default: {default_dict_path()}).")
    pi.add_argument("--generic", action="store_true", help="Skip reapmd and use generic PDF table extraction (pdfplumber/PyMuPDF).")
    pi.add_argument("--keep-md", help="Optional path to save intermediate Markdown when using --from-pdf.")
    pi.set_defaults(func=cmd_init, needs_dict=False)

    for name, fn in [("analyze", cmd_analyze), ("verify", cmd_verify)]:
        p = sub.add_parser(name, help=f"{name.capitalize()} English text against your local BYO-spec ASD-STE100 Issue 9 index.")
        p.add_argument("--text", help="Inline text to process.")
        p.add_argument("--file", help="Path to input text/markdown file (defaults to stdin).")
        p.add_argument("--mode", choices=["procedural", "descriptive"], default="procedural")
        p.add_argument("--glossary", help="Path to newline-separated approved Technical Nouns/Verbs.")
        p.add_argument("--tn", help="Comma-separated approved Technical Nouns/Verbs.")
        p.add_argument("--dict", dest="dict_path", help="Path to local paredoc_dict.json (overrides PAREDOC_DICT and default user path).")
        p.add_argument("--examples", action="store_true", help="Include STE examples from your local BYO-spec index.")
        p.add_argument("--json", action="store_true", help="Output compact JSON.")
        p.add_argument("--ui", action="store_true", help="UI/modal mode: treat lines independently, skip URLs/paths/extensions/fragments.")
        p.add_argument("--compact", action="store_true", help="Hard violations only (with --auto, also suppresses review-item summary).")
        p.add_argument("--auto", action="store_true", help="Automated/unattended mode: omit human-review invitation lines (default invites human review).")
        p.add_argument("--verbose", action="store_true", help="Include explanatory headers and empty JSON fields.")
        p.set_defaults(func=fn, needs_dict=True)

    pl = sub.add_parser("lookup", help="Look up words in your local BYO-spec ASD-STE100 Issue 9 dictionary.")
    pl.add_argument("words", nargs="+", help="Words to look up.")
    pl.add_argument("--dict", dest="dict_path", help="Path to local paredoc_dict.json.")
    pl.add_argument("--examples", action="store_true", help="Show STE / Non-STE examples from your local index.")
    pl.set_defaults(func=cmd_lookup, needs_dict=True)

    pc = sub.add_parser("chunk", help="Split a long document into token-efficient chunks with shared header + deltas.")
    pc.add_argument("--file", help="Path to input file (defaults to stdin).")
    pc.add_argument("--text", help="Inline text.")
    pc.add_argument("--mode", choices=["procedural", "descriptive"], default="procedural")
    pc.add_argument("--max-words", type=int, default=350, help="Target max words per chunk.")
    pc.add_argument("--glossary", help="Path to approved Technical Nouns/Verbs file.")
    pc.add_argument("--tn", help="Comma-separated approved Technical Nouns/Verbs.")
    pc.add_argument("--dict", dest="dict_path", help="Path to local paredoc_dict.json.")
    pc.add_argument("--examples", action="store_true", help="Include STE examples in shared header.")
    pc.add_argument("--json", action="store_true", help="Output compact JSON.")
    pc.add_argument("--ui", action="store_true", help="UI/modal mode.")
    pc.add_argument("--compact", action="store_true", help="Omit traps, -ing hints, and unknown words from shared header.")
    pc.add_argument("--auto", action="store_true", help="Automated/unattended mode: omit human-review invitation line.")
    pc.add_argument("--verbose", action="store_true", help="Include empty JSON fields.")
    pc.set_defaults(func=cmd_chunk, needs_dict=True)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "needs_dict", True):
        return args.func(args)
    try:
        dict_path = resolve_dict_path(getattr(args, "dict_path", None))
        ste_dict = STEDictionary(dict_path)
    except FileNotFoundError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    return args.func(args, ste_dict)


if __name__ == "__main__":
    raise SystemExit(main())
