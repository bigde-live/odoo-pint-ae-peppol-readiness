"""Pure-Python UAE PINT AE, KSA ZATCA & EU Peppol (DE/BE/PL/SK) data readiness engine.

Decoupled from Odoo ORM so it can be unit-tested standalone and imported cleanly
by res.partner, account.move, and the Bulk Cleanup Wizard across Odoo 18, 19, and 20.
"""

from __future__ import annotations

import datetime as dt
import re
from typing import Any, Dict, List, Optional, Tuple

UAE_DEADLINE_DATE = dt.date(2027, 3, 31)
UAE_MONTHLY_FINE_AED = 5000

UAE_EMIRATES: Dict[str, Tuple[str, Tuple[str, ...]]] = {
    "AE-AZ": ("Abu Dhabi", ("abu dhabi", "abudhabi", "auh", "az", "ae-az", "abu zaby")),
    "AE-AJ": ("Ajman", ("ajman", "aj", "ae-aj")),
    "AE-DU": ("Dubai", ("dubai", "dxb", "du", "ae-du", "dubayy")),
    "AE-FU": ("Fujairah", ("fujairah", "fu", "ae-fu", "al fujayrah")),
    "AE-RK": ("Ras Al Khaimah", ("ras al khaimah", "ras al-khaimah", "rak", "rk", "ae-rk")),
    "AE-SH": ("Sharjah", ("sharjah", "shj", "sh", "ae-sh", "ash shariqah")),
    "AE-UQ": ("Umm Al Quwain", ("umm al quwain", "umm al-quwain", "uaq", "uq", "ae-uq")),
}

SUPPORTED_PEPPOL_EAS = {
    "0002", "0007", "0060", "0088", "0106", "0190", "0192", "0199",
    "0201", "0204", "0208", "0235", "0245", "9925", "9930", "9945",
    "9950", "9957", "EM",
}

CALLING_CODES = {
    "AE": "+971",
    "SA": "+966",
    "DE": "+49",
    "BE": "+32",
    "PL": "+48",
    "SK": "+421",
    "FR": "+33",
    "ES": "+34",
    "IT": "+39",
    "NL": "+31",
}

STANDARDS_BY_COUNTRY = {
    "AE": ("PINT AE", "AED", None, True),
    "SA": ("ZATCA Phase 2", "SAR", r"^\d{5}$", False),
    "DE": ("XRechnung", "EUR", r"^\d{5}$", True),
    "BE": ("Peppol BIS 3.0", "EUR", r"^\d{4}$", True),
    "PL": ("KSeF 2.0", "PLN", r"^\d{2}-\d{3}$", False),
    "SK": ("Peppol BIS 3.0", "EUR", r"^\d{3}\s?\d{2}$", True),
}


def normalize_uae_emirate(raw: Optional[str], city_hint: Optional[str] = None) -> Optional[str]:
    for candidate in (raw, city_hint):
        if not candidate or not str(candidate).strip():
            continue
        cleaned = re.sub(r"\s+", " ", str(candidate).strip().lower())
        for code, (_name, aliases) in UAE_EMIRATES.items():
            if cleaned == code.lower() or cleaned in aliases:
                return code
            if any(len(alias) >= 4 and alias in cleaned for alias in aliases):
                return code
    return None


def normalize_phone_e164(raw: Optional[str], country_code: Optional[str] = None) -> Optional[str]:
    if not raw or not str(raw).strip():
        return None
    digits_only = re.sub(r"[^\d+]", "", str(raw).strip())
    if not digits_only:
        return None
    if digits_only.startswith("+"):
        clean = "+" + re.sub(r"\D", "", digits_only[1:])
        return clean if 8 <= len(clean) <= 16 else None
    if digits_only.startswith("00"):
        clean = "+" + re.sub(r"\D", "", digits_only[2:])
        return clean if 8 <= len(clean) <= 16 else None

    pure = re.sub(r"\D", "", digits_only)
    prefix = CALLING_CODES.get((country_code or "").upper())
    if prefix:
        cc = prefix[1:]
        if pure.startswith(cc) and len(pure) >= len(cc) + 7:
            return f"+{pure}"
        national = pure.lstrip("0")
        if 7 <= len(national) <= 11:
            return f"{prefix}{national}"
    return f"+{pure}" if 8 <= len(pure) <= 15 else None


