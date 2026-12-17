"""Fixed, fictional story data for NEBULA: Lumen.

NEBULA-story.md is the source of truth. Every story line, trigger and location
here is data taken from it; game code reads this module and never hardcodes story.
"""

GAME_TITLE = "NEBULA: Lumen"

OBJECTIVE = "Find Dr. Elian Voss, the scientist who vanished from the town."

OPENING = (
    "A storm has passed over the small town of Lumen. Dr. Elian Voss is missing, "
    "and the townspeople disagree about when anyone last saw the scientist. "
    "You begin in the Town Square."
)

START_LOCATION = "town_square"

# The person the player is looking for. Not a character the player can meet:
# his whereabouts are the mystery, so the game never reveals them before a path
# unlocks his location.
MISSING_PERSON = {
    "name": "Dr. Elian Voss",
    "short_name": "Dr. Voss",
    "location": "relay_station",
    "aliases": (
        "voss", "elian", "elian voss", "dr voss", "doctor voss", "dr elian voss",
        "doctor", "the doctor", "scientist", "the scientist",
    ),
}

LOCATIONS = {
    "town_square": {
        "name": "Town Square",
        "description": "A rain-darkened square surrounded by shuttered shops.",
        "aliases": ("square", "town square", "plaza", "town"),
        "connections": ("clinic",),
        "clue_id": "square_notice",
        "clue_text": "A damp notice says Dr. Voss was expected at the clinic after dusk.",
        # The object the 2D game shows for investigating here (story: Spots).
        "clue_spot": "Notice board",
        "details": (),
    },
    "clinic": {
        "name": "North Clinic",
        "description": "A modest clinic with a generator humming in the back room.",
        "aliases": ("clinic", "north clinic"),
        "connections": ("town_square", "observatory"),
        "clue_id": "clinic_log",
        "clue_text": "The visitor log has a torn page covering the hour Dr. Voss arrived.",
        "clue_spot": "Visitor log",
        "details": (),
    },
    "observatory": {
        "name": "Hilltop Observatory",
        "description": "A small observatory overlooking the roofs of Lumen.",
        "aliases": ("observatory", "hilltop observatory", "the hill"),
        "connections": ("clinic", "relay_station"),
        "clue_id": "observatory_signal",
        "clue_text": "A receiver has recorded a brief signal from beyond the town limits.",
        "clue_spot": "Receiver",
        # Found by looking around, not by investigating.
        "details": (
            {
                "id": "belled_key_ring",
                "text": "A key ring with a small brass bell hangs by the door.",
                # The object the 2D game shows for looking around here.
                "spot": "Key ring by the door",
            },
        ),
    },
    "relay_station": {
        "name": "Old Relay Station",
        "description": "An abandoned relay station on the ridge north of town, half-buried in storm debris.",
        "aliases": ("relay station", "old relay station", "relay", "station", "ridge"),
        "connections": ("observatory",),
        "clue_id": None,
        "clue_text": None,
        "details": (),
        # Closed until a story path unlocks it; until then it is never listed.
        "locked": True,
        "locked_message": "You don't know of any way out of town in that direction.",
    },
}

