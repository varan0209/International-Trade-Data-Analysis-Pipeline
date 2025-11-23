"""
Parsing — Goods Description NLP/regex extraction
Original project comments:
- Extract model name/number, capacity/spec, material, embedded quantity, and USD unit price.

my note: regex-first with conservative heuristics; prefer liquid capacities (ml/L),
         accept multiple patterns, and never guess wildly — return None if unsure.
"""
import re
from typing import Optional, Tuple, List

import pandas as pd
import numpy as np

# ---------- Currency (USD) ----------
# my note: matches "USD 1.23", "US$1.23", "1.23 USD"
RE_USD = re.compile(
    r"(?:US?\$|USD)\s*([0-9]+(?:\.[0-9]+)?)|([0-9]+(?:\.[0-9]+)?)\s*(?:US?\$|USD)",
    re.IGNORECASE,
)

# ---------- Model ----------
# my note: we prefer tokens that look like codes: must contain at least one letter AND one digit.
# We still allow common "MODEL: ABC-123" / "PN: 12-ABC" forms.
RE_MODEL_HINT = re.compile(r"(?:MODEL|PN|PART\s*NO\.?)\s*[:\-]?\s*", re.IGNORECASE)
RE_MODEL_TOKEN = re.compile(r"[A-Z0-9][A-Z0-9\-_\/]{2,}", re.IGNORECASE)

# words we do NOT want to accept as model codes even if the regex matches
_MODEL_BLACKLIST = {
    "GLASS", "BOTTLE", "SPOON", "FORK", "PLATE", "BOWL", "PCS", "PACK",
    "SET", "NOS", "STEEL", "STAINLESS", "WOOD", "WOODEN", "PLASTIC",
    "OPAL", "BOROSILICATE", "CAP", "LID", "JAR", "CUP", "MUG", "LUNCH",
    "BOX", "TRAY", "CONTAINER", "FOOD", "GRADE", "QUALITY",
}

def _looks_like_model(token: str) -> bool:
    t = token.upper()
    if t in _MODEL_BLACKLIST:
        return False
    # must contain a letter and a digit
    has_letter = any(c.isalpha() for c in t)
    has_digit  = any(c.isdigit() for c in t)
    if not (has_letter and has_digit):
        return False
    # length sanity
    return 3 <= len(t) <= 24


def extract_model(text: str) -> Tuple[Optional[str], Optional[str]]:
    """
    Returns (model_name, model_number).

    my note:
    1) If we see "MODEL/PN/PART NO" hint, pick the first valid code after it.
    2) Else scan the whole string for the first valid code.
    3) model_name = up to 3 words immediately before the matched code (if any).
    """
    if not isinstance(text, str) or not text.strip():
        return None, None
    t = text.strip()

    # Strategy A: after an explicit hint
    hint = RE_MODEL_HINT.search(t)
    if hint:
        after = t[hint.end():]
        for m in RE_MODEL_TOKEN.finditer(after):
            token = m.group(0)
            if _looks_like_model(token):
                # derive name from words before the token (right before the hint)
                name_zone = t[:hint.start()].strip()
                model_name = None
                if name_zone:
                    parts = re.split(r"\s+", name_zone)
                    model_name = " ".join(parts[-3:]).strip(" -:,")
                return (model_name if model_name else None, token.upper())

    # Strategy B: first valid code anywhere
    for m in RE_MODEL_TOKEN.finditer(t):
        token = m.group(0)
        if _looks_like_model(token):
            # nearest 3 words to the left as model_name
            name_zone = t[:m.start()].strip()
            model_name = None
            if name_zone:
                parts = re.split(r"\s+", name_zone)
                model_name = " ".join(parts[-3:]).strip(" -:,")
            return (model_name if model_name else None, token.upper())

    return None, None


# ---------- Capacity ----------
# my note: capture many forms; we will prefer ml/L for capacity_ml; keep raw spec for everything else.
_CAP_PATTERNS: List[re.Pattern] = [
    re.compile(r"(\d+(?:\.\d+)?)\s*(ml|millilitre|milliliter|毫升)\b", re.IGNORECASE),
    re.compile(r"(\d+(?:\.\d+)?)\s*(l|litre|liter|ltr|升)\b", re.IGNORECASE),
    re.compile(r"(\d+(?:\.\d+)?)\s*(g|gram|grams|克)\b", re.IGNORECASE),
    re.compile(r"(\d+(?:\.\d+)?)\s*(kg|kilogram|千克)\b", re.IGNORECASE),
    re.compile(r"(\d+(?:\.\d+)?)\s*(inch|in|\"|英寸)\b", re.IGNORECASE),
    re.compile(r"(\d+(?:\.\d+)?)\s*(cm|厘米)\b", re.IGNORECASE),
    re.compile(r"(\d+(?:\.\d+)?)\s*(mm|毫米)\b", re.IGNORECASE),
]

def _extract_all_capacities(text: str):
    if not isinstance(text, str) or not text.strip():
        return []
    hits = []
    lower = text.lower()
    for pat in _CAP_PATTERNS:
        for m in pat.finditer(lower):
            val = float(m.group(1))
            unit = m.group(2)
            hits.append((val, unit))
    return hits


