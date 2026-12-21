"""Hindi (Devanagari) -> Hinglish (Roman letters, the way people type Hindi).

Rule-based transliteration with schwa deletion, plus a dictionary of common
words so the output reads naturally ("hai", "mein", "nahi", "kya", "hum"...).
Latin words (English) pass through unchanged.
"""
from __future__ import annotations

import re
import unicodedata
from typing import List

from .models import Word

# ---------------------------------------------------------------- tables
CONS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "sh",
    "ष": "sh", "स": "s", "ह": "h", "ळ": "l",
    "क़": "q", "ख़": "kh", "ग़": "gh", "ज़": "z", "फ़": "f", "ड़": "d", "ढ़": "dh", "य़": "y",
}
NUKTA_FORMS = {"क": "क़", "ख": "ख़", "ग": "ग़", "ज": "ज़", "फ": "फ़", "ड": "ड़", "ढ": "ढ़", "य": "य़"}
VOWELS = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri",
          "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e"}
MATRAS = {"ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri",
          "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "e"}
VIRAMA, ANUSVARA, CHANDRA, VISARGA, NUKTA = "्", "ं", "ँ", "ः", "़"
PUNCT = {"।": ".", "॥": ".", "॰": "."}
DIGITS = {chr(0x0966 + i): str(i) for i in range(10)}

COMMON = {
    "है": "hai", "हैं": "hain", "में": "mein", "मैं": "main", "हम": "hum", "तुम": "tum",
    "नहीं": "nahi", "नही": "nahi", "क्या": "kya", "क्यों": "kyon", "क्यूं": "kyon", "क्यूँ": "kyon",
    "यह": "yeh", "ये": "yeh", "वह": "woh", "वो": "woh", "और": "aur", "कि": "ki", "की": "ki",
    "के": "ke", "का": "ka", "को": "ko", "से": "se", "पर": "par", "भी": "bhi", "तो": "toh",
    "ही": "hi", "था": "tha", "थी": "thi", "थे": "the", "हो": "ho", "हूँ": "hoon", "हूं": "hoon",
    "आप": "aap", "अब": "ab", "सब": "sab", "कुछ": "kuch", "बहुत": "bahut", "अच्छा": "achchha",
    "अच्छी": "achchhi", "अच्छे": "achchhe", "ठीक": "theek", "जी": "ji", "एक": "ek", "दो": "do",
    "लिए": "liye", "लिये": "liye", "गया": "gaya", "गयी": "gayi", "गई": "gayi", "गए": "gaye",
    "किया": "kiya", "दिया": "diya", "लिया": "liya", "रहा": "raha", "रहे": "rahe", "रही": "rahi",
    "कर": "kar", "कैसे": "kaise", "ऐसे": "aise", "जैसे": "jaise", "वाला": "wala", "वाले": "wale",
    "वाली": "wali", "चाहिए": "chahiye", "चाहिये": "chahiye", "मुझे": "mujhe", "हमें": "humein",
    "तुम्हें": "tumhe", "उन्हें": "unhe", "इन्हें": "inhe", "उनको": "unko", "इस": "is", "उस": "us",
    "इसे": "ise", "उसे": "use", "यहाँ": "yahan", "यहां": "yahan", "वहाँ": "wahan", "वहां": "wahan",
    "कहाँ": "kahan", "कहां": "kahan", "जब": "jab", "तब": "tab", "अगर": "agar", "लेकिन": "lekin",
    "मगर": "magar", "क्योंकि": "kyonki", "दोस्तों": "doston", "दोस्तो": "dosto", "नमस्ते": "namaste",
    "नमस्कार": "namaskar", "धन्यवाद": "dhanyavaad", "शुक्रिया": "shukriya", "आज": "aaj", "कल": "kal",
    "मेरा": "mera", "मेरी": "meri", "मेरे": "mere", "तेरा": "tera", "तेरी": "teri", "तेरे": "tere",
    "आपका": "aapka", "आपकी": "aapki", "आपके": "aapke", "हमारा": "hamara", "हमारी": "hamari",
    "हमारे": "hamare", "ज़्यादा": "zyada", "ज्यादा": "zyada", "सिर्फ": "sirf", "सिर्फ़": "sirf",
    "बस": "bas", "फिर": "phir", "अपना": "apna", "अपनी": "apni", "अपने": "apne", "वीडियो": "video",
    "चैनल": "channel", "सब्सक्राइब": "subscribe", "लाइक": "like", "शेयर": "share", "कमेंट": "comment",
    "मोबाइल": "mobile", "फोन": "phone", "फ़ोन": "phone", "ऐप": "app", "इंटरनेट": "internet",
    "मम्मी": "Mummy", "पापा": "Papa", "दादी": "Dadi", "दादा": "Dada", "नानी": "Nani", "नाना": "Nana",
    "चाचा": "Chacha", "चाची": "Chachi", "भैया": "Bhaiya", "दीदी": "Didi", "माँ": "Maa", "मां": "Maa",
    "लड्डू": "laddoo", "गायब": "gayab", "ग़ायब": "gayab", "खत्म": "khatam", "ख़त्म": "khatam",
    "मन": "mann", "मैंने": "maine", "हमने": "humne", "हमसे": "humse", "हमको": "humko",
    "मज़ा": "mazaa", "मजा": "mazaa", "कीजिए": "kijiye", "कीजिये": "kijiye", "दीजिए": "dijiye",
    "दीजिये": "dijiye", "लीजिए": "lijiye", "पीजिए": "pijiye", "ऊपर": "upar", "जाएगा": "jayega",
    "जाएगी": "jayegi", "जाएंगे": "jayenge", "जाए": "jaye", "आएगा": "aayega", "आएगी": "aayegi",
    "आएंगे": "aayenge", "दिखाएंगे": "dikhayenge", "बताएंगे": "batayenge", "सिखाएंगे": "sikhayenge",
    "तरफ": "taraf", "तरफ़": "taraf", "साफ": "saaf", "साफ़": "saaf", "हुए": "hue", "हुई": "hui",
    "बहन": "behen", "बहनें": "behnein", "चाय": "chai", "कई": "kai", "ज़्यादातर": "zyadatar", "ज्यादातर": "zyadatar", "ढाई": "dhaai", "लाख": "lakh",
    "वालों": "walon", "वालो": "walo",
    # common misspellings the speech engine makes (nukta / matra missing)
    "एसा": "aisa", "एसी": "aisi", "एसे": "aise", "चीज": "cheez", "चीजें": "cheezein", "चीज़": "cheez",
    "चीज़ें": "cheezein", "जरूरत": "zaroorat", "ज़रूरत": "zaroorat", "जरुरत": "zaroorat", "बाजार": "bazaar",
    "बाज़ार": "bazaar", "आवाज": "awaaz", "आवाज़": "awaaz", "तेज": "tez", "तेज़": "tez", "रोज": "roz",
    "रोज़": "roz", "जिंदगी": "zindagi", "नजर": "nazar", "नज़र": "nazar", "हजार": "hazaar", "हज़ार": "hazaar",
    "इंतजार": "intezaar", "इंतज़ार": "intezaar", "खुद": "khud", "ख़ुद": "khud", "महंगी": "mehngi",
    "महँगी": "mehngi", "महंगा": "mehnga", "महँगा": "mehnga", "महंगे": "mehnge", "महँगे": "mehnge",
    "वजे": "wajah", "वजह": "wajah", "वजहें": "wajahein", "हमारे": "hamare", "इन्हीं": "inhi", "उन्हीं": "unhi", "छह": "chhah", "दबाइए": "dabaaiye",
    "हां": "haan", "दोनों": "dono", "दोनो": "dono", "हाँ": "haan", "ना": "na", "न": "na", "मत": "mat", "बात": "baat", "लोग": "log",
    "लोगों": "logon", "समय": "samay", "साथ": "saath", "बाद": "baad", "पहले": "pehle", "यानी": "yaani",
    "होता": "hota", "होती": "hoti", "होते": "hote", "होगा": "hoga", "होगी": "hogi", "होंगे": "honge",
    "करना": "karna", "करते": "karte", "करती": "karti", "करता": "karta", "करें": "karein",
    "करेंगे": "karenge", "देखो": "dekho", "देखिए": "dekhiye", "सकते": "sakte", "सकता": "sakta",
    "सकती": "sakti", "जाता": "jaata", "जाती": "jaati", "जाते": "jaate", "जाना": "jaana",
    "आना": "aana", "उसका": "uska", "उसकी": "uski", "उसके": "uske", "इसका": "iska", "इसकी": "iski",
    "इसके": "iske", "वाह": "waah", "भाई": "bhai", "यार": "yaar", "ज़रूर": "zaroor", "जरूर": "zaroor",
}

_DEVA = re.compile(r"[\u0900-\u097F]")


def has_devanagari(s: str) -> bool:
    return bool(_DEVA.search(s))


# ---------------------------------------------------------------- core
def _units(word: str):
    """Split a Devanagari word into [consonant-cluster, vowel, inherent?, nasal] units."""
    units = []
    open_cluster = False
    for ch in word:
        if ch == NUKTA and units and units[-1]["c_raw"]:
            base = units[-1]["c_raw"][-1]
            if base in NUKTA_FORMS:
                nf = NUKTA_FORMS[base]
                units[-1]["c"] = units[-1]["c"][: -len(CONS[base])] + CONS[nf]
            continue
        if ch in CONS:
            if open_cluster and units:
                units[-1]["c"] += CONS[ch]
                units[-1]["c_raw"] += ch
                units[-1]["v"], units[-1]["inh"] = "a", True
            else:
                units.append({"c": CONS[ch], "c_raw": ch, "v": "a", "inh": True, "n": "", "indep": False})
            open_cluster = False
        elif ch == VIRAMA and units:
            units[-1]["v"], units[-1]["inh"] = "", False
            open_cluster = True
        elif ch in MATRAS and units:
            units[-1]["v"], units[-1]["inh"] = MATRAS[ch], False
            open_cluster = False
        elif ch in VOWELS:
            units.append({"c": "", "c_raw": "", "v": VOWELS[ch], "inh": False, "n": "", "indep": True})
            open_cluster = False
        elif ch in (ANUSVARA, CHANDRA) and units:
            units[-1]["n"] = "n"
        elif ch == VISARGA and units:
            units[-1]["n"] += "h"
        else:
            units.append({"c": "", "c_raw": "", "v": "", "inh": False, "n": "", "indep": False, "lit": ch})
            open_cluster = False
    return units


def _schwa_delete(units):
    n = len(units)
    if n > 1 and units[-1]["inh"]:
        units[-1]["v"] = ""
    # right-to-left: delete inherent 'a' in VC_CV context (not in the first syllable)
    for i in range(n - 2, 0, -1):
        u = units[i]
        if not u["inh"] or u["n"]:
            continue
        prev, nxt = units[i - 1], units[i + 1]
        if prev["n"]:          # after a nasal syllable the 'a' is usually spoken: zindagi, kampani
            continue
        if prev["v"] and nxt["c"] and nxt["v"]:
            u["v"] = ""


def translit_word(word: str) -> str:
    if not has_devanagari(word):
        return word
    if "-" in word.strip("-"):                       # छोटे-छोटे -> chhote-chhote
        return "-".join(translit_word(p) for p in word.split("-"))
    w = unicodedata.normalize("NFC", word)
    hit = COMMON.get(w) or COMMON.get(w.replace("ँ", "ं")) or COMMON.get(w.replace("ं", "ँ"))
    if hit:
        return hit
    from .english_words import english_for
    en = english_for(w)
    if en:
        return en                      # English word spoken in Hindi speech -> real English spelling
    return raw_translit(w)


_SUFFIX_UNITS = {("y",), ("n",), ("t",), ("g",)}


def _verb_suffix_after(units, i, last) -> bool:
    """True if what follows unit i is a verb ending (-ye, -yenge, -na, -ne, -te, -ta...)."""
    rest = units[i + 1:last + 1]
    if not rest:
        return False
    first = rest[0]
    if first["indep"] or first["c"] == "y":
        return True
    if len(rest) == 1 and first["c"] in ("n", "t") and first["v"] in ("aa", "a", "e", "ee", "i"):
        return True
    return False


def raw_translit(word: str) -> str:
    """Letter-by-letter Hinglish, without dictionary lookups."""
    w = unicodedata.normalize("NFC", word)
    units = _units(w)
    _schwa_delete(units)
    out = []
    n = len(units)
    last = max((k for k, u in enumerate(units) if "lit" not in u), default=n - 1)
    for i, u in enumerate(units):
        if "lit" in u:
            ch = u["lit"]
            out.append(PUNCT.get(ch, DIGITS.get(ch, ch)))
            continue
        v = u["v"]
        c = u["c"]
        nxt = units[i + 1] if i + 1 <= last else None
        if v == "aa":
            if i == last and (i > 0 or not u["indep"]):
                v = "a"                                  # था tha, या ya, दोबारा dobaara
            elif i > 0 and nxt is not None and _verb_suffix_after(units, i, last):
                v = "a"                                  # बनाए banaye, बनाना banana, बनाते banate
        elif v == "ee" and i == last:
            v = "i"                                      # नहीं nahi, पूरी poori
        elif v == "oo" and i == last:
            v = "u"
        elif v == "a" and nxt is not None and nxt["c"] == "h" and not nxt["v"] and i == 0 and c \
                and i + 1 < last:
            v = "e"                                      # कहते kehte, पहली pehli, रहना rehna
        if u["indep"] and i > 0 and units[i - 1].get("v"):
            prev_v = units[i - 1]["v"]
            if u["v"] == "e":
                v = "e" if prev_v in ("u", "oo", "o") else "ye"   # गए gaye, चलिए chaliye, हुए hue
            elif u["v"] == "ee":
                v = "yi" if prev_v in ("a", "aa") else "i"     # नई nayi, दाईं daayin
            elif u["v"] == "i":
                v = "i"                                         # बताइए bataiye
        if c.startswith("ph") and i > 0:
            c = "f" + c[2:]                              # तरफ taraf, काफी kaafi (initial फ stays ph: phir)
        if c.startswith("v"):
            c = ("v" if v in ("i", "ee") else "w") + c[1:]   # सवाल sawaal, वाली wali, विचार vichar
        if len(c) > 1 and c.endswith("v") and v not in ("i", "ee"):
            c = c[:-1] + "w"                             # स्वाद swaad, क्वालिटी
        nasal = u["n"]
        if i == n - 1 and v == "e" and nasal == "n":
            v = "ei"                        # करें -> karein, बातें -> baatein
        if nasal.startswith("n") and i + 1 < n and units[i + 1]["c"][:1] in ("p", "b", "m"):
            nasal = "m" + nasal[1:]
        out.append(c + v + nasal)
    s = "".join(out)
    s = s.replace("jny", "gy").replace("jn", "gy") if "ज्ञ" in w else s
    return s


def to_hinglish(text: str) -> str:
    """Transliterate a whole string, keeping spacing and punctuation."""
    parts = re.split(r"(\s+)", text)
    out = []
    for p in parts:
        if not p or p.isspace():
            out.append(p)
            continue
        m = re.match(r"^([^\w\u0900-\u0963\u0966-\u097F]*)(.*?)([^\w\u0900-\u0963\u0966-\u097F]*)$", p)
        lead, core, trail = m.groups() if m else ("", p, "")
        core_t = translit_word(core)
        trail = "".join(PUNCT.get(c, c) for c in trail)
        out.append(lead + core_t + trail)
    return "".join(out)


def words_to_hinglish(words: List[Word]) -> List[Word]:
    """Transliterate timed words; capitalise sentence starts."""
    out = []
    cap = True
    for w in words:
        t = to_hinglish(w.text)
        core = t.strip()
        if cap and core and core[0].isalpha() and core.islower():
            idx = t.index(core[0])
            t = t[:idx] + core[0].upper() + t[idx + 1:]
        if core:
            cap = core.endswith((".", "?", "!"))
        out.append(Word(t, w.start, w.end, w.prob))
    return out


def _map_words(text: str, fn) -> str:
    parts = re.split(r"(\s+)", text)
    out = []
    for p in parts:
        if not p or p.isspace():
            out.append(p)
            continue
        m = re.match(r"^([^\w\u0900-\u097F]*)(.*?)([^\w\u0900-\u097F]*)$", p)
        lead, core, trail = m.groups() if m else ("", p, "")
        out.append(lead + fn(core) + trail)
    return "".join(out)


def english_in_hindi(text: str) -> str:
    """Hindi stays in Devanagari, English words become proper English (वीडियो -> video)."""
    from .english_words import english_for

    def fix(core):
        if not has_devanagari(core):
            return core
        w = unicodedata.normalize("NFC", core)
        return english_for(w) or core
    return _map_words(text, fix)


def words_english_in_hindi(words: List[Word]) -> List[Word]:
    return [Word(english_in_hindi(w.text), w.start, w.end, w.prob) for w in words]


def hinglish_text(text: str) -> str:
    """Transliterate a multi-line script, capitalising the start of each sentence/line."""
    out_lines = []
    for line in text.splitlines():
        ws = [Word((" " if i else "") + t, 0, 0) for i, t in enumerate(line.split())]
        out_lines.append("".join(w.text for w in words_to_hinglish(ws)))
    return "\n".join(out_lines)


def phonetic_key(tok: str) -> str:
    """Loose spelling-independent key, used to match Hinglish/Hindi/English scripts."""
    if has_devanagari(tok):
        w = unicodedata.normalize("NFC", tok)
        t = COMMON.get(w) or raw_translit(w)
    else:
        t = tok
    t = unicodedata.normalize("NFKD", t.lower())
    t = "".join(c for c in t if c.isalnum())
    for a, b in (("aa", "a"), ("ee", "i"), ("oo", "u"), ("w", "v"), ("z", "j"), ("q", "k"),
                 ("ph", "f"), ("kh", "k"), ("gh", "g"), ("chh", "ch"), ("th", "t"), ("dh", "d"),
                 ("bh", "b"), ("sh", "s"), ("ai", "e"), ("ei", "e"), ("au", "o"), ("y", "i")):
        t = t.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", t)


# Prompt that makes Whisper write Hindi in Devanagari but keep English words in English
MIXED_PROMPT = ("नमस्ते दोस्तों, आज हम सीखेंगे कि video से subtitles कैसे बनाते हैं। "
                "ये process बहुत easy है, बस app open करो और Generate button पर click करो।")