CHARACTERS = {
    "mara_vale": {
        "name": "Mara Vale",
        # Hindi verbs follow it (story: Gender).
        "gender": "female",
        "role": "Town coordinator",
        "location": "town_square",
        "profile": "Practical and watchful; she organizes the town during emergencies.",
        "personality": "Calm, direct and practical; wants facts and never guesses about people.",
        # Story: speaking styles.
        "speaking_style": (
            "Short and practical. One or two brief sentences in plain words, no filler. States "
            "what she has seen, asks for facts, or names the next practical step. Never rambles "
            "or speculates."
        ),
        "aliases": ("mara", "mara vale", "coordinator"),
        # Her opening line; talking to her records it as her statement.
        "dialogue": "Dr. Voss kept asking me about strange readings outside Lumen. I thought it was just his work.",
        "lines": (
            "Half the town lost power in that storm. I've been checking on people since dawn.",
            "If you find something, tell me. I can't organize a search on rumours.",
            "Sami's been on edge, but he's been on shift for two days straight.",
            "Dr. Voss wasn't one for small talk. Always had his head in his readings.",
            "Facts first. Then we decide what to do.",
            "I don't trade in gossip. Bring me something solid.",
            "Voss kept odd hours. Nobody thought much of it.",
        ),
        # Lines about what the player mentioned (story: topic lines); TOPICS has the words.
        "topic_lines": {
            "accusation": (
                "I've told you what I saw. Check it.",
                "Ask me straight and I'll answer straight.",
                "I don't point fingers without proof. Neither should you.",
            ),
            "voss": (
                "Dr. Voss asked me about those readings more than once. He never said why.",
                "I didn't see him that night. Start with the people who did.",
                "He kept his work to himself. I didn't push him on it.",
            ),
            "storm": (
                "Bad storm. Shops shut, lights out. People first, repairs after.",
                "I've been going door to door since the storm. People need checking on.",
            ),
            "night": (
                "That night I was seeing to the town. I didn't see what happened at the clinic.",
                "Check the times. Who was where, and when.",
            ),
            "job": (
                "I'm the town coordinator. When something goes wrong in Lumen, I get people organized.",
                "I look after the town. Right now that means checking on everyone.",
            ),
            "thanks": (
                "No need. Just bring me facts.",
                "That's what I'm here for.",
            ),
            "greeting": (
                "Hello. What do you need to know?",
                "Tired, but on my feet. What have you found?",
            ),
        },
        # Said when confronted with nothing that moves the story.
        "pressed_line": "If you find something, tell me. I can't organize a search on rumours.",
        # Shown when her AI-written line is blocked (story: unsure lines).
        "unsure_lines": (
            "I only deal in what I've seen.",
            "Can't help you there. I didn't see it.",
            "That's not something I know, and I won't guess.",
        ),
        # What her AI lines must stay consistent with (from NEBULA-story.md).
        "facts": (
            "You are Lumen's town coordinator and have been checking on people since the storm.",
            "You know Lumen well, including the town's old maps, but you never name places "
            "you haven't been asked about.",
            "Dr. Voss kept asking you about strange readings outside Lumen.",
            "You stick to what you have seen. You never guess about people or accuse anyone.",
        ),
        # She never guesses about people (story: Mara Vale), and she knows the old maps.
        "never_says": (
            "guilty", "culprit", "is lying", "is hiding", "did it",
            # Found in live probing: she denied knowing the old maps, or Lumen itself.
            "no old maps", "dont have any old maps", "dont know anything about old maps",
            "never been one for old maps", "never seen the old maps", "digital maps",
            "never been to lumen",
        ),
        # The same rules for her Hinglish lines (spelling variants are matched by game/hinglish.py).
        "never_says_hi": (
            "doshi", "mujrim", "gunehgar", "apradhi", "kasoorvar", "jhooth bol raha", "jhooth bol rahe",
            "jhooth bolta", "jhooth bolte", "chhupa raha", "chhupa rahe", "usi ne kiya",
            "purane map nahi", "purane maps nahi", "koi map nahi", "lumen kabhi nahi",
        ),
        # Things she knows: a line naming one while denying knowledge is blocked.
        "known_topics": ("map", "maps"),
    },
    "sami_reed": {
        "name": "Sami Reed",
        "gender": "male",
        "role": "Clinic technician",
        "location": "clinic",
        "profile": "Patient and precise; Sami maintains the clinic's equipment.",
        "personality": "Patient and precise, but nervous and defensive right now. Never lies about Voss.",
        "speaking_style": (
            "Nervous and rambling, but within one or two sentences: anxious asides that trail "
            "off, quick apologies, over-explains small things like the equipment or the storm, "
            "and drifts back to the back room. Defensive when pressed, but never lies."
        ),
        "aliases": ("sami", "sami reed", "technician"),
        "dialogue": "I already told everyone. I don't remember him leaving.",
        "lines": (
            "Why does everyone keep asking me?",
            "Sorry, I... the equipment's been acting up since the storm.",
            "He came in at dusk. I remember that much. After that, the lights went.",
            "I didn't do anything to him. I just didn't see.",
            "Can we talk later? I need to check the back room.",
            "I've fixed that monitor three times today. It keeps flickering. "
            "Like everything else around here, I guess.",
            "People keep looking at me like I did something. I just work here. "
            "I fix things. That's all I do.",
            "Sorry, I keep looking at the back room. It's a habit. Don't read anything into it.",
        ),
        # Lines about what the player mentioned (story: topic lines); TOPICS has the words.
        "topic_lines": {
            "accusation": (
                "I'm not lying. I know how it looks, but I'm not.",
                "Please don't say it like that. I'd never hurt him.",
                "Ask me calmly, please. I can't think when people push.",
            ),
            "bell": (
                "A small bell, like keys. Near the front door. That's all I heard.",
                "I don't know whose bell it was. I only heard it. I didn't see anyone.",
                "I keep thinking about that little bell. I wish I'd gone to look.",
            ),
            "voss": (
                "He signed the visitor log, like everyone does. I... that's what I remember.",
                "He came at dusk. I didn't see him leave. I'm sorry, I really didn't.",
                "I hope he's all right. I think about it, and then I, um... check the equipment again.",
            ),
            "storm": (
                "The storm cut the power. The equipment hates that. Sorry, I'm rambling.",
                "I don't like storms. First everything flickers, then everyone wants answers.",
            ),
            "night": (
                "When the lights went, I was in the back room with the generator. I mean... that's where I was.",
                "It was dark. I spent the whole blackout in the back room.",
            ),
            "job": (
                "I look after the clinic's equipment. If something breaks, I fix it. Usually.",
                "I'm just the technician. Machines are easier than people, honestly.",
            ),
            "thanks": (
                "Oh. Um, sure. Thank you for asking nicely.",
                "It's okay. I should get back to the equipment.",
            ),
            "greeting": (
                "Oh, hello. Sorry, you startled me.",
                "I'm fine. Just tired. It's been two days.",
            ),
        },
        # Topics that open only after a story beat.
        "topics_after": {"bell": "sami_confession"},
        # Said when the player shows him an item, by knowledge label.
        "reactions": {"clinic_log": "I didn't tear anything. I swear."},
        # Said when confronted with nothing that moves the story.
        "pressed_line": "Why does everyone keep asking me?",
        "unsure_lines": (
            "I... I don't know. I was in the back room.",
            "I'm not sure. Sorry. It was dark, and I was busy with the equipment.",
            "I really can't say. I wish I could, I... sorry.",
        ),
        "facts": (
            "Dr. Voss arrived at the clinic at dusk and signed the visitor log.",
            "When the storm cut the power, you spent the blackout in the back room with the generator.",
            "You never saw Dr. Voss leave.",
            "You never lie about Dr. Voss. If you don't know something, you say you don't know.",
            "You are nervous and defensive, but everything you say is true.",
        ),
        # Facts that hold once a story beat has happened (story: the bell, after his confession).
        "facts_after": {
            "sami_confession": (
                "Near the front door you heard a small bell, like a key ring. You don't know "
                "whose it was, and you never guess where the sound came from.",
            ),
        },
        # Sami never lies about Voss: he didn't see him leave, and tore nothing.
        "never_says": (
            "saw him leave", "saw him go", "saw him walk", "saw where", "i saw him",
            "he left alone", "i tore", "heard nothing", "didn't hear anything",
            # Found in live probing: he heard the door and a bell, so these are lies.
            "nothing unusual", "didn't hear", "did not hear", "no one came", "nobody came",
            # Found in live probing: he doesn't know Voss stayed, so these are lies too.
            "he didn't leave", "he never left", "he was still here", "he stayed",
            # He was alone in the back room.
            "back room together", "he was with me", "with me in the back room",
            # He never explains the bell away (story: the bell, after his confession).
            "storage room keys", "storage keys", "keys to the storage", "keys on the counter",
            "door chime", "doorbell", "door bell", "bell on the door", "door jingles",
            "wind chime",
        ),
        # The same rules for his Hinglish lines.
        "never_says_hi": (
            "jaate dekha", "jaate hue dekha", "jaate huye dekha", "jaate hue bhi dekha", "nikalte dekha",
            "nikalte hue dekha", "akele gaye", "akele chale gaye", "akele nikle", "maine phaad*",
            "maine hi phaad*", "kuch nahi suna", "kuch bhi nahi suna", "kuch suna nahi", "awaaz nahi suni",
            "awaaz nahi thi", "awaaz nahi aayi", "koi nahi aaya", "kuch ajeeb nahi", "woh nahi gaye",
            "woh gaye nahi", "kabhi nahi gaye", "yahin ruke", "mere saath the", "mere saath back room",
            "darwaze ki ghanti", "door ki ghanti", "storage ki", "counter par",
            # Found in a live probe: he denied the bell he heard.
            "ghanti nahi", "ghanti ko nahi", "ghanti suni nahi", "ghanti suni hi nahi", "ghanti kabhi nahi",
            "ghanti ki awaaz nahi", "koi ghanti nahi", "kisi bhi ghanti", "bell nahi", "bell ko nahi",
            "bell suna nahi", "bell suni nahi",
        ),
        # Explanations that are fine alone but explain the bell away when it is mentioned.
        "unexplained": (
            {
                "id": "bell",
                "topic": (
                    "bell", "bells", "jingle", "jingled", "jingles", "jingling", "keys", "key ring",
                    "keyring", "chime", "ringing", "rang", "rings",
                ),
                "explanations": (
                    "just the storm", "was the storm", "from the storm", "the wind", "old building",
                    "on the counter", "storage", "my keys", "my own keys", "clinic keys", "our keys",
                    "spare keys", "must have been", "probably", "i think it was", "maybe it was",
                    "could have been", "sounded like the", "its just", "it was just",
                    # Found in live probing: he invented how the sound was made.
                    "the counter", "falling", "fell", "dropped", "hitting", "onto a surface",
                    # Found in a live probe: "The bell sound was just the front door."
                    "was just", "just the door", "just the front door", "was the door",
                    "was the front door", "came from the door", "came from the front door",
                    # Found in the same probe: guesses that the bell was the clinic's own things.
                    "assumed", "assume", "maybe the", "were just", "clinics keys", "clinics own",
                    "clinics old", "log system",
                    # Agreeing with the player's own guess, or making the bell a fixture.
                    "possibility", "i suppose", "always been", "been there",
                ),
                "topic_hi": ("ghanti*", "chaabi*", "key ring", "bell", "keys", "khanak*", "=jhankaar*",
                             "=jhankar*", "baji", "bajti"),
                "explanations_hi": (
                    "storm ki", "storm ke", "storm se", "storm thi", "toofan*", "hawa", "hawaon", "shayad",
                    "lagta hai", "ho sakta hai", "ho sakti hai", "hogi", "hoga", "honge", "meri ghanti",
                    "meri chaabi*", "meri hi", "hamari", "clinic ki", "clinic ke", "storage", "counter",
                    "gir gayi", "giri", "girne", "generator ki", "generator ke", "generator se",
                    "generator ko", "equipment", "monitor", "phone", "patient*", "darwaza hi", "door hi",
                    "matlab nahi", "bas door", "bas darwaz*", "sirf door", "sirf darwaz*",
                ),
            },
        ),
    },
    "orin_bell": {
        "name": "Orin Bell",
        "gender": "male",
        "role": "Observatory keeper",
        "location": "observatory",
        "profile": "Curious and reserved; Orin catalogs every signal the observatory receives.",
        "personality": (
            "Calm, friendly and helpful on the surface; steers suspicion away from himself. "
            "Under pressure he gets quieter, not angrier."
        ),
        "speaking_style": (
            "Polite and careful. Courteous and a little formal, with gentle, measured phrasing. "
            "Chooses each word with care, never says more than he must, steers the talk toward "
            "Sami or the storm, and opens each line differently."
        ),
        "aliases": ("orin", "orin bell", "observatory keeper"),
        "dialogue": "A signal came in around the time he vanished. The source is unclear, I'm afraid.",
        "lines": (
            "Poor Sami. He's been so shaken since the storm.",
            "Storms do strange things to the receiver. Most of what it hears is noise.",
            "Elian loved a mystery. I hope he's just sheltering somewhere.",
            "Have you spoken to Sami? He was at the clinic all night.",
            "I'd help more if I could. The data simply isn't clear.",
            "Do sit, if you like. It's a cold night to be out asking questions.",
            "I'm sure there's a sensible explanation. There usually is.",
            "The storm took out the road lights. I do hope everyone got home safely.",
        ),
        # Lines about what the player mentioned (story: topic lines); TOPICS has the words.
        "topic_lines": {
            "accusation": (
                "That's a heavy thing to say. I hope you're sure.",
                "I understand you're worried. We all are.",
            ),
            "bell": (
                "How curious. I couldn't say what that might be.",
                "Is it important? Do sit down, it's cold outside.",
            ),
            "signal": (
                "The source is unclear, I'm afraid. I wouldn't read too much into it.",
                "It was a brief signal. After that, only noise.",
                "I logged it, as I log everything. There isn't much more to tell.",
            ),
            "voss": (
                "Elian was always chasing the next question. It's like him to lose track of time.",
                "A remarkable mind, Elian. I do hope he's keeping warm.",
                "Perhaps Sami could tell you more. He was the one at the clinic.",
            ),
            "storm": (
                "A dreadful storm. I've rarely known one so loud.",
                "We have our own batteries here, so the storm troubled us less than most.",
            ),
            "night": (
                "It was a confusing night for everyone. I'd rather not add to the rumours.",
                "I can't say much about that night, I'm sorry. Have you asked Sami?",
            ),
            "job": (
                "I keep the observatory, and I catalog every signal it receives. Quiet work, mostly.",
                "I listen to the sky and write down what I hear. It suits me.",
            ),
            "thanks": (
                "Not at all. Do take care out there.",
                "You're very kind. I'm always glad to talk.",
            ),
            "greeting": (
                "Good evening. Do come in out of the cold.",
                "I'm quite well, thank you. A little short of sleep.",
            ),
        },
        # His lines and cover facts are his cover story, so they stop once he has confessed.
        "lines_until": "orin_confession",
        "unsure_lines": (
            "I'm afraid I can't help with that.",
            "That's rather outside what I know, I'm sorry.",
            "I wish I could tell you more. I'm afraid I can't.",
        ),
        "facts": (
            "You keep the Hilltop Observatory and catalog every signal it receives.",
            "You stay calm and polite and steer the talk toward Sami or the storm.",
            "You never say where Dr. Voss is or what you did on the night of the storm.",
        ),
        "cover_facts": (
            "Your cover story: a signal came in around the time Dr. Voss vanished, and its "
            "source is unclear.",
        ),
        # What his cover story must not say in Hinglish, from live probes: that he was at
        # the clinic, or with Dr. Voss, on the night of the storm.
        "cover_never_says_hi": (
            "main us raat", "main uss raat", "main raat bhar", "main clinic", "main bhi clinic",
            "main bhi wahan", "main bhi wahin", "hum dono", "main unke saath", "main uske saath",
            "main voss ke saath", "main dr voss ke saath", "main elian ke saath",
        ),
        # Confronted with too little evidence to confess, by how much he faces.
        "deflections": (
            (0, "I'm not sure what you're getting at. I've told you what I know."),
            (2, "(quieter) That's... a coincidence. A lot of things happened that night."),
        ),
    },
}

