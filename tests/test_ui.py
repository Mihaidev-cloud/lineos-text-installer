import asyncio

import pytest


def test_app_starts_on_welcome_screen():
    pytest.importorskip("textual")
    from lineos_installer.ui.app import InstallerApp

    async def go():
        app = InstallerApp()
        async with app.run_test() as pilot:
            await pilot.pause()
            assert type(app.screen).__name__ == "WelcomeScreen"

    asyncio.run(go())
