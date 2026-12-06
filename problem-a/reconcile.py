#!/usr/bin/env python3
"""Company register reconciler for Solvendo Problem A.

Pure Python 3 standard library implementation designed for single-core
offline execution under 90 seconds on 50k x 50k records.
"""
import collections
import csv
import re
import sys
import unicodedata

MONTH_MAP = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}
DAYS_IN_MONTH = (0, 31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)

LEGAL_SPACELESS_SUFFIXES = sorted(
    [
        ("privatelimited", "LTD"),
        ("pvtlimited", "LTD"),
        ("privateltd", "LTD"),
        ("pvtltd", "LTD"),
        ("plimited", "LTD"),
        ("pltd", "LTD"),
        ("ptelimited", "LTD"),
        ("pteltd", "LTD"),
        ("petlimited", "LTD"),
        ("petltd", "LTD"),
        ("ptlimited", "LTD"),
        ("ptltd", "LTD"),
        ("ptetld", "LTD"),
        ("colimited", "LTD"),
        ("coltd", "LTD"),
        ("plc", "LTD"),
        ("limited", "LTD"),
        ("limietd", "LTD"),
        ("ltd", "LTD"),
        ("incorporated", "INC"),
        ("inc", "INC"),
        ("corporation", "CORP"),
        ("corp", "CORP"),
        ("llc", "LLC"),
        ("gmbh", "GMBH"),
        ("aktiengesellschaft", "AG"),
        ("ag", "AG"),
        ("sarl", "SARL"),
        ("sa", "SA"),
        ("bv", "BV"),
        ("nv", "NV"),
        ("kabushikikaisha", "KK"),
        ("kabushikkaisha", "KK"),
        ("kk", "KK"),
        ("ltda", "LTDA"),
        ("fze", "FZE"),
        ("zfe", "FZE"),
    ],
    key=lambda x: -len(x[0]),
)

ABBREV_MAP = {
    "intl": "international",
    "itl": "international",
    "o/s": "overseas",
    "os": "overseas",
    "bros": "brothers",
    "bors": "brothers",
    "pvt": "private",
    "inds": "industries",
    "tech": "technologies",
    "pharma": "pharmaceuticals",
    "ent": "enterprises",
    "engg": "engineering",
    "elec": "electronics",
    "chem": "chemicals",
    "cheem": "chemicals",
    "infra": "infrastructure",
    "corp": "corporation",
    "inc": "incorporated",
    "ltd": "limited",
    "&": "and",
}

LEGAL_WORDS = {
    "private", "pvt", "p", "pte", "pet", "pt", "co", "limited", "ltd", "limietd", "tld",
    "plc", "incorporated", "inc", "corporation", "corp", "llc", "gmbh",
    "aktiengesellschaft", "ag", "sarl", "sa", "bv", "nv",
    "kabushiki", "kabushik", "kaisha", "kk", "ltda", "fze", "zfe",
}

RE_ISO_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")
RE_SLASH_DATE = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")
RE_TEXT_DATE = re.compile(r"^(\d{1,2})\s+([A-Za-z]{3})\s+(\d{4})$")
RE_VOWELS = re.compile(r"[aeiou]")
RE_DUP_CHARS = re.compile(r"(.)\1+")
RE_NON_ALNUM = re.compile(r"[^a-z0-9/\s]")
RE_MULTI_SPACE = re.compile(r"\s+")
RE_REF_PREFIX = re.compile(r"^[A-Za-z]+")


def fold_ascii(s: str) -> str:
    """Fold Unicode accents to ASCII cleanly."""
    if s.isascii():
        return s
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")


def valid_md(month: int, day: int) -> bool:
    return 1 <= month <= 12 and 1 <= day <= DAYS_IN_MONTH[month]