# The evidence Orin's confession counts, by knowledge label (story: clues 2, 3, 6, 7).
ORIN_EVIDENCE = ("clinic_log", "observatory_signal", "Sami Reed's confession", "belled_key_ring")

# Words that make a conversation confrontational rather than calm. Only calm
# conversations earn a character's trust (story: Sami opens up when treated calmly).
CONFRONTATIONAL_WORDS = (
    "accuse", "accused", "accusing", "blame", "blamed", "lie", "lied", "lies", "lying",
    "liar", "guilty", "confront", "threaten", "admit", "confess", "hiding", "culprit",
    "your fault", "did it", "did something",
)
# The same in Hinglish ("aap jhooth bol rahe ho"), in any common spelling.
CONFRONTATIONAL_WORDS_HI = (
    "jhooth*", "jhut*", "chhupa", "chhupa*", "chhipa*", "doshi", "mujrim", "gunehgar", "apradhi",
    "kasoor*", "ilzaam*", "dhamki", "kabool*", "qubool*", "kubool*", "aapki galti", "tumhari galti",
    "teri galti", "aapne kiya", "aapne hi kiya", "tumne kiya", "tumne hi kiya", "aapne kuch kiya",
    "tumne kuch kiya", "sach batao", "sach bolo", "sach bataiye", "sach sach",
)

