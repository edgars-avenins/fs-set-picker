from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from pathlib import Path

import discord
from discord import app_commands

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.discord_integration import analyze_screenshot, build_result_message


TOKEN_ENV = "DISCORD_BOT_TOKEN"
GUILD_ID_ENV = "DISCORD_GUILD_ID"
CROPS_DIR_ENV = "HR_DISCORD_CROPS_DIR"


def is_image_filename(name: str) -> bool:
    lowered = name.lower()
    return lowered.endswith(".png") or lowered.endswith(".jpg") or lowered.endswith(".jpeg") or lowered.endswith(".webp")


class HunterBot(discord.Client):
    def __init__(self) -> None:
        intents = discord.Intents.default()
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)

    async def setup_hook(self) -> None:
        guild_id_raw = os.environ.get(GUILD_ID_ENV, "").strip()
        if guild_id_raw:
            guild = discord.Object(id=int(guild_id_raw))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        else:
            await self.tree.sync()


client = HunterBot()


@client.tree.command(name="analyze_sets", description="Analyze a Hunt Royale set screenshot")
@app_commands.describe(screenshot="Upload a screenshot containing 1, 2, or 3 sets")
async def analyze_sets(interaction: discord.Interaction, screenshot: discord.Attachment) -> None:
    if not screenshot.filename or not is_image_filename(screenshot.filename):
        await interaction.response.send_message(
            "Please upload a PNG, JPG, JPEG, or WEBP screenshot.",
            ephemeral=True,
        )
        return

    await interaction.response.defer(thinking=True)

    crops_base_dir = Path(os.environ.get(CROPS_DIR_ENV, "data/crops_discord"))
    crops_base_dir.mkdir(parents=True, exist_ok=True)

    try:
        with tempfile.TemporaryDirectory(prefix="hr_discord_") as tmp_dir:
            temp_path = Path(tmp_dir) / screenshot.filename
            await screenshot.save(temp_path)

            result = await asyncio.to_thread(
                analyze_screenshot,
                screenshot_path=temp_path,
                crops_base_dir=crops_base_dir,
            )

            message = build_result_message(result, low_conf_threshold=75.0)

            files: list[discord.File] = []
            overlay_path = result.run_dir / "full_tiles" / "debug_overlay.png"
            if overlay_path.exists():
                files.append(discord.File(overlay_path, filename="debug_overlay.png"))

            await interaction.followup.send(
                content=message,
                files=files,
            )

    except Exception as exc:
        await interaction.followup.send(
            f"Analysis failed:\n```text\n{exc}\n```"
        )


def main() -> int:
    token = os.environ.get(TOKEN_ENV, "").strip()
    if not token:
        print(f"Missing required environment variable: {TOKEN_ENV}")
        return 1

    client.run(token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())