def validate_uae_trn(raw: Optional[str]) -> Dict[str, Any]:
    cleaned = re.sub(r"[\s\-./]", "", (raw or "").upper())
    if cleaned.startswith("AE"):
        cleaned = cleaned[2:]
    if not cleaned:
        return {"valid": False, "normalized": "", "reason": "Missing 15-digit UAE TRN (BT-48)."}
    if not re.match(r"^100\d{12}$", cleaned):
        return {
            "valid": False,
            "normalized": cleaned,
            "reason": "UAE TRN must be exactly 15 numeric digits starting with 100 (100XXXXXXXXXXXX).",
        }
    if re.match(r"^100(\d)\1{11}$", cleaned):
        return {
            "valid": False,
            "normalized": cleaned,
            "reason": "UAE TRN appears to be a dummy placeholder sequence.",
        }
    return {
        "valid": True,
        "normalized": cleaned,
        "suggested_peppol": f"0235:{cleaned[:10]}",
    }


def validate_saudi_vat(raw: Optional[str]) -> Dict[str, Any]:
    cleaned = re.sub(r"[\s\-./]", "", (raw or "").upper())
    if cleaned.startswith("SA"):
        cleaned = cleaned[2:]
    if not cleaned:
        return {"valid": False, "normalized": "", "reason": "Missing 15-digit Saudi ZATCA VAT ID."}
    if not re.match(r"^3\d{13}3$", cleaned):
        return {
            "valid": False,
            "normalized": cleaned,
            "reason": "Saudi ZATCA VAT ID must be 15 digits starting and ending with 3.",
        }
    if re.match(r"^3(\d)\1{12}3$", cleaned):
        return {
            "valid": False,
            "normalized": cleaned,
            "reason": "Saudi VAT ID appears to be a placeholder sequence.",
        }
    return {"valid": True, "normalized": cleaned}


def validate_german_vat(raw: Optional[str]) -> Dict[str, Any]:
    cleaned = re.sub(r"[\s\-./]", "", (raw or "").upper())
    if not cleaned:
        return {"valid": False, "normalized": "", "reason": "Missing German USt-IdNr (DE + 9 digits)."}
    if re.match(r"^\d{9}$", cleaned):
        cleaned = f"DE{cleaned}"
    if not re.match(r"^DE\d{9}$", cleaned):
        return {
            "valid": False,
            "normalized": cleaned,
            "reason": "German USt-IdNr must match DE followed by 9 digits.",
        }
    digits = [int(ch) for ch in cleaned[2:]]
    product = 10
    for d in digits[:8]:
        s = (d + product) % 10
        if s == 0:
            s = 10
        product = (2 * s) % 11
    check = 11 - product
    if check == 10:
        check = 0
    if check != digits[8]:
        return {
            "valid": False,
            "normalized": cleaned,
            "reason": f"German USt-IdNr failed ISO 7064 Mod 11,10 check (expected ending {check}).",
        }
    return {"valid": True, "normalized": cleaned, "suggested_peppol": f"9930:{cleaned}"}


def validate_german_leitweg_id(raw: Optional[str]) -> bool:
    if not raw or not str(raw).strip():
        return False
    normalized = str(raw).strip().upper()
    if not re.match(r"^\d{2,12}(-[A-Z0-9]{1,30}){1,2}-\d{2}$", normalized):
        return False
    compact = normalized.replace("-", "")
    numeric_parts: List[str] = []
    for ch in compact:
        if ch.isdigit():
            numeric_parts.append(ch)
        elif "A" <= ch <= "Z":
            numeric_parts.append(str(ord(ch) - ord("A") + 10))
        else:
            return False
    return int("".join(numeric_parts)) % 97 == 1


def validate_belgian_vat(raw: Optional[str]) -> Dict[str, Any]:
    cleaned = re.sub(r"[\s\-./]", "", (raw or "").upper())
    if not cleaned:
        return {"valid": False, "normalized": "", "reason": "Missing Belgian Enterprise/VAT number."}
    if re.match(r"^[01]\d{9}$", cleaned):
        cleaned = f"BE{cleaned}"
    if not re.match(r"^BE[01]\d{9}$", cleaned):
        return {
            "valid": False,
            "normalized": cleaned,
            "reason": "Belgian VAT/Enterprise ID must be BE followed by 10 digits starting with 0 or 1.",
        }
    digits = cleaned[2:]
    base = int(digits[:8])
    check = int(digits[8:])
    expected = 97 - (base % 97)
    if expected != check:
        return {
            "valid": False,
            "normalized": cleaned,
            "reason": f"Belgian Enterprise/VAT failed Mod 97 check (expected {expected:02d}).",
        }
    return {"valid": True, "normalized": cleaned, "suggested_peppol": f"0208:{digits}"}