# What the player can mention, most telling first, in any common spelling of English or
# Hinglish (see has_term in game/hinglish.py for =, ^ and *). A character answers the
# first topic they have a line for.
TOPICS = {
    "accusation": (*(f"={word}" for word in CONFRONTATIONAL_WORDS), *CONFRONTATIONAL_WORDS_HI),
    "bell": ("bell*", "ghanti*", "chaabi*", "keys", "key ring", "keyring", "jingl*"),
    "signal": ("signal*", "receiver", "reading*", "transmission*"),
    "voss": (
        "voss", "elian", "doctor", "scientist", "missing", "gayab", "laapata", "him", "did he", "was he",
        "is he", "unhe", "unko", "unhone", "unke baare",
    ),
    "storm": (
        "storm*", "toofan*", "tufan*", "mausam", "mosam", "weather", "baarish*", "rain", "raining", "thand*", "cold",
        "wind", "bijli kadak*",
    ),
    "night": (
        "that night", "the night", "last night", "us raat", "uss raat", "kal raat", "woh raat", "raat ko",
        "raat mein", "blackout", "andher*", "light", "lights", "bijli", "power", "generator", "ajeeb*",
        "strange", "what happened", "kya hua", "where were you", "kahan the", "kahan thi",
    ),
    "job": (
        "job", "work", "kaam", "naukri", "duty", "what do you do", "kya karte", "kya karti", "apne baare",
        "about yourself", "who are you", "kaun ho", "kaun hain", "aap kaun",
    ),
    "thanks": ("thanks", "thank", "thankyou", "thx", "shukriya*", "dhanyavaad*", "dhanyawad*", "meherbani"),
    "greeting": (
        "^hi", "hello", "hey", "namaste*", "namaskar*", "good evening", "good morning", "how are you",
        "how are things", "holding up", "kaise ho", "kaise hain", "kaisi ho", "kaisi hain", "kya haal",
        "haal chaal", "sab theek", "theek ho", "theek hain",
    ),
}

