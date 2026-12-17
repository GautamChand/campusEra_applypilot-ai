#!/bin/bash
set -e

# Fix dbus
mkdir -p /run/dbus
dbus-daemon --config-file=/usr/share/dbus-1/system.conf --fork 2>/dev/null || true
echo "dbus: started"

# Clear lock files
rm -f /app/browser_data/SingletonLock /app/browser_data/SingletonSocket /app/browser_data/SingletonCookie
echo "locks: cleared"

# Test Playwright headed launch
export DISPLAY=:99
python3 -c "
import asyncio
from playwright.async_api import async_playwright

async def test():
    pw = await async_playwright().start()
    try:
        ctx = await pw.chromium.launch_persistent_context(
            user_data_dir='/tmp/test_profile',
            headless=False,
            viewport={'width': 1280, 'height': 800},
            args=['--no-sandbox', '--disable-gpu', '--disable-dev-shm-usage', '--disable-software-rasterizer'],
            ignore_default_args=['--enable-automation'],
        )
        page = await ctx.new_page()
        await page.goto('https://www.google.com')
        await asyncio.sleep(2)
        title = await page.title()
        print(f'SUCCESS: Page title = {title}')
        await ctx.close()
    except Exception as e:
        print(f'ERROR: {str(e)[:300]}')
    finally:
        await pw.stop()

asyncio.run(test())
"
