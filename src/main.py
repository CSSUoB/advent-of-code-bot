import datetime
import json
import logging
import os
import time
import urllib.error
import urllib.request
from logging import Logger
from typing import Any, TypedDict

import discord
from discord.ext import bridge
from dotenv import load_dotenv

# py-cord does not set up logging itself, so do it here (same format discord.py used)
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)-8s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger: Logger = logging.getLogger("advent-of-code-bot")

load_dotenv()

TOKEN: str = os.getenv("DISCORD_TOKEN", "")
LEADERBOARD_ID: str = os.getenv("AOC_LEADERBOARD_ID", "")
COOKIE: str = os.getenv("AOC_COOKIE", "")
CURRENT_YEAR: int = int(os.getenv("CURRENT_YEAR", datetime.datetime.now().year))
CHANNEL_NAME: str = os.getenv("CHANNEL_NAME", "")

if not all([TOKEN, LEADERBOARD_ID, COOKIE, CHANNEL_NAME]):
    raise ValueError("One or more required environment variables are missing.")

# Advent Of Code request that you don't poll their API more often than once every 15 minutes
POLL_MINS = 15

# Discord messages are limited to 2000 characters. This also includes space for 6 '`' characters for a code block
MAX_MESSAGE_LEN = 2000 - 6

PLAYER_STR_FORMAT = "{rank:2}) {name:{name_pad}} ({points:{points_pad}}) {stars:{stars_pad}}* ({star_time})\n"
PLAYER_STR_FORMAT_DELTA = (
    "{rank:2}) {name:{name_pad}} ({delta_points:{delta_points_pad}}) {stars:{stars_pad}}* "
    "Δ mean: {delta_mean:{delta_mean_pad}} median: {delta_median:{delta_median_pad}}\n"
)
PLAYER_STR_FORMAT_DELTA_DAILY = (
    "{rank:2}) {name:{name_pad}} ({delta_points:{delta_points_pad}}) 2* Δ {delta:{delta_pad}}\n"
)
PLAYER_STR_FORMAT_NOPOINTS = "{rank:2}) {name:{name_pad}} {stars:{stars_pad}}* ({star_time})\n"
URL_STR_FORMAT = "https://adventofcode.com/{year}/leaderboard/private/view/{leaderboard_id}.json"

USER_AGENT = "github.com/CSSUoB/advent-of-code-bot by cssoc@cs.bham.ac.uk"


class DeltaStats(TypedDict):
    mean: int | None
    median: int | None
    score: int


# (name, local score, stars, last star timestamp, completion_day_level, member id, delta stats)
Player = tuple[str, int, int, int, dict[str, Any], int, DeltaStats]

# Commands get one of these, depending on whether they were used as a slash command or a ! command
CommandContext = bridge.BridgeExtContext | bridge.BridgeApplicationContext


class DailyDelta(TypedDict):
    player: Player
    score: int
    delta: int


players_cache: dict[int, tuple[float, list[Player]]] = {}


def get_url(year: int) -> str:
    return URL_STR_FORMAT.format(year=year, leaderboard_id=LEADERBOARD_ID)


def pretty_time(seconds: int | None) -> str:
    if not seconds:
        return "N/A"

    if seconds > 86400:
        return ">1d"

    hours, seconds = divmod(seconds, 3600)
    minutes, seconds = divmod(seconds, 60)

    parts = []
    if hours > 0:
        parts.append(f"{hours}h")
    if minutes > 0:
        parts.append(f"{minutes}m")
    if seconds > 0 or not parts:
        parts.append(f"{seconds}s")

    return "".join(parts)


