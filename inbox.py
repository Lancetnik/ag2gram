import asyncio
import logging
import sqlite3
from base64 import b64encode
from contextlib import closing, suppress
from io import BytesIO
from pathlib import Path

from dotenv import dotenv_values
from dotenv.parser import parse_stream
from telethon import TelegramClient, errors, functions, types
from telethon.crypto import AuthKey
from telethon.sessions import MemorySession


def _page(mode: str, title: str, posts: list[dict], *, has_more: bool) -> dict:
    return {
        "mode": mode,
        "title": title,
        "username": "fastnewsdev",
        "posts": posts,
        "next_before": posts[-1]["id"] if has_more else 0,
    }


class DemoInbox:
    async def get_posts(self, before: int = 0) -> dict:
        fixtures = (
            (
                108,
                "Телеграм внутри Телеграма\n\nТеперь можно читать канал, не выходя из канала. Какой из двух Телеграмов закрывать первым, пока не решили.",
                941,
                "",
            ),
            (
                107,
                "Кнопка «Назад» кидает во внешний Телеграм. Это не баг, это выход из рекурсии.",
                827,
                "",
            ),
            (
                106,
                "Не открывайте скриншот на весь экран: добавится третий слой Телеграма.",
                713,
                "Фото",
            ),
            (
                105,
                "Ускорили запуск MCP Apps: теперь мини-приложение тормозит только после приветствия.",
                602,
                "",
            ),
            (
                104,
                "В MCP Apps включили тёмную тему. Внешний Телеграм думает, что мы выключили свет.",
                574,
                "",
            ),
            (
                103,
                "На стендапе запретили третий Телеграм. На ретро выясним, кто его уже вложил.",
                486,
                "",
            ),
            (
                102,
                "Кнопка «Обновить ленту» работает. Кнопку «Обновить себя» отложили до следующего спринта.",
                391,
                "",
            ),
            (
                101,
                "AG2gram вышел в демо с MCP Apps. Это учебная тревога: ни одно уведомление не пострадало.",
                247,
                "",
            ),
        )
        posts = [
            {
                "id": post_id,
                "text": text,
                "date": f"{11 if post_id >= 105 else 10} декабря · 14:{post_id - 76:02d}",
                "views": views,
                "media": media,
                "reactions": [["🔥", post_id - 83], ["❤️", 8], ["👍", 2]],
            }
            for post_id, text, views, media in fixtures
            if before == 0 or post_id < before
        ]
        if posts and posts[0]["id"] == 108:
            posts[0].update(
                entities=[{"offset": 0, "length": 25, "kind": "bold"}],
                preview={
                    "site": "GitHub",
                    "title": "Lancetnik/ag2gram",
                    "url": "https://github.com/Lancetnik/ag2gram",
                },
            )
        return _page("demo", "AG2gram · Демо", posts[:3], has_more=len(posts) > 3)


class _SilentLogger(logging.Logger):
    def getChild(self, suffix: str) -> logging.Logger:
        return self


def _make_client(directory: Path) -> TelegramClient:
    env_path = directory / ".env"
    # Reject malformed input before dotenv_values can log a parser warning.
    with env_path.open(encoding="utf-8") as stream:
        if any(binding.error for binding in parse_stream(stream)):
            raise ValueError("Некорректная конфигурация Telegram")
    config = dotenv_values(env_path, interpolate=False)
    api_id = int(config.get("TG_API_ID") or "0")
    api_hash = config.get("TG_API_HASH")
    if api_id <= 0 or not api_hash:
        raise ValueError("Не настроен доступ к Telegram")

    path = (directory / "session.session").resolve(strict=True)
    # Immutable SQLite access cannot create sidecars or replay a journal. Use a
    # clean, inactive session file; do not silently read past pending writes.
    if any(
        path.with_name(path.name + suffix).exists() for suffix in ("-wal", "-journal")
    ):
        raise ValueError("Сессия Telegram используется")
    with closing(
        sqlite3.connect(f"{path.as_uri()}?mode=ro&immutable=1", uri=True)
    ) as db:
        row = db.execute(
            "SELECT dc_id, server_address, port, auth_key FROM sessions"
        ).fetchone()
    if row is None or not isinstance(row[3], bytes) or len(row[3]) != 256:
        raise ValueError("Нет действующей сессии Telegram")

    dc_id, address, port, key = row
    session = MemorySession()
    session.set_dc(dc_id, address, port)
    session.auth_key = AuthKey(key)
    logger = _SilentLogger("ag2gram.telethon")
    logger.disabled = True
    return TelegramClient(
        session,
        api_id,
        api_hash,
        use_ipv6=":" in address,
        receive_updates=False,
        auto_reconnect=False,
        connection_retries=0,
        request_retries=0,
        flood_sleep_threshold=0,
        base_logger=logger,
    )


