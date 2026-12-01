# advent-of-code-bot [![Lint](https://github.com/CSSUoB/advent-of-code-bot/actions/workflows/lint.yml/badge.svg)](https://github.com/CSSUoB/advent-of-code-bot/actions/workflows/lint.yml)
A simple Discord bot for Advent Of Code

## Getting started

### Setup

You'll need to create a discord bot of your own in the [Discord Developer Portal](https://discord.com/developers/applications) with View Channels and Read Messages permissions. It's also handy if you have an empty server (or "guild") for you to test in. This section of [this guide](https://realpython.com/how-to-make-a-discord-bot-python/#how-to-make-a-discord-bot-in-the-developer-portal) may be helpful to set that up.

You'll need to set three environment variables:
* DISCORD TOKEN -> The Discord token for the bot you created (Available on your bot page in the developer portal)
* AOC_LEADERBOARD_ID -> The leaderboard ID of your private leaderboard
* AOC_COOKIE -> Your Advent Of Code session cookie so the bot has permission to view your private leaderboard (You can extract this from your web browser after signing in to AoC)
* CHANNEL_NAME -> The name of the channel the bot should respond to requests in
* CURRENT_YEAR -> The default year to request

You can put these in a .env file in the repo directory as it uses dotenv (See [here](https://pypi.org/project/python-dotenv/) for usage) so you don't have to keep them in your environment

### Starting the bot

#### Using Docker
    docker compose up --build

#### Manually

Install [uv](https://docs.astral.sh/uv/), then run the main file (uv installs the dependencies, and Python 3.12 to 3.14 if needed):

    uv run src/main.py

## Contributions

In short, patches welcome.

If you raise a PR, I'll test it, give some feedback and then (eventually) merge it.

Code is checked with [ruff](https://docs.astral.sh/ruff/) (lint and format, line length 120) and [mypy](https://mypy-lang.org/) (strict). GitHub Actions runs these on every PR. To run them locally:

    uv run ruff check
    uv run ruff format
    uv run mypy

