"""Optional Playwright adapter for JavaScript rendered public pages."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from importlib import import_module
from urllib.parse import urlsplit

from app.infrastructure.research.public_web import (
    MAX_TEXT,
    PublicPage,
    PublicWebError,
    sanitize_public_text,
    validate_url_bounded,
)


async def fetch_rendered_page(url: str) -> PublicPage:
    try:
        playwright_api = import_module("playwright.async_api")
    except ImportError:
        raise PublicWebError("browser_runtime_unavailable") from None
    target = await validate_url_bounded(url)
    host = urlsplit(target).hostname
    if host is None:
        raise PublicWebError("invalid_public_url")
    addresses = {
        ipaddress.ip_address(row[4][0])
        for row in await asyncio.to_thread(
            socket.getaddrinfo, host, 443, type=socket.SOCK_STREAM
        )
    }
    if not addresses or any(not value.is_global for value in addresses):
        raise PublicWebError("private_network_blocked")
    async with playwright_api.async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        context = await browser.new_context(
            accept_downloads=False, java_script_enabled=True
        )
        page = await context.new_page()
        page.set_default_navigation_timeout(10_000)
        request_count = 0

        async def guard(route: object) -> None:
            nonlocal request_count
            request = route.request  # type: ignore[attr-defined]
            try:
                normalized = await validate_url_bounded(request.url)
                request_host = urlsplit(normalized).hostname
                request_count += 1
                if request_count > 30 or request_host is None:
                    await route.abort()  # type: ignore[attr-defined]
                    return
                resolved = {
                    ipaddress.ip_address(row[4][0])
                    for row in await asyncio.to_thread(
                        socket.getaddrinfo, request_host, 443, type=socket.SOCK_STREAM
                    )
                }
                if not resolved or any(not value.is_global for value in resolved):
                    await route.abort()  # type: ignore[attr-defined]
                    return
                await route.continue_()  # type: ignore[attr-defined]
            except (OSError, ValueError):
                await route.abort()  # type: ignore[attr-defined]

        await page.route("**/*", guard)
        try:
            response = await page.goto(
                target, wait_until="domcontentloaded", timeout=10_000
            )
            if response is None or response.status >= 400:
                raise PublicWebError("rendered_navigation_failed")
            await page.wait_for_timeout(800)
            final_url = await validate_url_bounded(page.url)
            text = sanitize_public_text(
                " ".join((await page.locator("body").inner_text(timeout=2_000)).split())
            )[:MAX_TEXT]
            if not text:
                raise PublicWebError("empty_rendered_page")
            language = (await page.locator("html").get_attribute("lang") or "und")[
                :8
            ].lower()
            return PublicPage(
                final_url,
                sanitize_public_text(await page.title())[:512] or "Untitled page",
                urlsplit(final_url).hostname or "Unknown",
                language,
                "text/html",
                text[:4000],
                {"text": text, "http_status": response.status, "rendered": True},
            )
        finally:
            await context.close()
            await browser.close()