def extract_delta_data(data: dict[str, Any]) -> dict[int, DeltaStats]:
    days: dict[int, list[tuple[int, int]]] = {i: [] for i in range(1, 26)}
    members: dict[int, DeltaStats] = {}

    for member in data["members"].values():
        delta_times = []
        member_id = member["id"]

        for day, day_data in member["completion_day_level"].items():
            if "2" in day_data:
                delta = day_data["2"]["get_star_ts"] - day_data["1"]["get_star_ts"]
                days[int(day)].append((member_id, delta))
                delta_times.append(delta)

        delta_times.sort()
        mean = sum(delta_times) // len(delta_times) if delta_times else None
        median = delta_times[len(delta_times) // 2] if delta_times else None
        members[member_id] = {"mean": mean, "median": median, "score": 0}

    for deltas in days.values():
        if not deltas:
            continue

        deltas.sort(key=lambda x: x[1])
        for rank, (member_id, _) in enumerate(deltas):
            score = len(data["members"]) - rank
            # multiply by two to make delta scores easier to compare to real scores
            members[member_id]["score"] += score * 2

    return members


def get_players(year: int = CURRENT_YEAR) -> list[Player]:
    global players_cache
    now = time.time()
    debug_msg = "Got Leaderboard From Cache"
    url = get_url(year)

    # If the cache is more than POLL_MINS old, refresh the cache, else use the cache
    if year not in players_cache or (now - players_cache[year][0]) > (60 * POLL_MINS):
        debug_msg = "Got Leaderboard Fresh"

        req = urllib.request.Request(url)
        req.add_header("Cookie", "session=" + COOKIE)
        req.add_header("User-Agent", USER_AGENT)

        try:
            page = urllib.request.urlopen(req).read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                players_cache[year] = (now, [])
                return []
            else:
                raise e

        data = json.loads(page)

        delta_data = extract_delta_data(data)
        # Extract the data from the JSON, it's a mess
        players: list[Player] = [
            (
                member["name"],
                member["local_score"],
                member["stars"],
                int(member["last_star_ts"]),
                member["completion_day_level"],
                member["id"],
                delta_data[member["id"]],
            )
            for member in data["members"].values()
        ]

        # Players that are anonymous have no name in the JSON, so give them a default name "Anon"
        for i, player in enumerate(players):
            if not player[0]:
                anon_name = "anon #" + str(player[5])
                players[i] = (
                    anon_name,
                    player[1],
                    player[2],
                    player[3],
                    player[4],
                    player[5],
                    player[6],
                )

        # Sort the table primarily by score, secondly by stars and finally by timestamp
        players.sort(key=lambda tup: tup[3])
        players.sort(key=lambda tup: tup[2], reverse=True)
        players.sort(key=lambda tup: tup[1], reverse=True)
        players_cache[year] = (now, players)

    logger.info(debug_msg + f" for year {year}")
    return players_cache[year][1]


async def send(context: CommandContext, content: str, *, ephemeral: bool = False) -> None:
    # Slash commands must answer the interaction; ! commands send a plain message as before
    if isinstance(context, bridge.BridgeApplicationContext):
        await context.respond(content, ephemeral=ephemeral)
    else:
        await context.send(content)


async def in_bot_channel(context: CommandContext) -> bool:
    # Only respond if used in a channel containing CHANNEL_NAME, otherwise say where to go
    # DM channels have no name, so they count as the wrong channel
    if CHANNEL_NAME in (getattr(context.channel, "name", None) or ""):
        return True

    channel = None
    if context.guild is not None:
        channel = discord.utils.find(lambda c: CHANNEL_NAME in c.name, context.guild.text_channels)
    where = channel.mention if channel is not None else f"#{CHANNEL_NAME}"
    await send(context, f"This bot only accepts commands from the channel: {where}", ephemeral=True)
    return False


async def output_leaderboard(context: CommandContext, leaderboard_lst: list[str], title: str | None = None) -> None:
    output_str = "" if title is None else title

    for player in leaderboard_lst:
        if len(output_str) + len(player) > MAX_MESSAGE_LEN:
            await send(context, f"```{output_str}```")
            output_str = ""
        output_str += player

    await send(context, f"```{output_str}```")


# Create the bot and specify to only look for messages starting with '!'
bot = bridge.Bot(intents=discord.Intents.all(), command_prefix="!")


@bot.event
async def on_ready() -> None:
    # py-cord registers the slash commands itself when it connects, so no manual sync is needed
    user_name = bot.user.name if bot.user is not None else "Bot"
    logger.info(f"{user_name} has connected to Discord")
    logger.info(f"Channels: {', '.join([str(guild.name) for guild in bot.guilds])}")


@bot.bridge_command(name="leaderboard")
async def leaderboard(
    context: CommandContext, num_players: int = 20, year: int = CURRENT_YEAR, delta: bool = False
) -> None:
    """Responds with the current leaderboard"""
    if not await in_bot_channel(context):
        return

    if num_players < 1:
        return

    logger.info("Leaderboard requested")
    # Fetching from AoC can take longer than the 3 seconds Discord allows for a slash command reply
    await context.defer()
    players = get_players(year)[:num_players]

    if len(players) == 0:
        await send(context, f"```Could not find a leaderboard for {year}```")
        return

    # Get string lengths for the format string
    max_name_len = len(max(players, key=lambda t: len(t[0]))[0])
    max_points_len = len(str(max(players, key=lambda t: t[1])[1]))
    max_stars_len = len(str(max(players, key=lambda t: t[2])[2]))

    max_delta_points_len = len(str(max(players, key=lambda t: t[6]["score"])[6]["score"]))
    max_delta_mean_len = len(
        pretty_time(
            max(
                players,
                key=lambda t: len(pretty_time(t[6]["mean"])) if t[6]["mean"] is not None else 0,
            )[6]["mean"]
        )
    )
    max_delta_median_len = len(
        pretty_time(
            max(
                players,
                key=lambda t: len(pretty_time(t[6]["median"])) if t[6]["median"] is not None else 0,
            )[6]["median"]
        )
    )

    ranking = []
    if not delta:
        for i, player in enumerate(players):
            if (
                player[2] != 0
                or datetime.datetime(CURRENT_YEAR, 12, 2) + datetime.timedelta(hours=5) > datetime.datetime.now()
            ):
                ranking.append(
                    PLAYER_STR_FORMAT.format(
                        rank=i + 1,
                        name=player[0],
                        name_pad=max_name_len,
                        points=player[1],
                        points_pad=max_points_len,
                        stars=player[2],
                        stars_pad=max_stars_len,
                        star_time=time.strftime("%H:%M %d/%m", time.localtime(player[3])),
                    )
                )
    else:
        players = players.copy()  # we don't want to mutate the original cached player list
        players.sort(key=lambda tup: tup[3])
        players.sort(key=lambda tup: tup[2], reverse=True)
        players.sort(key=lambda tup: tup[6]["score"], reverse=True)
        for i, player in enumerate(players):
            if player[6]["score"] == 0:  # minimum requirement for leaderboard is a gold star (score > 0)
                continue
            ranking.append(
                PLAYER_STR_FORMAT_DELTA.format(
                    rank=i + 1,
                    name=player[0],
                    name_pad=max_name_len,
                    delta_points=player[6]["score"],
                    delta_points_pad=max_delta_points_len,
                    stars=player[2],
                    stars_pad=max_stars_len,
                    delta_mean=pretty_time(player[6]["mean"]),
                    delta_mean_pad=max_delta_mean_len,
                    delta_median=pretty_time(player[6]["median"]),
                    delta_median_pad=max_delta_median_len,
                )
            )

    if not ranking:
        await send(context, f"```No one has completed any stars yet for {year}```")
        return

    await output_leaderboard(
        context=context, leaderboard_lst=ranking, title=f"{'Delta ' if delta else ''}Leaderboard for {year}:\n"
    )


@bot.bridge_command(name="rank")
async def rank(context: CommandContext, name: str, year: int = CURRENT_YEAR) -> None:
    """Responds with the current ranking of the supplied player"""
    if not await in_bot_channel(context):
        return

    logger.info(f"Rank requested for: {name}")
    await context.defer()
    players = get_players(year)

    # Get the player with the matching name (case-insensitive)
    matches = [(i, player) for i, player in enumerate(players) if player[0].upper() == name.upper()]
    if matches:
        # Assume there was only one match
        i, player = matches[0]
        result = "```"
        result += PLAYER_STR_FORMAT.format(
            rank=i + 1,
            name=player[0],
            name_pad=len(player[0]),
            points=player[1],
            points_pad=len(str(player[1])),
            stars=player[2],
            stars_pad=len(str(player[2])),
            star_time=time.strftime("%H:%M %d/%m", time.localtime(player[3])),
        )
        result += "```"
    else:
        result = "Whoops, it looks like I can't find that player, are you sure they're playing?"
    await send(context, result)


@bot.bridge_command(name="keen")
async def keen(context: CommandContext) -> None:
    """Responds with today's keenest bean"""
    if not await in_bot_channel(context):
        return
    logger.info("Keenest bean requested")

    await context.defer()
    all_players = get_players(CURRENT_YEAR)
    # Calculate the highest number of stars gained by anyone in the leaderboard
    max_stars = max(all_players, key=lambda t: t[2])[2]
    # Get list of players with max stars
    players = [(i, player) for i, player in enumerate(all_players) if player[2] == max_stars]

    # Find the first person who got the max stars
    i, player = min(players, key=lambda t: t[1][3])

    result = "```Today's keenest bean is:\n"
    result += PLAYER_STR_FORMAT.format(
        rank=i + 1,
        name=player[0],
        name_pad=len(player[0]),
        points=player[1],
        points_pad=len(str(player[1])),
        stars=player[2],
        stars_pad=len(str(player[2])),
        star_time=time.strftime("%H:%M %d/%m", time.localtime(player[3])),
    )
    result += "```"
    await send(context, result)


@bot.bridge_command(name="daily")
async def daily(context: CommandContext, day: str | None = None, year: int = CURRENT_YEAR, delta: bool = False) -> None:
    """Will give the daily leaderboard for specified day"""
    # The default day calculation cannot be in the function default value because the default
    # value is evaluated when the program is started, not when the function is called
    if day is None:
        # The default day is whatever day's challenge has just come out
        # So at 4.59AM UTC it will still show previous day's leaderboard
        day = str((datetime.datetime.today() - datetime.timedelta(hours=5)).day)

    if not await in_bot_channel(context):
        return

    logger.info(f"Daily leaderboard requested for day: {day} and year: {year}")
    await context.defer()
    players = get_players(year)

    ranking = []
    if not delta:
        # Goes through all the players checking if they have data for that day and if they do add to players_days
        players_day = [player for player in players if day in player[4]]

        # Players_day has all people who have finished one star for that day
        first_star = []
        second_star = []

        # Adds all the players which has stars the into respective lists
        for player_day in players_day:
            if "1" in player_day[4][day]:
                first_star.append((player_day[0], int(player_day[4][day]["1"]["get_star_ts"])))
            if "2" in player_day[4][day]:
                second_star.append((player_day[0], int(player_day[4][day]["2"]["get_star_ts"])))

        # Sorts the two lists on timestamps
        first_star.sort(key=lambda data: data[1])
        second_star.sort(key=lambda data: data[1])

        final_table = []

        # Adds all the people from first list
        for i, player in enumerate(first_star):
            final_table.append((player[0], (len(players) - i), player[1], 1))

        # Updates the list with all the people who got the second star and their score
        for i, player in enumerate(second_star):
            index = [i for i, item in enumerate(final_table) if item[0] == player[0]][0]
            to_change = final_table[index]
            final_table[index] = (
                to_change[0],
                (to_change[1] + (len(players) - i)),
                player[1],
                2,
            )

        # Sorts the table primarily by score, and secondly by timestamp
        final_table.sort(key=lambda data: data[2])
        final_table.sort(reverse=True, key=lambda data: data[1])

        if final_table:
            # Get string lengths for the format string
            max_name_len = len(max(final_table, key=lambda t: len(t[0]))[0])
            max_points_len = len(str(max(final_table, key=lambda t: t[1])[1]))
            max_stars_len = len(str(max(final_table, key=lambda t: t[3])[3]))

            for place, row in enumerate(final_table):
                ranking.append(
                    PLAYER_STR_FORMAT.format(
                        rank=place + 1,
                        name=row[0],
                        name_pad=max_name_len,
                        points=row[1],
                        points_pad=max_points_len,
                        stars=row[3],
                        stars_pad=max_stars_len,
                        star_time=time.strftime("%H:%M %d/%m", time.localtime(row[2])),
                    )
                )
    else:
        deltas: list[DailyDelta] = []
        for full_player in players:
            if day in full_player[4] and "2" in full_player[4][day]:
                deltas.append(
                    {
                        "player": full_player,
                        "score": 0,
                        "delta": int(full_player[4][day]["2"]["get_star_ts"])
                        - int(full_player[4][day]["1"]["get_star_ts"]),
                    }
                )

        deltas.sort(key=lambda data: data["delta"])
        for i, entry in enumerate(deltas):
            entry["score"] = (len(players) - i) * 2

        if deltas:
            max_name_len = len(max(deltas, key=lambda t: len(t["player"][0]))["player"][0])
            max_delta_points_len = len(str(max(deltas, key=lambda t: t["score"])["score"]))
            max_delta_time_len = len(str(max(deltas, key=lambda t: t["delta"])["delta"]))

            for place, entry in enumerate(deltas):
                ranking.append(
                    PLAYER_STR_FORMAT_DELTA_DAILY.format(
                        rank=place + 1,
                        name=entry["player"][0],
                        name_pad=max_name_len,
                        delta_points=entry["score"],
                        delta_points_pad=max_delta_points_len,
                        delta=pretty_time(entry["delta"]),
                        delta_pad=max_delta_time_len,
                    )
                )

    if not ranking:
        result = "```No Scores for this day yet```"
        await send(context, result)
    else:
        await output_leaderboard(
            context=context,
            leaderboard_lst=ranking,
            title=f"{'Delta ' if delta else ''}Leaderboard for {year}, day {day}:\n",
        )


@bot.bridge_command(name="stars")
async def stars(context: CommandContext, day: str | None = None, year: int = CURRENT_YEAR) -> None:
    """Will give the time of completion of each star for specified day"""
    # The default day calculation cannot be in the function default value because the default
    # value is evaluated when the program is started, not when the function is called
    if day is None:
        # The default day is whatever day's challenge has just come out
        # So at 4.59AM UTC it will still show previous day's leaderboard
        day = str((datetime.datetime.today() - datetime.timedelta(hours=5)).day)

    if not await in_bot_channel(context):
        return

    logger.info(f"Star time leaderboard requested for day: {day} and year: {year}")
    await context.defer()
    players = get_players(year)

    # Goes through all the players checking if they have data for that day and if they do adding to players_days
    players_day = [player for player in players if day in player[4]]

    # Players_day has all people who have finished one star for that day
    stars = []

    # Adds all stars achieved to the stars list
    for player_day in players_day:
        if "1" in player_day[4][day]:
            stars.append((player_day[0], int(player_day[4][day]["1"]["get_star_ts"]), "1"))
        if "2" in player_day[4][day]:
            stars.append((player_day[0], int(player_day[4][day]["2"]["get_star_ts"]), "2"))

    # Sorts the list on timestamps
    stars.sort(key=lambda data: data[1])

    final_table = []

    # Adds all the stars to the final list
    for i, player in enumerate(stars):
        final_table.append((player[0], (len(stars) - i), player[1], player[2]))

    # Sorts the table by timestamp
    final_table.sort(key=lambda data: data[2])

    # Outputs data
    if not final_table:
        result = "```No Scores for this day yet```"
        await send(context, result)
    else:
        # Get string lengths for the format string
        max_name_len = len(max(final_table, key=lambda t: len(t[0]))[0])
        max_points_len = len(str(max(final_table, key=lambda t: t[1])[1]))
        max_stars_len = len(str(max(final_table, key=lambda t: t[3])[3]))
        leaderboard = []
        for place, row in enumerate(final_table):
            leaderboard.append(
                PLAYER_STR_FORMAT_NOPOINTS.format(
                    rank=place + 1,
                    name=row[0],
                    name_pad=max_name_len,
                    points=row[1],
                    points_pad=max_points_len,
                    stars=row[3],
                    stars_pad=max_stars_len,
                    star_time=time.strftime("%H:%M %d/%m", time.localtime(row[2])),
                )
            )
        await output_leaderboard(context=context, leaderboard_lst=leaderboard, title=f"Stars for day {day}, {year}:\n")


bot.run(TOKEN)