def validate_polish_nip(raw: Optional[str]) -> Dict[str, Any]:
    cleaned = re.sub(r"[\s\-./]", "", (raw or "").upper())
    if not cleaned:
        return {"valid": False, "normalized": "", "reason": "Missing Polish NIP (10 digits)."}
    digits_str = cleaned[2:] if cleaned.startswith("PL") else cleaned
    if not re.match(r"^\d{10}$", digits_str):
        return {"valid": False, "normalized": cleaned, "reason": "Polish NIP must contain 10 digits."}
    weights = (6, 5, 7, 2, 3, 4, 5, 6, 7)
    digits = [int(ch) for ch in digits_str]
    rem = sum(w * d for w, d in zip(weights, digits[:9])) % 11
    if rem == 10 or rem != digits[9]:
        return {
            "valid": False,
            "normalized": f"PL{digits_str}",
            "reason": "Polish NIP failed weighted Mod 11 checksum.",
        }
    return {
        "valid": True,
        "normalized": f"PL{digits_str}",
        "suggested_peppol": f"9945:PL{digits_str}",
    }


def validate_slovak_vat(raw: Optional[str]) -> Dict[str, Any]:
    cleaned = re.sub(r"[\s\-./]", "", (raw or "").upper())
    if not cleaned:
        return {"valid": False, "normalized": "", "reason": "Missing Slovak IČ DPH (SK + 10 digits)."}
    if re.match(r"^\d{10}$", cleaned):
        cleaned = f"SK{cleaned}"
    if not re.match(r"^SK[1-9]\d{9}$", cleaned):
        return {
            "valid": False,
            "normalized": cleaned,
            "reason": "Slovak IČ DPH must be SK followed by 10 digits (non-zero first digit).",
        }
    if int(cleaned[2:]) % 11 != 0:
        return {
            "valid": False,
            "normalized": cleaned,
            "reason": "Slovak IČ DPH must be mathematically divisible by 11.",
        }
    return {"valid": True, "normalized": cleaned, "suggested_peppol": f"9950:{cleaned}"}


def validate_tax_id(country_code: str, raw_tax_id: Optional[str]) -> Dict[str, Any]:
    cc = (country_code or "").upper()
    if cc == "AE":
        return validate_uae_trn(raw_tax_id)
    if cc == "SA":
        return validate_saudi_vat(raw_tax_id)
    if cc == "DE":
        return validate_german_vat(raw_tax_id)
    if cc == "BE":
        return validate_belgian_vat(raw_tax_id)
    if cc == "PL":
        return validate_polish_nip(raw_tax_id)
    if cc == "SK":
        return validate_slovak_vat(raw_tax_id)
    cleaned = re.sub(r"[\s\-./]", "", (raw_tax_id or "").upper())
    if len(cleaned) < 6:
        return {"valid": False, "normalized": cleaned, "reason": "Missing or invalid Tax/VAT ID."}
    return {"valid": True, "normalized": cleaned}


def validate_peppol_endpoint(raw: Optional[str], country_code: Optional[str] = None) -> Dict[str, Any]:
    trimmed = (raw or "").strip()
    if not trimmed:
        return {"valid": False, "normalized": "", "reason": "Missing Peppol Electronic Address (BT-49)."}
    match = re.match(r"^([A-Z0-9]{2,4}):([A-Za-z0-9\-_.+@]{3,64})$", trimmed, re.IGNORECASE)
    if not match:
        return {
            "valid": False,
            "normalized": trimmed,
            "reason": "Peppol Endpoint must follow EAS:Identifier syntax (e.g., 0235:1004567890).",
        }
    scheme = match.group(1).upper()
    identifier = match.group(2)
    if scheme not in SUPPORTED_PEPPOL_EAS:
        return {
            "valid": False,
            "normalized": f"{scheme}:{identifier}",
            "reason": f"Unsupported Peppol EAS scheme '{scheme}'.",
        }
    cc = (country_code or "").upper()
    if cc == "AE" and scheme == "0235" and not re.match(r"^100\d{7}(\d{5})?$", identifier):
        return {
            "valid": False,
            "normalized": f"{scheme}:{identifier}",
            "reason": "UAE PINT AE scheme 0235 requires a 10-digit TIN or 15-digit TRN starting with 100.",
        }
    if cc == "BE" and scheme == "0208" and not re.match(r"^[01]\d{9}$", identifier):
        return {
            "valid": False,
            "normalized": f"{scheme}:{identifier}",
            "reason": "Belgian Peppol scheme 0208 requires a 10-digit enterprise number.",
        }
    return {"valid": True, "normalized": f"{scheme}:{identifier}", "scheme": scheme, "identifier": identifier}


