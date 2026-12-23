import asyncio
import logging
import sqlite3
from contextlib import closing, suppress
from pathlib import Path

from dotenv import dotenv_values
from dotenv.parser import parse_stream
from telethon import TelegramClient, errors, functions, types
from telethon.crypto import AuthKey
from telethon.sessions import MemorySession


def _page(mode: str, title: str, posts: list[dict], size: int) -> dict:
    return {
        "mode": mode,
        "title": title,
        "username": "fastnewsdev",
        "posts": posts[:size],
        "next_before": posts[size - 1]["id"] if len(posts) > size else 0,
    }


class DemoInbox:
    async def get_posts(self, before: int = 0) -> dict:
        fixtures = (
            (108, "Телеграм внутри Телеграма запустился. В каком из них мы нажали «Открыть»?", 941, ""),
            (107, "Кнопка «Назад» кидает во внешний Телеграм. Это не баг, это выход из рекурсии.", 827, ""),
            (106, "Не открывайте скриншот на весь экран: добавится третий слой Телеграма.", 713, "Фото"),
            (105, "Ускорили запуск: теперь мини-приложение тормозит только после приветствия.", 602, ""),
            (104, "Внутри включили тёмную тему. Внешний Телеграм думает, что мы выключили свет.", 574, ""),
            (103, "На стендапе запретили третий Телеграм. На ретро выясним, кто его уже вложил.", 486, ""),
            (102, "Кнопка «Обновить ленту» работает. Кнопку «Обновить себя» отложили до следующего спринта.", 391, ""),
            (101, "AG2gram вышел в демо. Это учебная тревога: ни одно уведомление не пострадало.", 247, ""),
        )
        posts = [
            {"id": post_id, "text": text, "date": f"11 дек · 14:{post_id - 76:02d}", "views": views, "media": media}
            for post_id, text, views, media in fixtures
            if before == 0 or post_id < before
        ]
        return _page("demo", "AG2gram · Демо", posts, 3)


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
    if any(path.with_name(path.name + suffix).exists() for suffix in ("-wal", "-journal")):
        raise ValueError("Сессия Telegram используется")
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro&immutable=1", uri=True)) as db:
        row = db.execute("SELECT dc_id, server_address, port, auth_key FROM sessions").fetchone()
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


async def _resolve_channel(client: TelegramClient) -> tuple[types.InputPeerChannel, str]:
    username = "fastnewsdev"
    result = await client(functions.contacts.ResolveUsernameRequest(username))
    if isinstance(result, types.contacts.ResolvedPeer) and isinstance(result.peer, types.PeerChannel):
        for chat in result.chats:
            if (
                isinstance(chat, types.Channel)
                and chat.id == result.peer.channel_id
                and chat.broadcast
                and not chat.min
                and chat.access_hash is not None
                and (chat.username or "").casefold() == username
            ):
                return types.InputPeerChannel(chat.id, chat.access_hash), chat.title
    raise RuntimeError("Канал недоступен")


def _format_post(message: types.Message) -> dict:
    months = ("янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек")
    date = message.date
    if isinstance(message.media, types.MessageMediaPhoto):
        media = "Фото"
    elif isinstance(message.media, types.MessageMediaDocument):
        media = "Файл"
    elif message.media is None or isinstance(message.media, (types.MessageMediaEmpty, types.MessageMediaWebPage)):
        media = ""
    else:
        media = "Вложение"
    return {
        "id": message.id,
        "text": message.message or "",
        "date": f"{date.day} {months[date.month - 1]} · {date:%H:%M}" if date else "",
        "views": message.views or 0,
        "media": media,
    }


async def _disconnect(client: TelegramClient) -> None:
    # Telethon also supports synchronous disconnect outside a running loop.
    pending = client.disconnect()
    if pending is not None:
        await pending


class LiveInbox:
    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._client: TelegramClient | None = None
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
            except (OSError, TypeError, ValueError, RuntimeError, sqlite3.Error, errors.RPCError):
                # Never surface session details or raw provider errors to the host.
                raise RuntimeError("Не удалось подключиться к Telegram с сохранённой сессией") from None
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
                raise RuntimeError("Не удалось закрыть подключение к Telegram") from None

    async def get_posts(self, before: int = 0) -> dict:
        async with self._lock:
            client = self._client
            if client is None:
                raise RuntimeError("Telegram не подключён")
            try:
                peer, title = await _resolve_channel(client)
                posts = []
                cursor = before
                # The seventh post is only used to determine whether there is another page.
                while len(posts) < 7:
                    messages = await client.get_messages(peer, limit=7 - len(posts), offset_id=cursor)
                    if not isinstance(messages, list) or not messages:
                        break
                    posts.extend(_format_post(message) for message in messages if isinstance(message, types.Message))
                    cursor = messages[-1].id
                return _page("live", title, posts, 6)
            except (OSError, ValueError, OverflowError, RuntimeError, errors.RPCError):
                raise RuntimeError("Не удалось загрузить ленту Telegram") from None
