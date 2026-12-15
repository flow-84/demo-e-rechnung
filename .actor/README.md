# E-Rechnung Validator: XRechnung & ZUGFeRD to JSON

Is this e-invoice valid, and what is in it? Upload XRechnung XML or ZUGFeRD / Factur-X PDF files. You get one row per file: valid or not, the exact rule that failed, and the invoice data including line items. Export as JSON, CSV or Excel.

**Deutsch:** Prüft XRechnung und ZUGFeRD nach den Regeln der EN 16931 und der XRechnung, nennt die verletzte Regel und liefert alle Rechnungsdaten als Tabelle.

## What you get
- `valid`: true, false, or empty when the result is unclear (see limits)
- `errors` and `warnings` with rule number, for example `BR-DE-15`
- number, dates, seller, buyer, VAT ID, IBAN, net, tax, gross, currency, all line items

## Price
You pay only for invoices that were really checked. Unreadable files and failed downloads are free.

## Your data
Invoices are processed inside your own Apify run. Results are stored in your dataset under your account's retention settings. Invoice content and links are never written to the log, and nothing is sent to an AI model or any other service. Uploaded files stay in your Apify storage until you delete them.

## Limits
- Valid means the file follows the technical rules. It is not tax or legal advice and does not check whether the invoice is correct in substance.
- XRechnung Extension profile: failures are reported as unclear, because the validator used here rejects 2 of the 6 official examples.
- ZUGFeRD 1.0, scans and ordinary PDFs are reported as not readable.
- A MINIMUM or BASIC WL ZUGFeRD file can pass the technical check but does not count as a full e-invoice in Germany.

Validation by [Mustang](https://github.com/ZUGFeRD/mustangproject) (Apache-2.0). Built with AI coding agents and tested against the 72 official XRechnung standard and extension examples. Source: https://github.com/flow-84/demo-e-rechnung