async def _resolve_channel(client: TelegramClient) -> types.Channel:
    username = "fastnewsdev"
    result = await client(functions.contacts.ResolveUsernameRequest(username))
    if isinstance(result, types.contacts.ResolvedPeer) and isinstance(
        result.peer, types.PeerChannel
    ):
        for chat in result.chats:
            if (
                isinstance(chat, types.Channel)
                and chat.id == result.peer.channel_id
                and chat.broadcast
                and not chat.min
                and chat.access_hash is not None
                and (chat.username or "").casefold() == username
            ):
                return chat
    raise RuntimeError("Канал недоступен")


def _jpeg(data: object) -> str | None:
    if (
        isinstance(data, bytes)
        and data.startswith(b"\xff\xd8")
        and len(data) <= 64 * 1024
    ):
        return "data:image/jpeg;base64," + b64encode(data).decode("ascii")
    return None


async def _channel_info(client: TelegramClient, channel: types.Channel) -> dict:
    info: dict = {"subscribers": channel.participants_count}
    # Decoration is optional: still serve history if the thumbnail or pin is unavailable.
    with suppress(OSError, errors.RPCError, ValueError):
        avatar = BytesIO()
        await client.download_profile_photo(channel, avatar, download_big=False)
        info["avatar"] = _jpeg(avatar.getvalue())
    with suppress(OSError, errors.RPCError, ValueError):
        if channel.access_hash is None:
            return info
        peer = types.InputChannel(channel.id, channel.access_hash)
        result = await client(functions.channels.GetFullChannelRequest(peer))
        if isinstance(result, types.messages.ChatFull) and isinstance(
            result.full_chat, types.ChannelFull
        ):
            info["subscribers"] = (
                result.full_chat.participants_count or channel.participants_count
            )
            if pin_id := result.full_chat.pinned_msg_id:
                pin = await client.get_messages(channel, ids=pin_id)
                if isinstance(pin, types.Message) and pin.message:
                    info["pin"] = {"id": pin.id, "text": pin.message[:140]}
    return info


def _entities(message: types.Message) -> list[dict]:
    # Telegram and JS both count UTF-16 code units. Do not slice the text in Python.
    kinds = {
        types.MessageEntityBold: "bold",
        types.MessageEntityItalic: "italic",
        types.MessageEntityCode: "code",
        types.MessageEntityPre: "code",
        types.MessageEntityUrl: "link",
        types.MessageEntityTextUrl: "link",
    }
    return [
        {
            "offset": e.offset,
            "length": e.length,
            "kind": kinds[type(e)],
            "url": e.url if isinstance(e, types.MessageEntityTextUrl) else None,
        }
        for e in message.entities or []
        if type(e) in kinds
    ]


def _reactions(message: types.Message) -> list[list]:
    reactions = []
    for result in message.reactions.results if message.reactions else []:
        if isinstance(result.reaction, types.ReactionEmoji):
            reactions.append([result.reaction.emoticon, result.count])
        elif isinstance(result.reaction, types.ReactionPaid):
            reactions.append(["⭐", result.count])
    return reactions