def parse_date(raw: str):
    """Parse multi-format incorporation dates; returns (year, frozenset_of_md)."""
    s = raw.strip()
    if not s or s in ("-", "N/A", "0000-00-00"):
        return 0, frozenset()
    if len(s) == 4 and s.isdigit():
        return int(s), frozenset()
    m = RE_ISO_DATE.match(s)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if valid_md(mo, d):
            return y, frozenset(((mo, d),))
        return 0, frozenset()
    m = RE_SLASH_DATE.match(s)
    if m:
        p1, p2, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        opts = set()
        if valid_md(p1, p2):
            opts.add((p1, p2))
        if valid_md(p2, p1):
            opts.add((p2, p1))
        if opts:
            return y, frozenset(opts)
        return 0, frozenset()
    m = RE_TEXT_DATE.match(s)
    if m:
        d, mo_s, y = int(m.group(1)), m.group(2).lower(), int(m.group(3))
        mo = MONTH_MAP.get(mo_s)
        if mo and valid_md(mo, d):
            return y, frozenset(((mo, d),))
        return 0, frozenset()
    return 0, frozenset()


def clean_city_addr(city_raw: str, addr_raw: str):
    """Fix swapped city/address_line fields and extract normalized city & address."""
    c = fold_ascii(city_raw.strip())
    ad = fold_ascii(addr_raw.strip())
    c_is_addr = bool(c and ("," in c or any(ch.isdigit() for ch in c)))
    ad_is_addr = bool(ad and ("," in ad or any(ch.isdigit() for ch in ad)))
    if c_is_addr and not ad_is_addr:
        c, ad = ad, c
    elif not c and ad and not ad_is_addr:
        c, ad = ad, ""
    if not c and "," in ad:
        c = ad.split(",")[-1].strip()
    c_norm = c.lower()
    c3 = c_norm[:3] if len(c_norm) >= 3 else c_norm
    ad_norm = RE_MULTI_SPACE.sub(" ", ad.lower()) if ad else ""
    return c_norm, c3, ad_norm


def consonant_skeleton(word: str) -> str:
    s = RE_VOWELS.sub("", word)
    s = RE_DUP_CHARS.sub(r"\1", s)
    return s or word[:3]


def normalize_name(raw: str):
    """Return (full_spaceless, core_tokens, core_spaceless, legal_family)."""
    s_split = re.sub(r"([a-z])([A-Z])", r"\1 \2", fold_ascii(raw))
    s = s_split.lower().strip()
    if not s:
        return "", (), "", ""
    s = s.replace("&", " and ").replace(".", "")
    s_clean = RE_NON_ALNUM.sub(" ", s)
    toks = [ABBREV_MAP.get(t, t) for t in s_clean.split()]
    full_sp = "".join(toks)
    legal_fam = ""
    core_sp = full_sp
    for suf, fam in LEGAL_SPACELESS_SUFFIXES:
        if full_sp.endswith(suf) and len(full_sp) > len(suf) + 2:
            core_sp = full_sp[:-len(suf)]
            legal_fam = fam
            break
    core_toks = list(toks)
    while len(core_toks) > 1 and core_toks[-1] in LEGAL_WORDS:
        core_toks.pop()
    return full_sp, tuple(core_toks), core_sp, legal_fam