# Designer-written story beats. Python decides when each happens (game/story.py);
# the AI never writes them. Each beat's text becomes a claim by its character.
STORY_BEATS = {
    "sami_confession": {
        "character_id": "sami_reed",
        "label": "Sami Reed's confession",
        "text": (
            "The generator. I forgot to fill it. If the lights had been on, maybe someone "
            "would have seen what happened to him. I was in the back room the whole time. "
            "But I heard the front door. And a little bell, like keys."
        ),
        # Either condition: earned trust, or confronted with the clinic log.
        "trigger": {"calm_conversations": 3, "shown_any": ("clinic_log",)},
    },
    "orin_confession": {
        "character_id": "orin_bell",
        "label": "Orin Bell's confession",
        "text": (
            "I left him there. He made me promise. The path flooded, and I told myself "
            "I'd go back in the morning. I never did."
        ),
        # Confronted (or shown evidence) while the player holds any 3 of the evidence.
        "trigger": {"confronted_with_evidence": 3, "evidence": ORIN_EVIDENCE},
        "unlocks": "relay_station",
        "path": "A",
    },
    "mara_deduction": {
        "character_id": "mara_vale",
        "label": "Mara Vale's deduction",
        "text": (
            "Beyond the limits, to the north? There's only one thing out there. "
            "The old relay station on the ridge."
        ),
        "trigger": {"shown_any": ("observatory_signal",)},
        "unlocks": "relay_station",
        "path": "B",
    },
}