async def _format_post(client: TelegramClient, message: types.Message) -> dict:
    post = {
        "id": message.id,
        "text": message.message or "",
        "entities": _entities(message),
        "timestamp": int(message.date.timestamp()) if message.date else None,
        "views": message.views or 0,
        "reactions": _reactions(message),
    }
    if message.replies and message.replies.comments:
        post.update(
            comments=message.replies.replies, lastComment=message.replies.max_id
        )
    media = message.media
    photo = None
    if isinstance(media, types.MessageMediaWebPage) and isinstance(
        media.webpage, types.WebPage
    ):
        web = media.webpage
        post["preview"] = {
            "url": web.url,
            "site": web.site_name,
            "title": web.title,
            "description": web.description,
        }
        if not web.document:
            photo = web.photo
    elif isinstance(media, types.MessageMediaPhoto):
        photo = media.photo
        post["media"] = "Фото"
    elif isinstance(media, types.MessageMediaDocument):
        post["media"] = "Файл"
    elif media and not isinstance(
        media, (types.MessageMediaEmpty, types.MessageMediaWebPage)
    ):
        post["media"] = "Вложение"

    # Only small Telegram-hosted photo renditions; never fetch URLs from posts.
    if isinstance(photo, types.Photo):
        thumb = next(
            (
                s
                for s in photo.sizes
                if isinstance(s, types.PhotoSize) and s.type == "m" and s.size <= 65536
            ),
            None,
        )
        if thumb:
            with suppress(OSError, ValueError, errors.RPCError):
                data = BytesIO()
                await client.download_media(message, data, thumb=thumb)
                image = _jpeg(data.getvalue())
                if image:
                    post["image"] = {"src": image, "width": thumb.w, "height": thumb.h}
    return post


async def _disconnect(client: TelegramClient) -> None:
    # Telethon also supports synchronous disconnect outside a running loop.
    pending = client.disconnect()
    if pending is not None:
        await pending


class LiveInbox:
    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._client: TelegramClient | None = None
        self._channel: types.Channel | None = None
        self._lock = asyncio.Lock()
        self.owner_id: int

    async def connect(self) -> None:
        async with self._lock:
            if self._client is not None:
                return
            client = None
            try:
                client = _make_client(self._directory)
                await client.connect()
                owner = await client.get_me()
                if not isinstance(owner, types.User):
                    raise TypeError("Missing Telegram authorization")
                self.owner_id = owner.id
                self._client = client
            except (
                OSError,
                TypeError,
                ValueError,
                RuntimeError,
                sqlite3.Error,
                errors.RPCError,
            ):
                # Never surface session details or raw provider errors to the host.
                raise RuntimeError(
                    "Не удалось подключиться к Telegram с сохранённой сессией"
                ) from None
            finally:
                if client is not None and self._client is None:
                    with suppress(OSError, RuntimeError, errors.RPCError):
                        await _disconnect(client)

    async def disconnect(self) -> None:
        async with self._lock:
            client, self._client = self._client, None
            if client is None:
                return
            try:
                await _disconnect(client)
            except (OSError, RuntimeError, errors.RPCError):
                raise RuntimeError(
                    "Не удалось закрыть подключение к Telegram"
                ) from None

    async def get_posts(self, before: int = 0, query: str = "") -> dict:
        async with self._lock:
            client = self._client
            if client is None:
                raise RuntimeError("Telegram не подключён")
            try:
                if self._channel is None or (not before and not query):
                    self._channel = await _resolve_channel(client)
                channel = self._channel
                if query:
                    term = query.strip()
                    if not term or len(term) > 100:
                        raise ValueError("Invalid query")
                    matches = await client.get_messages(channel, search=term, limit=13)
                    if not isinstance(matches, list):
                        raise ValueError("Invalid search result")
                    found = [m for m in matches if isinstance(m, types.Message)]
                    content = await asyncio.gather(
                        *(_format_post(client, m) for m in found[:12])
                    )
                    return _page(
                        "live", channel.title, content, has_more=len(found) > 12
                    )
                posts = []
                cursor = before
                # The seventh post is only used to determine whether there is another page.
                while len(posts) < 7:
                    messages = await client.get_messages(
                        channel, limit=7 - len(posts), offset_id=cursor
                    )
                    if not isinstance(messages, list) or not messages:
                        break
                    posts.extend(
                        message
                        for message in messages
                        if isinstance(message, types.Message)
                    )
                    cursor = messages[-1].id
                content = await asyncio.gather(
                    *(_format_post(client, m) for m in posts[:6])
                )
                page = _page("live", channel.title, content, has_more=len(posts) > 6)
                if not before:
                    page.update(await _channel_info(client, channel))
                return page
            except (OSError, ValueError, OverflowError, RuntimeError, errors.RPCError):
                raise RuntimeError("Не удалось загрузить ленту Telegram") from None