def typo_distance_bounded(s1: str, s2: str, max_d: int = 2) -> int:
    """Damerau-Levenshtein distance with substitution cost=3 (ins/del/transp=1)."""
    n, m = len(s1), len(s2)
    if abs(n - m) > max_d:
        return max_d + 1
    if s1 == s2:
        return 0
    inf = max_d + 1
    d = [[inf] * (m + 1) for _ in range(n + 1)]
    limit_i = min(n, max_d)
    limit_j = min(m, max_d)
    for i in range(limit_i + 1):
        d[i][0] = i
    for j in range(limit_j + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        j_lo = 1 if i <= max_d else i - max_d
        j_hi = m if i + max_d >= m else i + max_d
        c1 = s1[i - 1]
        row_min = inf
        for j in range(j_lo, j_hi + 1):
            if c1 == s2[j - 1]:
                v = d[i - 1][j - 1]
            else:
                v1 = d[i - 1][j] + 1
                v2 = d[i][j - 1] + 1
                v3 = d[i - 1][j - 1] + 3
                v = v1 if v1 < v2 else v2
                if v3 < v:
                    v = v3
            if i > 1 and j > 1 and c1 == s2[j - 2] and s1[i - 2] == s2[j - 1]:
                vt = d[i - 2][j - 2] + 1
                if vt < v:
                    v = vt
            d[i][j] = v
            if v < row_min:
                row_min = v
        if row_min > max_d:
            return inf
    return d[n][m]


def make_blocking_keys(core_toks):
    if not core_toks:
        return ()
    w0 = core_toks[0]
    ks = [("EX", w0), ("SK", consonant_skeleton(w0)), ("SR", "".join(sorted(w0)))]
    if len(w0) >= 4:
        ks.append(("P4", w0[:4]))
        ks.append(("S4", w0[-4:]))
    elif len(w0) >= 2:
        ks.append(("P2", w0[:2]))
    return ks


def load_and_prep(path: str):
    records = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            full_sp, core_toks, core_sp, legal_fam = normalize_name(r["name"])
            c_norm, c3, ad_norm = clean_city_addr(r["city"], r["address_line"])
            y, mds = parse_date(r["incorporated"])
            jur = r["jurisdiction"].strip().upper()
            ref = RE_REF_PREFIX.sub("", r["registry_ref"].strip())
            w0 = core_toks[0] if core_toks else ""
            records.append(
                (
                    r["record_id"].strip(),
                    jur,
                    c_norm,
                    c3,
                    ad_norm,
                    y,
                    mds,
                    ref,
                    full_sp,
                    core_toks,
                    core_sp,
                    legal_fam,
                    w0,
                )
            )
    return records


def is_compatible(ra, rb) -> bool:
    """Fast hard-conflict rejection."""
    jur_a, c_a, c3_a, ad_a, y_a, mds_a = ra[1], ra[2], ra[3], ra[4], ra[5], ra[6]
    jur_b, c_b, c3_b, ad_b, y_b, mds_b = rb[1], rb[2], rb[3], rb[4], rb[5], rb[6]
    if jur_a and jur_b and jur_a != jur_b:
        return False
    if c3_a and c3_b:
        if c3_a != c3_b:
            return False
        if len(c_a) > 3 and len(c_b) > 3 and c_a != c_b:
            return False
    if ad_a and ad_b and ad_a != ad_b:
        return False
    if y_a and y_b:
        if y_a != y_b:
            return False
        if mds_a and mds_b and not (mds_a & mds_b):
            return False
    return True


def reconcile(a_path: str, b_path: str, out_path: str):
    A = load_and_prep(a_path)
    B = load_and_prep(b_path)

    b_name_jur = collections.defaultdict(list)
    b_name_all = collections.defaultdict(list)
    b_ref = collections.defaultdict(list)
    b_addr = collections.defaultdict(list)
    b_date = collections.defaultdict(list)

    for i, rec in enumerate(B):
        _, jur, _, _, ad_norm, y, mds, ref, _, core_toks, _, _, _ = rec
        for k in make_blocking_keys(core_toks):
            b_name_jur[(k, jur)].append(i)
            b_name_all[k].append(i)
        if ref:
            b_ref[ref].append(i)
        if ad_norm:
            b_addr[ad_norm].append(i)
        if y and mds:
            for md in mds:
                b_date[(y, md)].append(i)

    matches = []
    for ra in A:
        aid, jur_a, c_a, c3_a, ad_a, y_a, mds_a, ref_a, full_a, toks_a, sp_a, leg_a, w0_a = ra
        cands = set()
        if toks_a:
            for k in make_blocking_keys(toks_a):
                if jur_a:
                    cands.update(b_name_jur.get((k, jur_a), ()))
                    cands.update(b_name_jur.get((k, ""), ()))
                else:
                    cands.update(b_name_all.get(k, ()))
        if ref_a:
            cands.update(b_ref.get(ref_a, ()))
        if ad_a:
            cands.update(b_addr.get(ad_a, ()))
        if y_a and mds_a:
            for md in mds_a:
                cands.update(b_date.get((y_a, md), ()))

        # First pass: collect compatible candidates to check truncation ambiguity
        compat = []
        for bi in cands:
            rb = B[bi]
            if is_compatible(ra, rb):
                compat.append(rb)

        trunc_candidates = []
        for rb in compat:
            bid, jur_b, c_b, c3_b, ad_b, y_b, mds_b, ref_b, full_b, toks_b, sp_b, leg_b, w0_b = rb

            ref_match = bool(ref_a and ref_b and ref_a == ref_b)
            addr_match = bool(ad_a and ad_b and ad_a == ad_b)
            exact_date_match = bool(y_a and y_b and y_a == y_b and mds_a and mds_b and (mds_a & mds_b))
            year_match = bool(y_a and y_b and y_a == y_b)
            city_match = bool(c3_a and c3_b)
            jur_match = bool(jur_a and jur_b)
            empty_name = (not sp_a) or (not sp_b)
            leg_compat = (not leg_a) or (not leg_b) or (leg_a == leg_b)
            leg_same = bool(leg_a and leg_b and leg_a == leg_b)

            # Pathway 1: Shared registry_ref digits with compatibility & corroboration
            if ref_match and (jur_match or city_match or addr_match or exact_date_match or (sp_a and sp_b and sp_a[:3] == sp_b[:3])):
                matches.append((aid, bid))
                continue

            # Pathway 2: Strong non-name corroboration (rebrand / missing name)
            if addr_match and year_match:
                matches.append((aid, bid))
                continue
            if exact_date_match and city_match and jur_match and empty_name:
                matches.append((aid, bid))
                continue

            # Pathway 3: Name similarity
            if not sp_a or not sp_b:
                continue

            if sp_a == sp_b:
                matches.append((aid, bid))
                continue

            # Prefix truncation handling
            min_full_len = len(full_a) if len(full_a) < len(full_b) else len(full_b)
            min_sp_len = len(sp_a) if len(sp_a) < len(sp_b) else len(sp_b)
            is_full_prefix = min_full_len >= 8 and (full_a.startswith(full_b) or full_b.startswith(full_a))
            is_sp_prefix = min_sp_len >= 8 and (sp_a.startswith(sp_b) or sp_b.startswith(sp_a))
            if is_full_prefix or is_sp_prefix:
                same_tok_len = len(toks_a) == len(toks_b)
                if addr_match or exact_date_match or year_match or same_tok_len:
                    matches.append((aid, bid))
                else:
                    trunc_candidates.append(rb)
                continue

            # Typo matching (pure ins/del/transp)
            if w0_a == w0_b:
                td = typo_distance_bounded(sp_a, sp_b, 2)
                if td == 1 and leg_compat:
                    matches.append((aid, bid))
                elif td == 2 and (leg_same or addr_match or exact_date_match or year_match):
                    matches.append((aid, bid))
            else:
                # First word differs: require pure 1-edit typo on w0 AND rest of core identical
                if leg_same and typo_distance_bounded(w0_a, w0_b, 1) == 1:
                    td = typo_distance_bounded(sp_a, sp_b, 1)
                    if td == 1:
                        matches.append((aid, bid))

        # Accept unambiguous prefix truncations only if all distinct core names in trunc_candidates agree
        if trunc_candidates:
            distinct_cores = {rb[10] for rb in trunc_candidates}
            if len(distinct_cores) == 1:
                for rb in trunc_candidates:
                    matches.append((aid, rb[0]))

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        for aid, bid in matches:
            writer.writerow([aid, bid])


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print("Usage: reconcile.py <register_a.csv> <register_b.csv> <matches.csv>", file=sys.stderr)
        sys.exit(2)
    reconcile(sys.argv[1], sys.argv[2], sys.argv[3])