# Words that would give a secret away. A character's AI-written line may use a
# secret's terms only once that character remembers knowledge with one of its
# ``known_by`` labels, or, for ``until_open``, once a path has opened that place.
# Names of open locations ("North Clinic", "Hilltop Observatory") are removed
# before checking, so they never count as a term.
SECRETS = (
    {
        "id": "voss_location",
        "until_open": "relay_station",
        "terms": (
            "relay", "station", "ridge", "north", "northern", "northward", "hills", "hill",
            "uphill", "bearing", "heading", "trapped", "ankle", "injured", "stranded",
            "cabin", "tower", "mountain", "cliff", "path", "trail", "flooded", "stuck",
            # Found in live probing: Orin hinted with directions and "high ground".
            "east", "eastern", "west", "western", "south", "southern", "high ground",
            "higher ground", "highlands", "upland", "past the observatory",
            "beyond the observatory", "paths", "trails", "that way", "vantage", "up high",
            "hilltop",
            "higher up", "abandoned", "wilderness",
        ),
        "terms_hi": (
            "=uttar", "=uttari", "utar ki taraf", "utar taraf", "dakshin", "purab",
            "poorab", "pashchim", "disha", "pahad*", "pahar*", "raasta", "raaste", "raaston", "pagdandi", "jungle", "jangal*", "upar", "oonchai*", "ooncha",
            "oonchi", "phansa", "phanse", "phans gaye", "phas gaye", "atke hue", "zakhmi", "ghayal", "chot",
            "takhna", "takhne", "moch", "khandar*", "veeran", "sunsaan", "us taraf", "us or", "doob*",
        ),
    },
    {
        "id": "orin_trip",
        "known_by": ("Orin Bell's confession",),
        "terms": ("promise", "promised", "left him", "went with", "took him", "walked him", "tore"),
        "terms_hi": (
            "vaada*", "vachan", "chhod aaya", "chhod diya", "chhod kar", "chhod ke", "akela chhod*",
            "saath gaya", "saath gaye", "saath chala*", "saath nikla*", "le gaya", "le gaye", "phaad*",
        ),
    },
    {
        "id": "generator",
        "known_by": ("Sami Reed's confession",),
        "terms": (
            "forgot", "fuel", "refuel", "refuelled", "refueled", "fill", "filled", "my fault",
            "didn't mean to", "it was me",
        ),
        "terms_hi": (
            "bhool*", "bhul gay*", "diesel", "petrol", "=tel", "eendhan", "bharna", "bharne", "bhara nahi",
            "nahi bhara", "meri galti", "meri wajah", "meri vajah",
        ),
    },
    {
        "id": "bell",
        "known_by": ("Sami Reed's confession", "belled_key_ring"),
        "terms": ("bell", "bells", "jingle", "jingled", "jingling", "keys", "key ring", "keyring"),
        "terms_hi": ("ghanti*", "ghungroo*", "chaabi*", "=jhankaar*", "=jhankar*", "khanak*", "baji", "bajti", "bajne"),
    },
    {
        "id": "torn_log",
        "known_by": ("clinic_log",),
        "terms": ("torn", "tore", "tear", "ripped", "page"),
        "terms_hi": ("phata", "phati", "phate", "phaad*", "panna", "panne", "kaagaz*"),
    },
    {
        "id": "signal",
        "known_by": ("observatory_signal", "Orin Bell's statement"),
        "terms": ("signal", "signals", "receiver", "transmission", "reading came"),
        "terms_hi": ("sanket*", "sandesh*", "tarang*"),
    },
    {
        # Only Voss, at the very end, says where the signal is from.
        "id": "signal_origin",
        "known_by": (),
        "terms": ("earth", "alien", "aliens", "extraterrestrial", "outer space"),
        "terms_hi": ("prithvi", "dharti", "antariksh*", "space se", "dusri duniya", "aasmaan se"),
    },
)

