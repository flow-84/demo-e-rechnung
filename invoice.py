#!/usr/bin/env python3
"""Check XRechnung / ZUGFeRD files and turn them into JSON and CSV.

The rules are not ours: Mustang (Apache-2.0) applies the official EN 16931 and XRechnung rules.
"""
import argparse, csv, json, os, re, subprocess, sys, tempfile
import xml.etree.ElementTree as ET

JAR = os.environ.get("MUSTANG_JAR", "/opt/mustang.jar")
MAX_BYTES = 20 * 1024 * 1024
NS = {
    "cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
    "cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
    "ram": "urn:un:unece:uncefact:data:standard:ReusableAggregateBusinessInformationEntity:100",
    "rsm": "urn:un:unece:uncefact:data:standard:CrossIndustryInvoice:100",
    "udt": "urn:un:unece:uncefact:data:standard:UnqualifiedDataType:100",
}
FIELDS = ["file", "valid", "profile", "number", "type", "date", "due_date", "currency", "seller", "seller_vat_id",
          "buyer", "net", "tax", "gross", "payable", "iban", "errors", "warnings"]


class Unreadable(Exception):
    """The file is not an e-invoice we can read. The message is safe to show."""


def mustang(*args):
    # stderr repeats invoice content, so it is captured and never printed
    return subprocess.run(["java", "-Xmx768m", "-jar", JAR, "--disable-file-logging", *args],
                          capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)


def parse_xml(raw):
    # DTDs allow entity bombs and are not used by any e-invoice format; NUL bytes mean UTF-16, where the check would miss them
    if b"\0" in raw or b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise Unreadable("XML uses a DTD or an unsupported encoding")
    try:
        return ET.fromstring(raw)
    except (ET.ParseError, ValueError, LookupError):
        raise Unreadable("not well-formed XML")


def get(e, *paths):
    for p in paths:
        x = e.find(p, NS)
        if x is not None and x.text and x.text.strip():
            return re.sub(r"\s+", " ", x.text.strip())
    return None


def cii_date(e, path):
    d = get(e, path + "/udt:DateTimeString")
    return f"{d[:4]}-{d[4:6]}-{d[6:8]}" if d and re.fullmatch(r"\d{8}", d) else d


def read_ubl(r):
    credit = r.tag.endswith("CreditNote")
    s, b = "cac:AccountingSupplierParty/cac:Party/", "cac:AccountingCustomerParty/cac:Party/"
    tax = None
    currency = get(r, "cbc:DocumentCurrencyCode")
    for t in r.findall("cac:TaxTotal/cbc:TaxAmount", NS):  # a second total may exist in the accounting currency
        if tax is None or t.get("currencyID") == currency:
            tax = (t.text or "").strip() or None
    m = "cac:LegalMonetaryTotal/cbc:"
    vat = next((get(x, "cbc:CompanyID") for x in r.findall(s + "cac:PartyTaxScheme", NS)
                if get(x, "cac:TaxScheme/cbc:ID") == "VAT"), None)
    lines = []
    for l in r.findall("cac:CreditNoteLine" if credit else "cac:InvoiceLine", NS):
        q = l.find("cbc:CreditedQuantity" if credit else "cbc:InvoicedQuantity", NS)
        lines.append({"id": get(l, "cbc:ID"), "name": get(l, "cac:Item/cbc:Name"), "quantity": q.text.strip() if q is not None and q.text else None,
                      "unit": q.get("unitCode") if q is not None else None, "price": get(l, "cac:Price/cbc:PriceAmount"),
                      "net": get(l, "cbc:LineExtensionAmount"), "vat_rate": get(l, "cac:Item/cac:ClassifiedTaxCategory/cbc:Percent")})
    return {"number": get(r, "cbc:ID"), "type": get(r, "cbc:InvoiceTypeCode", "cbc:CreditNoteTypeCode"),
            "date": get(r, "cbc:IssueDate"), "due_date": get(r, "cbc:DueDate", "cac:PaymentMeans/cbc:PaymentDueDate"), "currency": currency,
            "seller": get(r, s + "cac:PartyLegalEntity/cbc:RegistrationName", s + "cac:PartyName/cbc:Name"), "seller_vat_id": vat,
            "buyer": get(r, b + "cac:PartyLegalEntity/cbc:RegistrationName", b + "cac:PartyName/cbc:Name"),
            "net": get(r, m + "TaxExclusiveAmount"), "tax": tax, "gross": get(r, m + "TaxInclusiveAmount"), "payable": get(r, m + "PayableAmount"),
            "iban": get(r, "cac:PaymentMeans/cac:PayeeFinancialAccount/cbc:ID"), "lines": lines}