def _to_ml(val: float, unit: str) -> Optional[float]:
    u = unit.lower()
    if u in {"ml", "millilitre", "milliliter", "毫升"}:
        return val
    if u in {"l", "litre", "liter", "ltr", "升"}:
        return val * 1000.0
    return None  # only liquid units convert to ml here


def extract_capacity(text: str) -> Tuple[Optional[str], Optional[float], Optional[str], Optional[float]]:
    """
    Returns:
        (capacity_spec_raw, capacity_value, capacity_unit, capacity_ml_numeric)

    my note:
    - Prefer the first liquid capacity (ml/L) for capacity_ml.
    - If none are liquid, still return the first match as capacity_spec_raw/value/unit, but capacity_ml=None.
    """
    hits = _extract_all_capacities(text)
    if not hits:
        return None, None, None, None

    # Choose the first liquid hit for capacity_ml if available
    chosen = None
    chosen_ml = None
    for val, unit in hits:
        ml = _to_ml(val, unit)
        if ml is not None:
            chosen = (val, unit)
            chosen_ml = ml
            break

    # If no liquid, just use the first hit as spec
    if chosen is None:
        val, unit = hits[0]
        return (f"{val:g} {unit}", val, unit, None)

    val, unit = chosen
    return (f"{val:g} {unit}", val, unit, chosen_ml)


# ---------- Embedded pack quantity ----------
# my note: matches "pack of 50", "qty 24", "x50", "10pcs"
RE_EMBED_QTY = re.compile(
    r"(?:PACK\s*OF\s*|QTY\s*|X\s*)(\d{1,6})\b|(\d{1,6})\s*(?:PCS|NOS|PIECES|PC)\b",
    re.IGNORECASE,
)

def extract_embedded_qty(text: str) -> Optional[int]:
    if not isinstance(text, str) or not text.strip():
        return None
    m = RE_EMBED_QTY.search(text)
    if not m:
        return None
    for g in m.groups():
        if g and g.isdigit():
            try:
                return int(g)
            except ValueError:
                return None
    return None


# ---------- Material ----------
MATERIAL_KEYWORDS = {
    "BOROSILICATE": "Borosilicate Glass",
    "GLASS": "Glass",
    "OPAL": "Opal Glass",
    "OPALWARE": "Opal Glass",
    "WOOD": "Wood",
    "WOODEN": "Wood",
    "SS": "Stainless Steel",
    "STAINLESS STEEL": "Stainless Steel",
    "STEEL": "Steel",
    "PLASTIC": "Plastic",
    "POLY": "Plastic",
    "POLYCARBONATE": "Plastic",
    "PVC": "Plastic",
    "COPPER": "Copper",
    "ALUMINIUM": "Aluminium",
    "ALUMINUM": "Aluminium",
    "SILICONE": "Silicone",
}

def extract_material(text: str) -> Optional[str]:
    if not isinstance(text, str) or not text.strip():
        return None
    upper = text.upper()
    for k, v in MATERIAL_KEYWORDS.items():
        if k in upper:
            return v
    return None


# ---------- USD ----------
def extract_usd(text: str) -> Optional[float]:
    if not isinstance(text, str) or not text.strip():
        return None
    m = RE_USD.search(text)
    if not m:
        return None
    for g in m.groups():
        if g:
            try:
                return float(g)
            except ValueError:
                return None
    return None


# ---------- Main entry ----------
def parse_goods_description(df: pd.DataFrame) -> pd.DataFrame:
    # my note: vectorized extraction with safe fallbacks
    work = df.copy()

    desc_col = "goods_description" if "goods_description" in work.columns else None
    if not desc_col:
        # nothing to parse
        return work

    # USD
    work["unit_price_usd"] = work[desc_col].apply(extract_usd)

    # Model
    model_pairs = work[desc_col].apply(extract_model)
    work["model_name"]   = model_pairs.apply(lambda x: x[0] if isinstance(x, tuple) else None)
    work["model_number"] = model_pairs.apply(lambda x: x[1] if isinstance(x, tuple) else None)

    # Capacity
    cap_quads = work[desc_col].apply(extract_capacity)
    work["capacity_spec"]  = cap_quads.apply(lambda x: x[0] if isinstance(x, tuple) else None)
    work["capacity_value"] = cap_quads.apply(lambda x: x[1] if isinstance(x, tuple) else None)
    work["capacity_unit"]  = cap_quads.apply(lambda x: x[2] if isinstance(x, tuple) else None)
    work["capacity_ml"]    = cap_quads.apply(lambda x: x[3] if isinstance(x, tuple) else None)

    # Embedded quantity
    work["embedded_quantity"] = work[desc_col].apply(extract_embedded_qty)

    # Material (from description; fallback from HSN description if present)
    work["material_type"] = work[desc_col].apply(extract_material)
    if "hsn_description" in work.columns:
        work["material_type"] = work["material_type"].fillna(
            work["hsn_description"].apply(extract_material)
        )

    # Coerce common numeric outputs to numeric dtype
    for c in ["unit_price_usd", "capacity_value", "capacity_ml", "embedded_quantity"]:
        if c in work.columns:
            work[c] = pd.to_numeric(work[c], errors="coerce")

    return work
