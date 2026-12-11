"""Fixed, fictional story data for the first NEBULA prototype."""

OBJECTIVE = "Find Dr. Elian Voss, the scientist who vanished from the town."

OPENING = (
    "A storm has passed over the small town of Lumen. Dr. Elian Voss is missing, "
    "and the townspeople disagree about when anyone last saw the scientist. "
    "You begin in the Town Square."
)

START_LOCATION = "town_square"

# The person the player is looking for. Not a character the player can meet:
# his whereabouts are the mystery, so the game never reveals a location for him.
MISSING_PERSON = {
    "name": "Dr. Elian Voss",
    "short_name": "Dr. Voss",
    "aliases": (
        "voss", "elian", "elian voss", "dr voss", "doctor voss", "dr elian voss",
        "doctor", "the doctor", "scientist", "the scientist",
    ),
}

LOCATIONS = {
    "town_square": {
        "name": "Town Square",
        "description": "A rain-darkened square surrounded by shuttered shops.",
        "aliases": ("square", "town square", "plaza"),
        "connections": ("clinic",),
        "clue_id": "square_notice",
        "clue_text": "A damp notice says Dr. Voss was expected at the clinic after dusk.",
    },
    "clinic": {
        "name": "North Clinic",
        "description": "A modest clinic with a generator humming in the back room.",
        "aliases": ("clinic", "north clinic"),
        "connections": ("town_square", "observatory"),
        "clue_id": "clinic_log",
        "clue_text": "The visitor log has a torn page covering the hour Dr. Voss arrived.",
    },
    "observatory": {
        "name": "Hilltop Observatory",
        "description": "A small observatory overlooking the roofs of Lumen.",
        "aliases": ("observatory", "hilltop observatory", "the hill"),
        "connections": ("clinic",),
        "clue_id": "observatory_signal",
        "clue_text": "A receiver has recorded a brief signal from beyond the town limits.",
    },
}

CHARACTERS = {
    "mara_vale": {
        "name": "Mara Vale",
        "role": "Town coordinator",
        "location": "town_square",
        "profile": "Practical and watchful; she organizes the town during emergencies.",
        "aliases": ("mara", "mara vale", "coordinator"),
        "dialogue": "Mara says Dr. Voss had been asking about unusual readings outside Lumen.",
    },
    "sami_reed": {
        "name": "Sami Reed",
        "role": "Clinic technician",
        "location": "clinic",
        "profile": "Patient and precise; Sami maintains the clinic's equipment.",
        "aliases": ("sami", "sami reed", "technician"),
        "dialogue": "Sami remembers the storm disrupting the clinic's power, but not Dr. Voss leaving.",
    },
    "orin_bell": {
        "name": "Orin Bell",
        "role": "Observatory keeper",
        "location": "observatory",
        "profile": "Curious and reserved; Orin catalogs every signal the observatory receives.",
        "aliases": ("orin", "orin bell", "observatory keeper"),
        "dialogue": "Orin says a signal appeared around the time Dr. Voss disappeared, though its source is unclear.",
    },
}
