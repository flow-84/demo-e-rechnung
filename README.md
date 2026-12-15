# Check XRechnung and ZUGFeRD invoices

Demo project, not client work. Built with AI coding agents.

Reads XRechnung (UBL and CII) and ZUGFeRD 2 / Factur-X PDFs, checks them against the EN 16931 and XRechnung rules, and returns the data as JSON plus a CSV for Excel. Ordinary PDFs are recognised as *not* being e-invoices.

    docker build -t e-rechnung .
    docker run --rm --network none -v "$PWD:/auftrag" e-rechnung python3 invoice.py --csv result.csv invoice.xml invoice.pdf

It runs without network access, so invoices never leave your machine.

## Use it from an AI assistant
`mcp_server.py` is a small read-only MCP server with two tools, `list_invoices` and `check_invoice`. It only sees one folder.

    docker build -f mcp.Dockerfile -t e-rechnung-mcp .
    docker run --rm -i --network none -v "$PWD/test/samples:/invoices:ro" e-rechnung-mcp

`test/mcp_e2e.py` talks to it like a real client and checks that files outside the folder are refused.

## Test
`docker run --rm --network none -v "$PWD:/auftrag" e-rechnung python3 -m pytest -q -p no:cacheprovider test`

Checked on 15 December 2026 against the 72 official standard and extension examples (XRechnung 3.0.2, release 2026-08-31): 66 of 66 standard files pass. Of the 6 extension files 4 pass and 2 are reported as *unclear* (`"valid": null`), because the validator applies rules there that do not fit.

## Limits
- "Valid" means technically valid. It is no tax or legal advice.
- No ZUGFeRD 1.0, no scans.

## Credits
Validation: [Mustang](https://github.com/ZUGFeRD/mustangproject), Apache-2.0. Samples: [XRechnung test suite](https://github.com/itplr-kosit/xrechnung-testsuite) and Mustang, both Apache-2.0.
`.actor/` and `actor.py` run the same check on Apify.
