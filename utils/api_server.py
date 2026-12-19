import asyncio
import logging
import os
import webbrowser

import uvicorn


def run_api():
    port = int(os.environ.get("VOCAB_API_PORT", "8000"))
    url = f"http://localhost:{port}"

    class BrowserServer(uvicorn.Server):
        async def startup(self, sockets=None):
            await super().startup(sockets=sockets)
            if self.started:
                try:
                    opened = await asyncio.to_thread(webbrowser.open, url)
                except (OSError, webbrowser.Error) as error:
                    logging.getLogger("uvicorn.error").warning("Could not open %s: %s", url, error)
                else:
                    if not opened:
                        logging.getLogger("uvicorn.error").warning("Could not open %s in a browser.", url)

    config = uvicorn.Config("main:app", host="127.0.0.1", port=port)
    BrowserServer(config).run()