def audit_partner_dict(partner: Dict[str, Any]) -> Dict[str, Any]:
    """Audit a single Odoo res.partner dictionary against PINT AE / EN 16931 / Peppol rules."""
    issues: List[Dict[str, str]] = []
    autofix: Dict[str, str] = {}

    name = (partner.get("name") or "").strip()
    country = (partner.get("country_code") or "").strip().upper()
    vat = (partner.get("vat") or "").strip()
    street = (partner.get("street") or "").strip()
    city = (partner.get("city") or "").strip()
    postal = (partner.get("zip") or "").strip()
    emirate = (partner.get("pint_ae_emirate_code") or partner.get("state_name") or "").strip()
    peppol = (partner.get("peppol_endpoint_id") or "").strip()
    peppol_verified = bool(partner.get("peppol_verified"))
    phone = (partner.get("phone") or "").strip()
    leitweg = (partner.get("xrechnung_leitweg_id") or "").strip().upper()

    standard, default_currency, postal_regex, requires_peppol = STANDARDS_BY_COUNTRY.get(
        country, ("Peppol BIS 3.0", "EUR", None, True)
    )

    if len(name) < 2:
        issues.append({"bt": "BT-44", "severity": "error", "field": "name", "message": "Legal partner name is required."})

    if not re.match(r"^[A-Z]{2}$", country):
        issues.append({"bt": "BT-55", "severity": "error", "field": "country_code", "message": "Valid ISO-3166-1 alpha-2 country is required."})

    tax_res = validate_tax_id(country or "AE", vat)
    if not tax_res["valid"]:
        issues.append({"bt": "BT-48", "severity": "error", "field": "vat", "message": tax_res["reason"]})
    elif vat != tax_res["normalized"]:
        autofix["vat"] = tax_res["normalized"]

    if len(street) < 3:
        issues.append({"bt": "BT-50", "severity": "error", "field": "street", "message": "Structured street address line (BT-50) is required."})
    if len(city) < 2:
        issues.append({"bt": "BT-52", "severity": "error", "field": "city", "message": "City name (BT-52) is required."})

    if country == "AE":
        norm_emirate = normalize_uae_emirate(emirate, city)
        if not norm_emirate:
            issues.append({
                "bt": "BT-54",
                "severity": "error",
                "field": "pint_ae_emirate_code",
                "message": "PINT AE requires an ISO 3166-2:AE Emirate code (AE-AZ, AE-AJ, AE-DU, AE-FU, AE-RK, AE-SH, AE-UQ).",
            })
        elif partner.get("pint_ae_emirate_code") != norm_emirate:
            autofix["pint_ae_emirate_code"] = norm_emirate
            issues.append({
                "bt": "BT-54",
                "severity": "warning",
                "field": "pint_ae_emirate_code",
                "message": f"Emirate should be set to ISO code '{norm_emirate}'.",
            })

    if postal_regex:
        if not postal:
            issues.append({
                "bt": "BT-53",
                "severity": "error",
                "field": "zip",
                "message": f"Postal code is mandatory for {country} ({standard}).",
            })
        elif not re.match(postal_regex, postal):
            if country == "PL" and re.match(r"^\d{5}$", postal):
                fixed_zip = f"{postal[:2]}-{postal[2:]}"
                autofix["zip"] = fixed_zip
                issues.append({
                    "bt": "BT-53",
                    "severity": "warning",
                    "field": "zip",
                    "message": f"Polish postal code should be formatted as '{fixed_zip}'.",
                })
            else:
                issues.append({
                    "bt": "BT-53",
                    "severity": "error",
                    "field": "zip",
                    "message": f"Invalid postal code '{postal}' for {country}.",
                })

    if country == "DE" and leitweg and not validate_german_leitweg_id(leitweg):
        issues.append({
            "bt": "BT-10",
            "severity": "error",
            "field": "xrechnung_leitweg_id",
            "message": f"Invalid XRechnung Leitweg-ID '{leitweg}'.",
        })

    peppol_res = validate_peppol_endpoint(peppol, country)
    if not peppol_res["valid"]:
        suggested = (
            f"0204:{leitweg}"
            if country == "DE" and leitweg and validate_german_leitweg_id(leitweg)
            else tax_res.get("suggested_peppol")
        )
        if suggested:
            autofix["peppol_endpoint_id"] = suggested
        issues.append({
            "bt": "BT-49",
            "severity": "warning" if (suggested or not requires_peppol) else "error",
            "field": "peppol_endpoint_id",
            "message": (
                f"{peppol_res['reason']} Auto-derivable as '{suggested}'."
                if suggested
                else peppol_res["reason"]
            ),
        })

    if phone:
        e164 = normalize_phone_e164(phone, country)
        if e164 and e164 != phone:
            autofix["phone"] = e164
            issues.append({
                "bt": "BT-57",
                "severity": "warning",
                "field": "phone",
                "message": f"Phone can be normalized to E.164 '{e164}'.",
            })

    errors = [i for i in issues if i["severity"] == "error"]
    warnings = [i for i in issues if i["severity"] == "warning"]
    score = max(0, min(100, 100 - len(errors) * 28 - len(warnings) * 8))

    has_tax_error = any(i["field"] == "vat" for i in errors)
    if has_tax_error:
        status = "missing_tax_id"
    elif errors:
        status = "invalid_address"
    elif peppol_verified and peppol_res["valid"] and not warnings:
        status = "peppol_verified"
    else:
        status = "ready_pint_ae"

    return {
        "status": status,
        "standard": standard,
        "default_currency": default_currency,
        "score": score,
        "is_ready": len(errors) == 0,
        "issues": issues,
        "errors": errors,
        "warnings": warnings,
        "autofix": autofix,
    }


