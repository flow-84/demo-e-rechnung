"""Small MCP server: lets an AI assistant check e-invoices in ONE folder, read-only."""
import os, pathlib
from mcp.server.fastmcp import FastMCP
import invoice

ROOT = pathlib.Path(os.environ.get("INVOICE_DIR", "/invoices")).resolve()
server = FastMCP("e-invoice-check")


def inside(name):
    path = (ROOT / name).resolve()
    if not path.is_relative_to(ROOT) or not path.is_file():
        raise ValueError("no such invoice in the shared folder")
    return path


@server.tool()
def list_invoices() -> list[str]:
    """List XML and PDF files in the shared invoice folder."""
    return sorted(str(p.relative_to(ROOT)) for p in ROOT.rglob("*")
                  if p.suffix.lower() in (".xml", ".pdf") and p.is_file() and p.resolve().is_relative_to(ROOT))


@server.tool()
def check_invoice(file: str) -> dict:
    """Check one XRechnung or ZUGFeRD file. Returns validity, broken rules and the invoice data."""
    path = inside(file)
    try:
        return invoice.check(str(path))
    except invoice.Unreadable as e:
        return invoice.failed(file, str(e))


if __name__ == "__main__":
    server.run()
