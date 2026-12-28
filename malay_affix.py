"""Rule-based Malay affix stripping for the BIM sign lookup.

Used only as a fallback: when a spoken word has no sign of its own, the word
is reduced to its root and, if the root has a sign, that sign is played
instead of fingerspelling the whole word.

    makanan    -> makan      (suffix -an)
    berjumpa   -> jumpa      (prefix ber-)
    menolong   -> tolong     (prefix meN-, t dropped after men-)
    memahami   -> faham      (prefix meN-, f dropped after mem-, suffix -i)
    kegembiraan-> gembira    (circumfix ke-...-an)
    rumahnya   -> rumah      (particle -nya)

A root is accepted only if it is a single-word key in the sign dictionary,
so the rules can never invent a sign. Words that are already in the
dictionary, or are part of a dictionary phrase, are never changed.
"""

# Particles and clitics, removed first: -lah, -kah, -nya, ...
PARTICLES = ("lah", "kah", "tah", "pun", "nya", "ku", "mu")

# Derivational suffixes
SUFFIXES = ("kan", "an", "i")

# Prefixes, with the letters that can be restored at the start of the root.
# meN-/peN- drop the root's first consonant: menulis = men + (t)ulis,
# menyapu = meny + (s)apu, mengira = meng + (k)ira, memukul = mem + (p)ukul.
PREFIXES = (
    ("menge", ("",)),
    ("penge", ("",)),
    ("meny", ("s",)),
    ("peny", ("s",)),
    ("meng", ("", "k")),
    ("peng", ("", "k")),
    ("mem", ("", "p", "f")),
    ("pem", ("", "p", "f")),
    ("men", ("", "t")),
    ("pen", ("", "t")),
    ("me", ("",)),
    ("pe", ("",)),
    ("ber", ("",)),
    ("ter", ("",)),
    ("per", ("",)),
    ("di", ("",)),
    ("ke", ("",)),
    ("se", ("",)),
)

# Words whose root would give the wrong sign
DO_NOT_STEM = {
    "berapa",  # "how many", not APA ("what")
    "perawakan",  # "appearance", not AWAK
    "sedan",  # the car, not DAN
}

# Common words mapped straight to a synonym that has a sign
SYNONYMS = {
    "mengapa": "kenapa",  # both mean "why"
}

MIN_ROOT_LEN = 3


def _candidates(word):
    """All forms reachable by removing a particle, a suffix and up to two prefixes."""
    forms = {word}
    for p in PARTICLES:
        if word.endswith(p) and len(word) - len(p) >= MIN_ROOT_LEN:
            forms.add(word[: -len(p)])
    for f in list(forms):
        for s in SUFFIXES:
            if f.endswith(s) and len(f) - len(s) >= MIN_ROOT_LEN:
                forms.add(f[: -len(s)])
    for _ in range(2):  # e.g. mem+per+..., di+per+...
        for f in list(forms):
            for prefix, restores in PREFIXES:
                if f.startswith(prefix) and len(f) - len(prefix) >= 2:
                    rest = f[len(prefix):]
                    for r in restores:
                        forms.add(r + rest)
    return forms


def find_root(word, vocab):
    """Return the root of word if that root is in vocab, else None."""
    if word in vocab:
        return word
    if word in DO_NOT_STEM:
        return None
    if word in SYNONYMS:
        return SYNONYMS[word] if SYNONYMS[word] in vocab else None
    if len(word) < MIN_ROOT_LEN + 1:
        return None
    best = None
    for c in _candidates(word):
        if c != word and len(c) >= MIN_ROOT_LEN and c in vocab:
            # prefer the least-stripped root
            if best is None or len(c) > len(best):
                best = c
    return best


def replace_with_roots(text, bim_map):
    """Replace words that have no sign with their root, if the root has a sign.

    text must already be cleaned (lower case, single spaces).
    Returns (new_text, replaced) where replaced is a list of
    (start, end, original_word) character spans in new_text.
    """
    single_word_signs = {k for k in bim_map if " " not in k}
    dictionary_words = {w for k in bim_map for w in k.split()}

    out, replaced, pos = [], [], 0
    for token in text.split(" "):
        new = token
        if token and token not in dictionary_words:
            if "-" in token:
                # reduplication such as bermaaf-maafan: stem each part
                parts = token.split("-")
                roots = [
                    p if p in dictionary_words else (find_root(p, single_word_signs) or p)
                    for p in parts
                ]
                new = "-".join(roots)
            else:
                new = find_root(token, single_word_signs) or token
        if new != token:
            replaced.append((pos, pos + len(new), token))
        out.append(new)
        pos += len(new) + 1
    return " ".join(out), replaced