def audit_invoice_dict(invoice: Dict[str, Any]) -> Dict[str, Any]:
    """Pre-confirm validation for Odoo account.move (validates both seller company and buyer partner)."""
    buyer_audit = audit_partner_dict(invoice.get("buyer", {}))
    seller_audit = audit_partner_dict(invoice.get("seller", {}))

    blocking_messages: List[str] = []
    for err in buyer_audit["errors"]:
        blocking_messages.append(f"[Buyer {err['bt']}] {err['message']}")
    for err in seller_audit["errors"]:
        blocking_messages.append(f"[Seller {err['bt']}] {err['message']}")

    if not invoice.get("currency_code"):
        blocking_messages.append("[Invoice BT-5] Document currency code is required.")
    if not invoice.get("line_count", 0):
        blocking_messages.append("[Invoice BG-25] At least one invoice line is required.")

    return {
        "can_confirm": len(blocking_messages) == 0,
        "standard": buyer_audit["standard"],
        "buyer_status": buyer_audit["status"],
        "buyer_score": buyer_audit["score"],
        "blocking_errors": blocking_messages,
        "warnings": [f"[{w['bt']}] {w['message']}" for w in buyer_audit["warnings"]],
    }


def compute_portfolio_kpis(
    partners: List[Dict[str, Any]], reference_date: Optional[dt.date] = None
) -> Dict[str, Any]:
    ref = reference_date or dt.date.today()
    days_left = max(0, (UAE_DEADLINE_DATE - ref).days)
    audits = [audit_partner_dict(p) for p in partners]
    total = len(audits)
    ready = sum(1 for a in audits if a["is_ready"])
    peppol_verified = sum(1 for a in audits if a["status"] == "peppol_verified")
    missing_tax = sum(1 for a in audits if a["status"] == "missing_tax_id")
    invalid_addr = sum(1 for a in audits if a["status"] == "invalid_address")
    autofixable = sum(1 for a in audits if a["autofix"])
    uae_not_ready = sum(
        1
        for p, a in zip(partners, audits)
        if (p.get("country_code") or "").upper() == "AE" and not a["is_ready"]
    )
    return {
        "total_partners": total,
        "ready_partners": ready,
        "peppol_verified_partners": peppol_verified,
        "missing_tax_partners": missing_tax,
        "invalid_address_partners": invalid_addr,
        "autofixable_partners": autofixable,
        "readiness_percentage": round((ready / total) * 100, 1) if total else 100.0,
        "days_to_uae_deadline": days_left,
        "uae_monthly_fine_risk_aed": UAE_MONTHLY_FINE_AED if uae_not_ready > 0 else 0,
    }
