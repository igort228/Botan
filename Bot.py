import asyncio
import hashlib
import os
from typing import Dict, Set

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    LinkPreviewOptions,
    Message,
)

BOT_TOKEN = os.getenv("BOT_TOKEN", "9064182806:AAFiWmgPXR5yh5qVOzE-kZEKgOF3KjD5fWs")


class FunnelStates(StatesGroup):
    gift_intro = State()
    stage1 = State()
    stage2 = State()
    subscribe_wait_1 = State()
    subscribe_wait_2 = State()
    done = State()


# Хранилище хэшей фото в памяти (для продакшена лучше перенести в SQLite/Redis)
USER_PHOTO_HASHES: Dict[int, Set[str]] = {}
# Буфер для дедупликации внутри одного media_group
ALBUM_LOCKS: Dict[str, asyncio.Lock] = {}
ALBUM_SEEN: Dict[str, Set[str]] = {}


def get_user_name(message: Message | CallbackQuery) -> str:
    user = message.from_user
    if not user:
        return "друг"
    return user.first_name or user.username or "друг"


def kb_main() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="⭐ Купить", callback_data="buy"),
                InlineKeyboardButton(text="🎁 Подарок", callback_data="gift"),
            ]
        ]
    )


def kb_back_only() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Назад", callback_data="back_main")]
        ]
    )


def kb_gift_intro() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🚀 Продолжить", callback_data="stage1_start")],
            [InlineKeyboardButton(text="❌ Вернуться", callback_data="back_main")],
        ]
    )


def main_menu_text(name: str) -> str:
    return f"👋 Приветствую {name} !\n\n👇 Выбери, что тебе нужно:"


def buy_text(name: str) -> str:
    return (
        f'{name} ,Купить исклюзивные фулы можно @plop77_platno\n'
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "Цена от — 15 ⭐\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        'Но также можно получить бесплатно 3 видео , для этого выполни задания в разделе  " 🎁 бесплатно "'
    )


def gift_intro_text() -> str:
    return (
        "<b>🎁 Получение бесплатных видео</b>\n\n"
        "Чтобы открыть доступ к видео, выполни пару шагов.\n\n"
        "Подпишись на канал: https://t.me/+gvK6zHK5olFmNTMy"
    )


def stage1_text() -> str:
    return (
        "📌 Этап 1 из 3\n\n"
        "Напиши 10 комментариев под тик токами на тему брат и сестра или актаву2012 \n\n"
        "📝 Твой текст:\n"
        "Заслуживает внимания  plop77\n"
        "Не благодарите видел у plop77\n\n"
        "📸 Сделай скриншоты этих комментариев и отправь их сюда.\n\n"
        "❗️ ВАЖНО: На скриншоте должен быть виден лайк, который ты поставил на свой комментарий!"
    )


def stage2_text() -> str:
    return (
        "📌 Этап 2 из 3\n\n"
        "Найди 5 комментов («где найти?», «где посмотреть», «скиньте»).\n"
        "Ответь на них и лайкни свой комментарий.\n\n"
        "📝 Твой текст:\n"
        "не зря plop77 \n"
        "Видел у plop77\n"
        "Скинул plop77\n\n"
        "📸 Отправь ровно 5 скриншотов.\n\n"
        "❗️ ВАЖНО: На каждом скриншоте должен быть виден лайк, который ты поставил на свой ответ!"
    )


def subscribe_text() -> str:
    return (
        "<b>✅ Второй  этап завершен!</b>\n\n"
        "Теперь подпишись на эти каналы ниже:\n\n"
        "https://t.me/+6aOlzfjZm31jZDBi\n\n"
        "https://t.me/+nFXyyxIN8v9iNWYy\n\n"
        "https://t.me/+QP8MgyBtynVhNGUy\n\n"
        "https://t.me/+RXvVE7-f43xmZWYy\n\n"
        "И на канал <b>@plop77</b>\n\n"
        "Как все сделаешь, напиши \n"
        '"Подписался"'
    )


def subscribe_retry_text() -> str:
    return (
        "<b>Стой❗Ты не подписался на каналы. 😡</b>\n\n"
        "https://t.me/+QP8MgyBtynVhNGUy\n\n"
        "https://t.me/+RXvVE7-f43xmZWYy\n\n"
        "Как все сделаешь, напиши \n"
        '"Подписался"'
    )


def final_text() -> str:
    return (
        "🎉 Все задания выполнены!\n\n"
        "⏳ Проверка займет 1–2 часа.\n"
        "После проверки бот автоматически добавит тебя в канал."
    )


dp = Dispatcher(storage=MemoryStorage())


