"""Apify Actor around invoice.py. Logs counts only, never invoice content or links."""
import asyncio, os, tempfile, urllib.parse, urllib.request
import invoice

EVENT = "invoice-checked"


class HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            raise invoice.Unreadable("link redirects away from https")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url, path):
    with urllib.request.build_opener(HttpsOnly).open(url, timeout=60) as r, open(path, "wb") as f:
        size = 0
        while chunk := r.read(65536):
            size += len(chunk)
            if size > invoice.MAX_BYTES:
                raise invoice.Unreadable("file is larger than 20 MB")
            f.write(chunk)


async def process(urls, push, log, fetch=download):
    """push(row, paid) stores a row and returns False when the user's spending limit is reached."""
    for i, url in enumerate(urls, 1):
        name = os.path.basename(urllib.parse.unquote(urllib.parse.urlsplit(url).path)) or f"file-{i}"
        paid = False
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "in")
            try:
                if not url.startswith("https://"):
                    raise invoice.Unreadable("only https links are accepted")
                await asyncio.to_thread(fetch, url, path)
                row, paid = await asyncio.to_thread(invoice.check, path, name), True
            except invoice.Unreadable as e:
                row = invoice.failed(name, str(e))
            except OSError:
                row = invoice.failed(name, "file could not be downloaded")
            except Exception as e:  # the message could repeat invoice content
                log(f"file {i}: internal error {type(e).__name__}")
                row = invoice.failed(name, "could not be checked, not charged")
        log(f"file {i} of {len(urls)} done")
        if not await push(row, paid):
            log("spending limit reached, stopping")
            return


async def main():
    from apify import Actor
    async with Actor:
        urls = (await Actor.get_input() or {}).get("files") or []
        if not urls:
            await Actor.fail(status_message="No files given")
            return

        async def push(row, paid):
            if not paid:
                await Actor.push_data(row)
                return True
            r = await Actor.push_data(row, EVENT)
            return not (r and r.event_charge_limit_reached)
        await process(urls, push, Actor.log.info)


if __name__ == "__main__":
    asyncio.run(main())
