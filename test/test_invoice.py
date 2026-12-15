import csv, io, os, subprocess, sys
import pytest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import invoice

S = os.path.join(HERE, "samples")
UBL, CII = S + "/01.01a-INVOICE_ubl.xml", S + "/01.01a-INVOICE_uncefact.xml"
PDF, PLAIN = S + "/MustangBeispiel20221026.pdf", S + "/MustangGnuaccountingBeispielRE-20201121_508blanko.pdf"


def changed(tmp_path, old, new, source=UBL):
    text = open(source, encoding="utf-8").read()
    assert old in text
    f = tmp_path / "x.xml"
    f.write_text(text.replace(old, new, 1), encoding="utf-8")
    return str(f)


def test_official_example_gives_same_data_in_both_formats():
    a, b = invoice.check(UBL), invoice.check(CII)
    assert a["valid"] and b["valid"] and "xrechnung_3.0" in a["profile"]
    for k in ("number", "date", "currency", "seller", "seller_vat_id", "buyer", "net", "tax", "gross", "payable", "iban"):
        assert a[k] == b[k] and a[k], k
    assert len(a["lines"]) == len(b["lines"]) > 0
    for x, y in zip(a["lines"], b["lines"]):
        assert float(x["net"]) == float(y["net"]) and x["name"] == y["name"]


def test_zugferd_pdf():
    r = invoice.check(PDF)
    assert r["valid"] and r["number"] == "RE1001" and r["date"] == "2022-10-26" and r["lines"]


def test_missing_buyer_reference_names_the_rule(tmp_path):
    r = invoice.check(changed(tmp_path, "<cbc:BuyerReference>04011000-12345-03</cbc:BuyerReference>", ""))
    assert not r["valid"] and [e["rule"] for e in r["errors"]] == ["BR-DE-15"]


def test_wrong_total_is_invalid(tmp_path):
    gross = invoice.check(UBL)["gross"]
    r = invoice.check(changed(tmp_path, f">{gross}</cbc:TaxInclusiveAmount>", ">1.00</cbc:TaxInclusiveAmount>"))
    assert not r["valid"] and "BR-CO-15" in [e["rule"] for e in r["errors"]]


def test_plain_pdf_is_not_an_e_invoice():
    with pytest.raises(invoice.Unreadable, match="no embedded"):
        invoice.check(PLAIN)


@pytest.mark.parametrize("raw", [b"hello", b"<a/>", b'<!DOCTYPE a [<!ENTITY x SYSTEM "file:///etc/passwd">]><a>&x;</a>',
                                 '<?xml version="1.0" encoding="utf-16"?><!DOCTYPE a><a/>'.encode("utf-16")])
def test_garbage_is_refused(tmp_path, raw):
    f = tmp_path / "x"
    f.write_bytes(raw)
    with pytest.raises(invoice.Unreadable):
        invoice.check(str(f))


def test_extension_profile_is_unclear_not_invalid():
    r = invoice.check(S + "/05.01a-INVOICE_ubl.xml")
    assert r["valid"] is None and "false alarms" in r["warnings"][0]["text"]


def test_crashed_validator_is_never_valid(monkeypatch):
    monkeypatch.setattr(invoice, "mustang", lambda *a: subprocess.CompletedProcess(a, 0, "", ""))
    with pytest.raises(RuntimeError):
        invoice.check(UBL)


def test_csv_has_no_formulas():
    f = io.StringIO()
    invoice.write_csv([{"file": "a", "seller": "=HYPERLINK(1)", "net": "-5.00", "errors": [], "warnings": []}], f)
    row = list(csv.DictReader(io.StringIO(f.getvalue()), delimiter=";"))[0]
    assert row["seller"] == "'=HYPERLINK(1)" and row["net"] == "-5.00"


def test_one_bad_file_does_not_stop_the_rest(tmp_path, capsys):
    out = tmp_path / "o.csv"
    assert invoice.main([PLAIN, UBL, "--csv", str(out)]) == 1
    rows = list(csv.DictReader(open(out, encoding="utf-8-sig"), delimiter=";"))
    assert [r["valid"] for r in rows] == ["False", "True"]


def test_actor_charges_only_checked_invoices_and_logs_no_content(capsys):
    import asyncio, actor
    files = {"https://x/a.xml": UBL, "https://x/b.pdf": PLAIN}
    pushed = []

    async def push(row, paid):
        pushed.append((row["file"], row["valid"], paid))
        return True

    def fetch(url, path):
        with open(files[url], "rb") as a, open(path, "wb") as b:
            b.write(a.read())
    asyncio.run(actor.process([*files, "http://x/c.xml"], push, print, fetch))
    assert pushed == [("a.xml", True, True), ("b.pdf", False, False), ("c.xml", False, False)]
    out = capsys.readouterr()
    assert "Seller" not in out.out + out.err and "123456XX" not in out.out + out.err


def test_actor_stops_at_spending_limit():
    import asyncio, actor
    calls = []

    async def push(row, paid):
        calls.append(row)
        return False

    def fetch(url, path):
        with open(UBL, "rb") as a, open(path, "wb") as b:
            b.write(a.read())
    asyncio.run(actor.process(["https://x/a.xml", "https://x/b.xml"], push, lambda t: None, fetch))
    assert len(calls) == 1


def test_every_row_fits_the_apify_dataset_schema():
    # Apify refuses the whole row when it does not fit
    import asyncio, json, actor, jsonschema
    with open(os.path.join(HERE, "..", ".actor", "dataset_schema.json"), encoding="utf-8") as f:
        schema = json.load(f)
    fields = schema["fields"]
    samples = [UBL, CII, PDF, PLAIN, S + "/05.01a-INVOICE_ubl.xml"]
    files = {f"https://x/{i}": p for i, p in enumerate(samples)}
    rows = []

    async def push(row, paid):
        rows.append(row)
        return True

    def fetch(url, path):
        with open(files[url], "rb") as a, open(path, "wb") as b:
            b.write(a.read())
    asyncio.run(actor.process([*files, "http://x/c.xml"], push, lambda t: None, fetch))
    assert len(rows) == 6
    for row in rows:
        jsonschema.Draft7Validator(fields).validate(row)
        assert set(row) <= set(fields["properties"])
    assert set(schema["views"]["overview"]["transformation"]["fields"]) <= set(fields["properties"])
