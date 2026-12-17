"""Reading Hinglish: Hindi typed in English letters, where every word has many spellings.

``fold`` brings common spellings of a word together (chaabi, chabi, chaabhi), so the
word lists in game/content.py need one entry each. Used for the safety checks on
AI lines and for reading what the player typed; never to change any text.
"""

import re
import unicodedata
from functools import lru_cache

# Small words no English sentence uses. ("the", "main", "log", "par" are both.)
_HINDI_WORDS = frozenset(
    "hai hain hoon hun tha thi nahi nahin nhi mein kya kyun kyon aap aapko aapne mujhe maine mera "
    "meri mere aur lekin ke ki ka ko se woh wo yeh ye raha rahi rahe kuch kuchh bhi toh koi unhe "
    "unka unki unke uska uski uske usne unhone kahan kab kaun abhi phir gaya gayi gaye "
    "karo karna karta karti pata baat tumhe tumne".split()
)
# What a man or a woman says of themselves: "main dekh raha hoon" / "rahi hoon".
_MAN = r"(?:raha|gaya|chuka|\w+[^\W\d_]ta) (?:hoon|hun|tha)|\w{2,}(?:unga|oonga)"
_WOMAN = r"(?:rahi|gayi|chuki|\w+[^\W\d_]ti) (?:hoon|hun|thi)|\w{2,}(?:ungi|oongi)"
_FIRST_PERSON = {"male": re.compile(rf"\bmain\b(?:(?! woh | wo | unhe ).){{0,60}}?\b(?:{_WOMAN})\b"),
                 "female": re.compile(rf"\bmain\b(?:(?! woh | wo | unhe ).){{0,60}}?\b(?:{_MAN})\b")}


def words(text: str) -> list[str]:
    return re.sub(r"[^a-z0-9 ]+", " ", text.lower().replace("’", "'").replace("'", "")).split()


@lru_cache(maxsize=4096)
def _fold_word(word: str) -> str:
    for pair, one in (("chh", "ch"), ("ph", "f"), ("sh", "s"), ("w", "v"), ("z", "j"), ("q", "k"),
                      ("aa", "a"), ("ee", "i"), ("oo", "u")):
        word = word.replace(pair, one)
    word = re.sub(r"([bdgjkt])h", r"\1", word)
    word = re.sub(r"(.)\1+", r"\1", word)
    # The nasal at the end is written or left out: nahin, nahi.
    return word[:-1] if len(word) >= 4 and re.search(r"[aeiou]n$", word) else word


@lru_cache(maxsize=256)
def fold(text: str) -> str:
    return " ".join(_fold_word(word) for word in words(text))


def has_term(text: str, term: str) -> bool:
    """Whether the text has the word or phrase, in any common spelling.

    A final * also allows longer forms. A leading = asks for exactly this spelling,
    for words that would otherwise fold into a common one: uttar (north), utar (get down).
    A leading ^ allows it only as the first word: "Hi", but not "aap hi".
    """
    phrase = term.strip("^=*")
    if term.startswith("="):
        text, phrase = " ".join(words(text)), " ".join(words(phrase))
    else:
        text, phrase = fold(text), fold(phrase)
    end = "" if term.endswith("*") else r"(?![a-z0-9])"
    start = "^" if term.startswith("^") else r"(?<![a-z0-9])"
    return re.search(rf"{start}{re.escape(phrase)}{end}", text) is not None


def looks_hinglish(text: str) -> bool:
    """At least two different small Hindi words: never true of an English sentence."""
    return len(_HINDI_WORDS.intersection(words(text))) >= 2


# Typed commands: "clinic mat jao", "Sami se baat nahi karni". "mat" is an English word
# too, so it counts only beside a Hindi verb.
_VERB = (r"(?:ja|jan|jao|jana|jaiye|chalo|chalna|kar|karo|karna|karni|karen|dekho|dekna|bat|batao|batana|"
         r"bolo|bolna|puco|pucna|dikao|dikana|dundo|dundna|jancho|milo|milna)")
_NOT = re.compile(rf"\bmat {_VERB}\b|\b{_VERB} mat\b|\bnahi\b(?=.*\b{_VERB}\b)|\b{_VERB}\b.*\bnahi\b")


def has_negated_request(clause: str) -> bool:
    """Whether a typed Hinglish request says not to do something."""
    return _NOT.search(fold(clause)) is not None


def uses_other_letters(text: str) -> bool:
    """Letters of another script (Devanagari, say), which no word list here can check."""
    return any(char.isalpha() and not unicodedata.name(char, "").startswith("LATIN") for char in text)


def language_fault(line: str, gender: str) -> str | None:
    """Why a line isn't Hinglish this character could say, or None. Quality, not safety."""
    if len(words(line)) >= 4 and not looks_hinglish(line):
        return "not in Hinglish"
    for clause in re.split(r"[.,;!?…]+", line):
        if _FIRST_PERSON[gender].search(" ".join(words(clause))):
            return "wrong verb form for the speaker"
    return None
