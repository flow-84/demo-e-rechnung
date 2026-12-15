"""Talks to the real server over stdio like an AI client does."""
import asyncio, json, os, sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

S = "/auftrag/test/samples"


async def main():
    p = StdioServerParameters(command=sys.executable, args=["/auftrag/mcp_server.py"], env={**os.environ, "INVOICE_DIR": S, "PYTHONDONTWRITEBYTECODE": "1"})
    async with stdio_client(p) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        assert {t.name for t in (await s.list_tools()).tools} == {"list_invoices", "check_invoice"}
        print("ok  client finds both tools")
        files = await s.call_tool("list_invoices", {})
        assert "MustangBeispiel20221026.pdf" in str(files.content)
        print("ok  invoices in the folder are listed")
        res = await s.call_tool("check_invoice", {"file": "MustangBeispiel20221026.pdf"})
        d = json.loads(res.content[0].text)
        assert d["valid"] and d["number"] == "RE1001"
        print("ok  invoice RE1001 is checked and valid")
        bad = await s.call_tool("check_invoice", {"file": "../../invoice.py"})
        assert bad.isError and "no such invoice" in str(bad.content)
        print("ok  files outside the folder are refused")

asyncio.run(main())
