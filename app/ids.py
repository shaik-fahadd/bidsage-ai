"""Validators for Indian business identifiers used in government bids.

These are pure format and checksum rules. They tell an evaluator whether a number is
well formed and internally consistent; they do not prove it is registered (that needs
the official GST/Income Tax/Udyam portals)."""
from __future__ import annotations

import re

STATES = {
    "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh", "05": "Uttarakhand",
    "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh", "10": "Bihar", "11": "Sikkim",
    "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur", "15": "Mizoram", "16": "Tripura", "17": "Meghalaya",
    "18": "Assam", "19": "West Bengal", "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh",
    "24": "Gujarat", "26": "Dadra and Nagar Haveli and Daman and Diu", "27": "Maharashtra", "29": "Karnataka", "30": "Goa",
    "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry", "35": "Andaman and Nicobar Islands",
    "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh",
}
UDYAM_STATES = {"KR": "Karnataka", "TS": "Telangana", "AP": "Andhra Pradesh", "MH": "Maharashtra", "TN": "Tamil Nadu",
                "KL": "Kerala", "GJ": "Gujarat", "DL": "Delhi", "UP": "Uttar Pradesh", "RJ": "Rajasthan", "WB": "West Bengal",
                "GA": "Goa", "MP": "Madhya Pradesh", "OD": "Odisha", "BR": "Bihar", "HR": "Haryana", "PB": "Punjab"}
PAN_TYPES = {"P": "Individual", "C": "Company", "H": "Hindu Undivided Family", "F": "Firm / LLP", "A": "Association of Persons",
             "T": "Trust", "B": "Body of Individuals", "L": "Local Authority", "J": "Artificial Juridical Person", "G": "Government"}

ALNUM = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_RE = re.compile(r"\b(\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b")
PAN_RE = re.compile(r"\b([A-Z]{5}\d{4}[A-Z])\b")
UDYAM_RE = re.compile(r"\b(UDYAM-[A-Z]{2}-\d{2}-\d{7})\b")


def gstin_check_char(first14: str) -> str:
    total = 0
    for i, ch in enumerate(first14):
        v = ALNUM.index(ch) * (1 if i % 2 == 0 else 2)
        total += v // 36 + v % 36
    return ALNUM[(36 - total % 36) % 36]


def check_gstin(g: str) -> dict:
    g = (g or "").strip().upper()
    out = {"value": g, "valid": False, "problems": [], "state": None, "pan": None}
    if not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", g):
        out["problems"].append("Not in the 15-character GSTIN format")
        return out
    out["state"] = STATES.get(g[:2])
    out["pan"] = g[2:12]
    if not out["state"]:
        out["problems"].append(f"State code {g[:2]} is not a valid GST state code")
    if gstin_check_char(g[:14]) != g[14]:
        out["problems"].append("Check digit is wrong (the number has a typing error or was altered)")
    out["valid"] = not out["problems"]
    return out


def check_pan(p: str) -> dict:
    p = (p or "").strip().upper()
    out = {"value": p, "valid": False, "problems": [], "holder_type": None}
    if not re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", p):
        out["problems"].append("Not in the 10-character PAN format")
        return out
    out["holder_type"] = PAN_TYPES.get(p[3])
    if not out["holder_type"]:
        out["problems"].append(f"4th character '{p[3]}' is not a valid PAN holder type")
    out["valid"] = not out["problems"]
    return out


def check_udyam(u: str) -> dict:
    u = (u or "").strip().upper()
    out = {"value": u, "valid": False, "problems": [], "state": None}
    m = re.fullmatch(r"UDYAM-([A-Z]{2})-(\d{2})-(\d{7})", u)
    if not m:
        out["problems"].append("Not in the UDYAM-XX-00-0000000 format")
        return out
    out["state"] = UDYAM_STATES.get(m.group(1))
    if not out["state"]:
        out["problems"].append(f"State code {m.group(1)} not recognised")
    out["valid"] = not out["problems"]
    return out


def make_gstin(state: str, pan: str, entity: str = "1") -> str:
    first = f"{state}{pan}{entity}Z"
    return first + gstin_check_char(first)


def explain_gstin(g: str) -> dict | None:
    """The check-digit computation step by step, for showing how the check works."""
    g = (g or "").strip().upper()
    if len(g) != 15 or any(ch not in ALNUM for ch in g):
        return None
    rows, total = [], 0
    for i, ch in enumerate(g[:14]):
        v = ALNUM.index(ch)
        f = 1 if i % 2 == 0 else 2
        p = v * f
        s = p // 36 + p % 36
        total += s
        rows.append({"pos": i + 1, "char": ch, "value": v, "factor": f, "product": p, "sum": s})
    check = ALNUM[(36 - total % 36) % 36]
    return {"rows": rows, "total": total, "mod": total % 36, "expected": check, "given": g[14], "ok": check == g[14],
            "parts": {"state": g[:2], "pan": g[2:12], "entity": g[12], "z": g[13], "check": g[14]}}