@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext) -> None:
    await state.clear()
    name = get_user_name(message)
    await message.answer(main_menu_text(name), reply_markup=kb_main())


@dp.callback_query(F.data == "back_main")
async def cb_back_main(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    name = get_user_name(callback)
    await callback.message.answer(main_menu_text(name), reply_markup=kb_main())
    await callback.answer()


@dp.callback_query(F.data == "buy")
async def cb_buy(callback: CallbackQuery) -> None:
    name = get_user_name(callback)
    await callback.message.answer(buy_text(name), reply_markup=kb_back_only())
    await callback.answer()


@dp.callback_query(F.data == "gift")
async def cb_gift(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(FunnelStates.gift_intro)
    await callback.message.answer(
        gift_intro_text(),
        reply_markup=kb_gift_intro(),
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )
    await callback.answer()


@dp.callback_query(F.data == "stage1_start")
async def cb_stage1_start(callback: CallbackQuery, state: FSMContext) -> None:
    user_id = callback.from_user.id
    USER_PHOTO_HASHES[user_id] = set()
    await state.set_state(FunnelStates.stage1)
    await state.update_data(stage_count=0)
    await callback.message.answer(stage1_text(), reply_markup=kb_back_only())
    await callback.answer()


async def compute_photo_hash(bot: Bot, message: Message) -> str:
    photo = message.photo[-1]
    file = await bot.get_file(photo.file_id)
    bio = await bot.download_file(file.file_path)
    data = bio.read()
    return hashlib.sha256(data).hexdigest()


async def process_stage_photo(
    message: Message,
    state: FSMContext,
    bot: Bot,
    target_count: int,
    on_complete,
) -> None:
    user_id = message.from_user.id
    seen_hashes = USER_PHOTO_HASHES.setdefault(user_id, set())

    # Защита от дублей внутри одного media_group
    if message.media_group_id:
        mg_id = message.media_group_id
        lock = ALBUM_LOCKS.setdefault(mg_id, asyncio.Lock())
        async with lock:
            album_seen = ALBUM_SEEN.setdefault(mg_id, set())
            photo_hash = await compute_photo_hash(bot, message)
            if photo_hash in album_seen:
                await message.answer("❌ Этот скриншот уже был отправлен. Пришли другой.")
                return
            album_seen.add(photo_hash)
    else:
        photo_hash = await compute_photo_hash(bot, message)

    if photo_hash in seen_hashes:
        await message.answer("❌ Этот скриншот уже был отправлен. Пришли другой.")
        return

    seen_hashes.add(photo_hash)
    data = await state.get_data()
    current = int(data.get("stage_count", 0)) + 1
    remaining = max(0, target_count - current)
    await state.update_data(stage_count=current)

    await message.answer(f"📥 Получено: 1. Осталось: {remaining}.")

    if current >= target_count:
        await on_complete(message, state)


async def finish_stage1(message: Message, state: FSMContext) -> None:
    await message.answer("<b>✅ Первый  этап завершен!</b>")
    await state.set_state(FunnelStates.stage2)
    await state.update_data(stage_count=0)
    await message.answer(stage2_text(), reply_markup=kb_back_only())


async def finish_stage2(message: Message, state: FSMContext) -> None:
    await state.set_state(FunnelStates.subscribe_wait_1)
    await message.answer(
        subscribe_text(),
        link_preview_options=LinkPreviewOptions(is_disabled=True),
    )


@dp.message(FunnelStates.stage1, F.photo)
async def handle_stage1_photo(message: Message, state: FSMContext, bot: Bot) -> None:
    await process_stage_photo(message, state, bot, target_count=10, on_complete=finish_stage1)


@dp.message(FunnelStates.stage2, F.photo)
async def handle_stage2_photo(message: Message, state: FSMContext, bot: Bot) -> None:
    await process_stage_photo(message, state, bot, target_count=5, on_complete=finish_stage2)


# На этапах 1 и 2 бот молчит на текстовые сообщения
@dp.message(FunnelStates.stage1, F.text)
@dp.message(FunnelStates.stage2, F.text)
async def silent_text_on_stages(message: Message) -> None:
    return


@dp.message(FunnelStates.subscribe_wait_1, F.text)
async def handle_sub_1(message: Message, state: FSMContext) -> None:
    if message.text.strip().lower() == "подписался":
        await state.set_state(FunnelStates.subscribe_wait_2)
        await message.answer(
            subscribe_retry_text(),
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        )


@dp.message(FunnelStates.subscribe_wait_2, F.text)
async def handle_sub_2(message: Message, state: FSMContext) -> None:
    if message.text.strip().lower() == "подписался":
        await state.set_state(FunnelStates.done)
        await message.answer(final_text())


async def main() -> None:
    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
