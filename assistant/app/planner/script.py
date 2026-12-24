"""Script fixes for transcripts and search queries."""
import re
import unicodedata

# Speech-to-text sometimes writes Hindi in Bengali, Gurmukhi or Gujarati letters. Both blocks
# mirror Devanagari, so most letters map by a fixed offset.
SPECIAL = {"ੰ": "ं", "ੱ": "", "ੲ": "इ", "ੳ": "उ", "ੵ": "य", "ৎ": "त्", "য়": "य", "য়": "य"}


def to_devanagari(text):
    out = []
    for ch in text:
        code = ord(ch)
        if ch in SPECIAL:
            out.append(SPECIAL[ch])
        elif 0x0980 <= code <= 0x09FF:  # Bengali
            out.append(chr(code - 0x80))
        elif 0x0A00 <= code <= 0x0A7F:
            out.append(chr(code - 0x100))
        elif 0x0A80 <= code <= 0x0AFF:
            out.append(chr(code - 0x180))
        else:
            out.append(ch)
    # NFC writes letters like ड़ as ड + nukta, the form Hindi transcripts use.
    return unicodedata.normalize("NFC", "".join(out))


CONSONANTS = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह",
                      "k kh g gh n ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h".split()))
CONSONANTS.update({"क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "d", "ढ़": "dh", "फ़": "f", "य़": "y",
                   "क़": "q", "ख़": "kh", "ग़": "g", "ज़": "z", "ड़": "d", "ढ़": "dh",
                   "फ़": "f", "य़": "y"})
SIGNS = dict(zip("ािीुूृेैोौ", "a i i u u ri e ai o au".split()))
VOWELS = dict(zip("अआइईउऊऋएऐओऔ", "a a i i u u ri e ai o au".split()))
NASAL = {"ं": "n", "ँ": "n", "ः": "h"}


def _word(word):
    """Romanise one Devanagari word with Hindi schwa deletion."""
    units = []  # [roman consonant or None, vowel or "a" (inherent) or ""]
    i = 0
    while i < len(word):
        ch = word[i]
        pair = word[i:i + 2]
        if pair in CONSONANTS and len(pair) == 2:
            ch, i = pair, i + 2
        else:
            i += 1
        if ch in CONSONANTS:
            vowel = "ə"  # inherent vowel, may be silent
            if i < len(word) and word[i] == "़":  # nukta
                ch = {"ड": "ड़", "ढ": "ढ़", "क": "क़", "ख": "ख़", "ग": "ग़", "ज": "ज़", "फ": "फ़"}.get(ch, ch)
                i += 1
            if i < len(word) and word[i] in SIGNS:
                vowel, i = SIGNS[word[i]], i + 1
            elif i < len(word) and word[i] == "्":  # virama
                vowel, i = "", i + 1
            units.append([CONSONANTS[ch], vowel])
        elif ch in VOWELS:
            units.append([None, VOWELS[ch]])
        elif ch in NASAL and units:
            units[-1][1] = units[-1][1].replace("ə", "a") + NASAL[ch]
        else:
            units.append([None, ch])
    # Final inherent vowel is silent, and so is one between V-C and C-V.
    if len(units) > 1 and units[-1][0] and units[-1][1] == "ə":
        units[-1][1] = ""
    for k in range(len(units) - 2, 0, -1):
        prev, cur, nxt = units[k - 1], units[k], units[k + 1]
        if cur[0] and cur[1] == "ə" and prev[1] and nxt[0] and nxt[1]:
            cur[1] = ""
    return "".join((c or "") + v for c, v in units).replace("ə", "a")


def to_roman(text):
    """“तड़बन तड़प के मारने” becomes “tadban tadap ke marne”. Latin text is left alone."""
    return re.sub(r"[ऀ-ॿ]+", lambda m: _word(m[0]), text)
