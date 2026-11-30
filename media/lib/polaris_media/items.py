"""The common shape of one "continue watching" entry."""
import math

from .util import small, text


def make(item_id, kind, name, series, season, episode, year, genres, description,
         position, duration, per_second, last_played, backdrop, thumbnail):
    """`position` and `duration` are server units, `per_second` of them per second.

    `backdrop` and `thumbnail` are image requests (list of (path, query), tried in
    order); the refresh turns them into local files.
    """
    name = text(name)
    is_episode = kind == "episode"
    title, subtitle, episode_title = name, "", ""
    season = small(season) if is_episode else None
    episode = small(episode) if is_episode else None
    if is_episode:
        episode_title = name
        title = text(series) or name
        number = ":".join(part for part in (
            "" if season is None else f"S{season}",
            "" if episode is None else f"E{episode}") if part)
        subtitle = " · ".join(p for p in (number, name if title != name else "") if p)
    progress, left, total = 0.0, 0, 0
    if duration:
        position = min(position or 0, duration)
        progress = round(position / duration, 4)
        total = min(math.ceil(duration / per_second / 60), 100_000)
        left = min(math.ceil((duration - position) / per_second / 60), 100_000)
    return {
        "itemId": item_id, "type": kind, "title": title, "subtitle": subtitle,
        "season": season, "episode": episode, "episodeTitle": episode_title,
        "year": small(year, 1800, 3000),
        "genres": [g for g in (text(g, 60) for g in genres[:8]) if g],
        "description": text(description, 2000),
        "progress": progress, "minutesLeft": left, "durationMinutes": total,
        "lastPlayed": last_played if 0 <= last_played < 1 << 40 else 0,
        "images": {"backdrop": backdrop, "thumbnail": thumbnail},
    }