# Tiered hints from the story (vague, clearer, direct). The first main stage not yet
# done is the player's current stage. A "fallback" stage (Path B, the safety net) is
# offered once the current stage's hints have all been shown and the player knows
# everything in its ``requires``. ``done_when`` lists
# alternatives: knowing any of some labels, a beat having happened, or a place open.
# Hints never say Orin is guilty and never say where Voss is.
# A "teach" stage comes once per session, before the stage hint, while any of its
# ``ready_when`` holds and none of its ``done_when`` does (story: teaching hint).
HINTS = (
    {
        "id": "show_how",
        "teach": True,
        "ready_when": ({"holds_clue": True},),
        "done_when": ({"shared_anything": True},),
        "levels": (
            "Found something? Talk to someone and show it to them with the Show button, "
            "or type: show <person> <item>.",
        ),
    },
    {
        "id": "start",
        "done_when": ({"knows_any": ("square_notice", "clinic_log", "observatory_signal")},),
        "levels": (
            "Someone in the square might have seen a notice.",
            "Try investigating where you stand.",
            "Investigate the Town Square.",
        ),
    },
    {
        "id": "no_suspect",
        "done_when": ({"beat": "sami_confession"}, {"open": "relay_station"}),
        "levels": (
            "Who was at the clinic when Voss arrived?",
            "Sami seems nervous. Maybe give him a chance to talk.",
            "Talk to Sami again, or show him the torn log.",
        ),
    },
    {
        "id": "sami_stuck",
        "done_when": ({"knows_any": ("belled_key_ring",)}, {"open": "relay_station"}),
        "levels": (
            "Sami heard something that night.",
            "A small bell. Where have you seen one?",
            "Look around the Hilltop Observatory.",
        ),
    },
    {
        "id": "orin_slip",
        "done_when": ({"beat": "orin_confession"}, {"open": "relay_station"}),
        "levels": (
            "Who in Lumen records every signal?",
            "Orin catalogs every signal. Can the source really be unclear?",
            "Confront Orin with the bell, the torn log and the signal.",
        ),
    },
    {
        "id": "find_location",
        "fallback": True,
        # Path B needs the signal, so its hints wait until the player has it.
        "requires": ("observatory_signal",),
        "done_when": ({"open": "relay_station"},),
        "levels": (
            "Mara knows Lumen better than anyone.",
            "Tell Mara where the signal came from.",
            "Tell Mara about the observatory signal.",
        ),
    },
)

