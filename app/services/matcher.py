"""Small, dependency-free text matcher used for diseases, medicines and symptoms.

Knowledge (names + aliases) lives in CSV files; this module only does the matching.
Matching is deliberately conservative:
  * exact match on normalized word n-grams (ignores case, punctuation, hyphens, spacing,
    so "COVID-19", "covid 19" and "covid19" are the same thing);
  * fuzzy match only for long ASCII words (>= 6 letters), same first letter, same digits,
    high similarity, and never for aliases that end in a single letter (e.g. "hepatitis b").
"""
import re
import difflib

_ASCII_PUNCT = re.compile(r"[!\"#$%&()*+,./:;<=>?@\[\]\\^`{|}~\u0964\u2018\u2019\u201c\u201d]")
_DASHES = re.compile(r"[\-\u2010-\u2015_/]+")
MIN_FUZZY_LEN = 6
FUZZY_CUTOFF = 0.86
_NEGATORS = {"no", "not", "without", "dont", "never", "cant", "cannot"}
_FILLERS = {"any", "a", "the", "much", "have", "has", "had", "having", "got", "an"}


def normalize(text):
    """Lowercase, remove punctuation/hyphens, collapse spaces. Keeps Kannada/Hindi letters intact."""
    t = str(text or "").lower().replace("'", "")
    t = _DASHES.sub(" ", t)
    t = _ASCII_PUNCT.sub(" ", t)
    return re.sub(r"\s+", " ", t).strip()


def is_negated(tokens, start):
    """True if the n-gram beginning at tokens[start] is preceded by a negator (e.g. 'no', 'dont have')."""
    i = start - 1
    while i >= 0 and tokens[i] in _FILLERS:
        i -= 1
    return i >= 0 and tokens[i] in _NEGATORS


class AliasIndex:
    """entries: iterable of (alias, canonical_name)."""

    def __init__(self, entries):
        self.exact = {}      # squashed ascii alias -> (canonical, alias)
        self.nonascii = []   # (normalized alias with spaces, canonical) for Kannada/Hindi etc.
        self.max_words = 1
        self._no_fuzzy = set()
        for alias, canonical in entries:
            n = normalize(alias)
            if not n:
                continue
            if not n.isascii():
                self.nonascii.append((n, canonical))
                continue
            key = n.replace(" ", "")
            self.exact.setdefault(key, (canonical, n))
            self.max_words = max(self.max_words, len(n.split()))
            if len(n.split()[-1]) == 1:      # "hepatitis b": one-letter difference is meaningful
                self._no_fuzzy.add(key)
        self.nonascii.sort(key=lambda x: -len(x[0]))
        self._fuzzy_keys = [k for k in self.exact if len(k) >= MIN_FUZZY_LEN and k not in self._no_fuzzy]

    @staticmethod
    def _words_similar(words, alias):
        """A two-word fuzzy match must be close word by word ("head paid" is not "head pain")."""
        parts = alias.split()
        if words[0] in ("had", "has", "have", "hard", "here", "her"):      # "had pain" is not "head pain"
            return False
        if len(words) == 1 or len(parts) != len(words):
            return True
        return all(difflib.SequenceMatcher(None, w, a).ratio() >= 0.8 for w, a in zip(words, parts))

    def _fuzzy(self, gram):
        if len(gram) < MIN_FUZZY_LEN or not gram.isascii():
            return None
        for key in self._fuzzy_keys:                      # one swapped pair of neighbouring letters: "typhiod" -> "typhoid"
            if len(key) == len(gram) and key != gram and key[0] == gram[0]:
                diff = [i for i in range(len(key)) if key[i] != gram[i]]
                if len(diff) == 2 and diff[1] == diff[0] + 1 and key[diff[0]] == gram[diff[1]] and key[diff[1]] == gram[diff[0]]:
                    return key
        for key in difflib.get_close_matches(gram, self._fuzzy_keys, n=3, cutoff=FUZZY_CUTOFF):
            if key[0] == gram[0] and abs(len(key) - len(gram)) <= 2 \
                    and re.sub(r"\D", "", key) == re.sub(r"\D", "", gram):
                return key
        return None

    def find(self, text, skip_negated=False):
        """Return hits sorted best-first: [{'canonical','alias','matched','method','pos'}]."""
        t = normalize(text)
        tokens = t.split()
        hits = {}

        def add(canonical, alias, matched, method, pos):
            rank = (method == "exact", len(alias))
            old = hits.get(canonical)
            if old is None or rank > old["rank"]:
                hits[canonical] = {"canonical": canonical, "alias": alias, "matched": matched,
                                   "method": method, "pos": pos, "rank": rank}

        for alias, canonical in self.nonascii:       # Kannada/Hindi: substring match
            if alias in t:
                add(canonical, alias, alias, "exact", t.index(alias))
        for n in range(min(self.max_words, 4), 0, -1):
            for i in range(len(tokens) - n + 1):
                gram = "".join(tokens[i:i + n])
                if gram in self.exact:
                    canonical, alias = self.exact[gram]
                    method = "exact"
                elif n <= 2 and (key := self._fuzzy(gram)) and self._words_similar(tokens[i:i + n], self.exact[key][1]):
                    canonical, alias = self.exact[key]
                    method = "fuzzy"
                else:
                    continue
                if skip_negated and is_negated(tokens, i):
                    continue
                add(canonical, alias, " ".join(tokens[i:i + n]), method, i)
        out = sorted(hits.values(), key=lambda h: (-h["rank"][0], -h["rank"][1], h["pos"]))
        for h in out:
            h.pop("rank")
        return out

    def best(self, text, **kw):
        hits = self.find(text, **kw)
        return hits[0] if hits else None


    def suggest(self, word, cutoff=0.8):
        """Nearest alias for a short misspelled word (used only for a 'Did you mean...?' hint, never to decide)."""
        w = normalize(word).replace(" ", "")
        if len(w) < 4 or not w.isascii() or w in self.exact:
            return None
        for key in difflib.get_close_matches(w, [k for k in self.exact if len(k) >= 4], n=1, cutoff=cutoff):
            if key[0] == w[0]:
                return self.exact[key][0].split("|")[-1]        # the proper name, not the misspelling alias
        return None