def read_cii(r):
    d, t = "rsm:ExchangedDocument/", "rsm:SupplyChainTradeTransaction/"
    a, h = t + "ram:ApplicableHeaderTradeAgreement/", t + "ram:ApplicableHeaderTradeSettlement/"
    m = h + "ram:SpecifiedTradeSettlementHeaderMonetarySummation/ram:"
    currency = get(r, h + "ram:InvoiceCurrencyCode")
    tax = None
    for x in r.findall(m + "TaxTotalAmount", NS):
        if tax is None or x.get("currencyID") == currency:
            tax = (x.text or "").strip() or None
    lines = []
    for l in r.findall(t + "ram:IncludedSupplyChainTradeLineItem", NS):
        q = l.find("ram:SpecifiedLineTradeDelivery/ram:BilledQuantity", NS)
        lines.append({"id": get(l, "ram:AssociatedDocumentLineDocument/ram:LineID"), "name": get(l, "ram:SpecifiedTradeProduct/ram:Name"),
                      "quantity": q.text.strip() if q is not None and q.text else None, "unit": q.get("unitCode") if q is not None else None,
                      "price": get(l, "ram:SpecifiedLineTradeAgreement/ram:NetPriceProductTradePrice/ram:ChargeAmount"),
                      "net": get(l, "ram:SpecifiedLineTradeSettlement/ram:SpecifiedTradeSettlementLineMonetarySummation/ram:LineTotalAmount"),
                      "vat_rate": get(l, "ram:SpecifiedLineTradeSettlement/ram:ApplicableTradeTax/ram:RateApplicablePercent")})
    return {"number": get(r, d + "ram:ID"), "type": get(r, d + "ram:TypeCode"), "date": cii_date(r, d + "ram:IssueDateTime"),
            "due_date": cii_date(r, h + "ram:SpecifiedTradePaymentTerms/ram:DueDateDateTime"), "currency": currency,
            "seller": get(r, a + "ram:SellerTradeParty/ram:Name"),
            "seller_vat_id": get(r, a + "ram:SellerTradeParty/ram:SpecifiedTaxRegistration/ram:ID[@schemeID='VA']"),
            "buyer": get(r, a + "ram:BuyerTradeParty/ram:Name"),
            "net": get(r, m + "TaxBasisTotalAmount"), "tax": tax, "gross": get(r, m + "GrandTotalAmount"), "payable": get(r, m + "DuePayableAmount"),
            "iban": get(r, h + "ram:SpecifiedTradeSettlementPaymentMeans/ram:PayeePartyCreditorFinancialAccount/ram:IBANID"), "lines": lines}


def read(root):
    if root.tag in ("{urn:oasis:names:specification:ubl:schema:xsd:Invoice-2}Invoice",
                    "{urn:oasis:names:specification:ubl:schema:xsd:CreditNote-2}CreditNote"):
        return read_ubl(root)
    if root.tag == "{%s}CrossIndustryInvoice" % NS["rsm"]:
        return read_cii(root)
    raise Unreadable("XML is not an XRechnung or ZUGFeRD 2 / Factur-X invoice")


def messages(report, kind):
    out = []
    for m in report.iter(kind):
        text = re.sub(r"\s+", " ", m.text or "").strip()
        rule = re.search(r"\[(?:ID )?([A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+)\]", text)
        out.append({"rule": rule.group(1) if rule else None, "text": re.sub(r"\s*\(\[ID [^)]*\)$", "", text)})
    return out


def check(path, name=None):
    """Return one result. Raises Unreadable for anything that is not an e-invoice."""
    if os.path.getsize(path) > MAX_BYTES:
        raise Unreadable("file is larger than 20 MB")
    with open(path, "rb") as f:
        raw = f.read()
    with tempfile.TemporaryDirectory() as tmp:
        # Mustang decides by file extension, so give it a fixed name
        is_pdf = raw[:1024].lstrip().startswith(b"%PDF-")
        source = os.path.join(tmp, "invoice.pdf" if is_pdf else "invoice.xml")
        with open(source, "wb") as f:
            f.write(raw)
        if is_pdf:
            target = os.path.join(tmp, "extracted.xml")
            mustang("--action", "extract", "--source", source, "--out", target)
            if not os.path.exists(target) or not os.path.getsize(target):
                raise Unreadable("PDF contains no embedded e-invoice, it is only a picture of an invoice")
            with open(target, "rb") as f:
                raw = f.read()
        data = read(parse_xml(raw))
        run = mustang("--action", "validate", "--source", source)
    try:
        report = ET.fromstring(run.stdout[run.stdout.index("<validation"):run.stdout.rindex("</validation>") + 13])
        status = report.find("summary").get("status")
    except (ValueError, ET.ParseError, AttributeError):
        raise RuntimeError("validator gave no report")  # never report an unchecked invoice as valid
    errors, warnings = messages(report, "error"), messages(report, "warning") + messages(report, "notice")
    profile = (report.findtext(".//info/profile") or "").strip() or None
    valid = status == "valid" and run.returncode == 0 and not errors
    if not valid and "extension:xrechnung" in (profile or ""):
        # Mustang rejects 2 of the 6 official examples for this profile, so a "no" proves nothing here
        valid = None
        warnings.insert(0, {"rule": None, "text": "XRechnung Extension profile: these errors may be false alarms, check with the KoSIT validator"})
    return {"file": name or os.path.basename(path), "valid": valid, "profile": profile, **data, "errors": errors, "warnings": warnings}


def cell(v):
    if isinstance(v, list):
        v = " | ".join(m["text"] for m in v)
    v = "" if v is None else str(v)
    # Excel runs cells starting with these as formulas; plain negative numbers stay numbers
    return "'" + v if v[:1] in "=+-@\t\r" and not re.fullmatch(r"-?\d+(\.\d+)?", v) and v else v


def write_csv(results, f):
    w = csv.writer(f, delimiter=";")
    w.writerow(FIELDS)
    for r in results:
        w.writerow([cell(r.get(k)) for k in FIELDS])


def failed(name, text):
    return {"file": name, "valid": False, "errors": [{"rule": None, "text": text}], "warnings": [], "lines": []}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("files", nargs="+")
    p.add_argument("--csv", help="write an overview for Excel to this file")
    o = p.parse_args(argv)
    results = []
    for path in o.files:
        try:
            results.append(check(path))
        except Unreadable as e:
            results.append(failed(os.path.basename(path), str(e)))
    json.dump(results, sys.stdout, ensure_ascii=False, indent=2)
    print()
    if o.csv:
        with open(o.csv, "w", newline="", encoding="utf-8-sig") as f:
            write_csv(results, f)
    return 0 if all(r["valid"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