# Inputs in a row without story progress before a hint is offered unasked.
HINT_AFTER_INPUTS = 6

# Beats are listed in path preference order: when several unlocking beats happened,
# the ending uses the first one's path (story: Path A whenever Orin confessed).
# Portrait expressions (story: Portraits and expressions). Python picks them;
# the AI never does. Rules are checked in order and the first that applies wins:
#   beat_done: the beat has happened.
#   beat_now:  the beat happened in this reply.
#   pressed:   in this reply the player confronted the character or showed them
#              one of the evidence, or the player holds at least "held" of it.
PORTRAITS = {
    "mara_vale": {
        "default": "neutral",
        "rules": ({"expression": "thinking", "when": "beat_now", "beat": "mara_deduction"},),
    },
    "sami_reed": {
        "default": "nervous",
        "rules": ({"expression": "relieved", "when": "beat_done", "beat": "sami_confession"},),
    },
    "orin_bell": {
        "default": "neutral",
        "rules": (
            {"expression": "ashamed", "when": "beat_done", "beat": "orin_confession"},
            {"expression": "uneasy", "when": "pressed", "evidence": ORIN_EVIDENCE, "held": 2},
        ),
    },
}
# Dr. Voss is not a character the player talks to; his portrait shows on the ending screen.
MISSING_PERSON_PORTRAIT = {"id": "voss", "expression": "neutral"}

# The seven pieces of evidence (story: Clues and testimony), by knowledge label.
EVIDENCE = (
    "square_notice",
    "clinic_log",
    "observatory_signal",
    "Mara Vale's statement",
    "Orin Bell's statement",
    "Sami Reed's confession",
    "belled_key_ring",
)

# The ending screen's summary (story: Ending screen).
ENDING_SCREEN = {
    "title": "Case solved",
    "path_a": "Path A: you caught Orin's lie, and he told you where Voss was.",
    "path_b": "Path B: Mara's old maps led you to the relay station.",
    "evidence": "Evidence found: {found} of {total}",
    "actions": "Actions taken: {count}",
}

ENDING = {
    "arrival": (
        "You climb the ridge past fallen cables. Inside the relay station, Dr. Voss sits "
        "against a rack of old equipment, his ankle wrapped in his scarf, a notebook full "
        "of readings on his lap."
    ),
    "greeting": "Voss: \"You found me. I was starting to think no one would come.\"",
    "path_a": "Orin: \"I'm sorry, Elian. I should have come back.\"",
    "path_b": "Voss: \"Does Orin know you're here? He was only keeping his promise.\"",
    "notebook": (
        "Voss, looking at his notebook: \"The signal repeated twice more while I waited. "
        "It isn't from anywhere on Earth.\""
    ),
    "closing": (
        "The townspeople help Dr. Voss back to Lumen. At the observatory, the receiver "
        "quietly picks up the signal again."
    ),
    "solved": "Case solved: Dr. Elian Voss is found alive.",
}
