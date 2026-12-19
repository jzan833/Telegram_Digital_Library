"""Temporary application-service boundary for the bot shell."""

from __future__ import annotations

import asyncio
from typing import Protocol

from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InaccessibleMessage, InlineKeyboardMarkup, Message

from telegram_library.application.policies import (
    DatabaseApplicationError,
    ProtectedCategoryError,
    RecordNotFoundError,
    require_uuid,
)
from telegram_library.application.services.categories import CategoryService, CategoryView
from telegram_library.application.services.favorites import (
    FavoriteOperationResult,
    FavoriteService,
)
from telegram_library.application.services.ingestion import IngestionService
from telegram_library.application.services.items import ItemService
from telegram_library.application.services.retrieval import RetrievalService
from telegram_library.bot.keyboards.categories import (
    category_delete_confirmation,
    category_detail_keyboard,
    category_display_name,
    category_items_delete_confirmation,
    category_keyboard,
    item_actions_keyboard,
    item_category_keyboard,
    item_delete_confirmation,
)
from telegram_library.bot.keyboards.favorites import favorite_item_label, favorite_page_keyboard
from telegram_library.bot.keyboards.navigation import flow_cancel_keyboard
from telegram_library.bot.states import LibraryFlow
from telegram_library.localization.my import messages


class BotApplicationService(Protocol):
    """Operations that Telegram handlers may request from the application layer."""

    async def handle_command(self, message: Message, command: str) -> None:
        """Handle a routed command."""

    async def handle_content(
        self,
        message: Message,
        *,
        telegram_update_id: int | None = None,
        media_group_id: str | None = None,
    ) -> None:
        """Handle a routed content message."""

    async def handle_callback(self, callback: CallbackQuery) -> None:
        """Handle a routed callback query."""

    async def handle_item_callback(self, callback: CallbackQuery, state: FSMContext) -> None:
        """Handle an owner-scoped item callback."""

    async def handle_item_command(self, message: Message, item_id: str) -> None:
        """Handle an owner-scoped item command."""

    async def handle_category_command(
        self,
        message: Message,
        command: str,
        args: str | None = None,
    ) -> None:
        """Handle an owner-scoped category command."""

    async def handle_category_callback(self, callback: CallbackQuery, state: FSMContext) -> None:
        """Handle an owner-scoped category callback."""

    async def handle_category_input(self, message: Message, state: FSMContext) -> None:
        """Complete a category create or rename flow from one text message."""

    async def handle_favorite_command(
        self,
        message: Message,
        command: str,
        args: str | None = None,
    ) -> None:
        """Handle favorite commands using the authenticated Telegram user."""

    async def handle_favorite_callback(self, callback: CallbackQuery) -> None:
        """Handle favorite mutations and pagination callbacks."""


class ShellApplicationService:
    """Application facade for shell routes and the implemented ingestion flow."""

    def __init__(
        self,
        ingestion_service: IngestionService | None = None,
        retrieval_service: RetrievalService | None = None,
        category_service: CategoryService | None = None,
        favorite_service: FavoriteService | None = None,
        item_service: ItemService | None = None,
    ) -> None:
        self.ingestion_service = ingestion_service
        self.retrieval_service = retrieval_service
        self.category_service = category_service
        self.favorite_service = favorite_service
        self.item_service = item_service
        self._content_tasks: set[asyncio.Task[None]] = set()
        self._media_group_acknowledged: set[str] = set()

    async def handle_command(self, message: Message, command: str) -> None:
        responses = {
            "start": messages.START_PLACEHOLDER,
            "help": messages.HELP_PLACEHOLDER,
        }
        await message.answer(responses.get(command, messages.COMMAND_PLACEHOLDER))

    async def handle_content(
        self,
        message: Message,
        *,
        telegram_update_id: int | None = None,
        media_group_id: str | None = None,
    ) -> None:
        if self.ingestion_service is None:
            await message.answer(messages.CONTENT_PLACEHOLDER)
            return
        media_group_key = (
            f"{message.from_user.id if message.from_user else 0}:{message.chat.id}:{media_group_id}"
            if media_group_id
            else None
        )
        processing_message: Message | None = None
        if media_group_key is None or media_group_key not in self._media_group_acknowledged:
            processing_message = await message.answer(messages.CONTENT_SAVING)
            if media_group_key is not None:
                self._media_group_acknowledged.add(media_group_key)
        task = asyncio.create_task(
            self._complete_content_save(
                message,
                processing_message,
                telegram_update_id=telegram_update_id,
                media_group_id=media_group_id,
            )
        )
        self._content_tasks.add(task)
        task.add_done_callback(self._content_tasks.discard)

    async def wait_for_background_work(self) -> None:
        """Wait for deferred content saves before a webhook request is closed."""
        if not self._content_tasks:
            return
        await asyncio.gather(*tuple(self._content_tasks), return_exceptions=True)

    async def _complete_content_save(
        self,
        message: Message,
        processing_message: Message | None,
        *,
        telegram_update_id: int | None,
        media_group_id: str | None,
    ) -> None:
        """Finish a save after the immediate Telegram acknowledgement was sent."""
        if self.ingestion_service is None:
            return
        try:
            result = await self.ingestion_service.ingest(
                message,
                telegram_update_id=telegram_update_id,
                media_group_id=media_group_id,
            )
        except Exception:
            result = None

        if result is None:
            user_message = messages.CONTENT_SAVE_FAILED
            action_markup = None
        else:
            user_message = result.user_message
            action_markup = (
                item_actions_keyboard(str(result.item_id))
                if result.success
                and result.item_id is not None
                and (self.category_service is not None or self.item_service is not None)
                else None
            )

        if processing_message is None:
            return
        if media_group_id and result is not None and result.success and not result.group_created:
            try:
                await processing_message.delete()
            except Exception:
                pass
            return
        try:
            await processing_message.edit_text(user_message, reply_markup=action_markup)
        except Exception:
            await message.answer(user_message, reply_markup=action_markup)

    async def handle_callback(self, callback: CallbackQuery) -> None:
        await callback.answer(messages.STALE_ACTION, show_alert=True)

    async def handle_item_callback(self, callback: CallbackQuery, state: FSMContext) -> None:
        """Retrieve an item or open its owner-scoped category picker."""
        # Stop Telegram's button spinner before any remote database work.
        await callback.answer()
        user = callback.from_user
        callback_message = callback.message
        if user is None or callback_message is None:
            return

        data = callback.data or ""
        if data.startswith("itemcat:"):
            await self._handle_item_category_callback(callback, state, data, user.id)
            return
        if data.startswith("item:delete:"):
            await self._handle_item_delete_callback(callback, data, user.id)
            return
        if data.startswith("item:category:"):
            if self.retrieval_service is None or self.category_service is None:
                await callback_message.answer(messages.ITEM_RETRIEVE_FAILED)
                return
            if isinstance(callback_message, Message):
                await callback_message.edit_text(messages.UI_LOADING)
            item_id = data.removeprefix("item:category:")
            details = await self.retrieval_service.get_details(user.id, item_id)
            if details is None:
                await callback_message.answer(messages.ITEM_NOT_FOUND)
                return
            await state.clear()
            await state.set_state(LibraryFlow.assigning_category)
            await state.update_data(category_item_id=str(details.item["id"]))
            view = await self.category_service.browse(user.id)
            await _show_item_category_picker(callback_message, view)
            return
        if data.startswith("item:folder-new:"):
            if self.category_service is None:
                await callback_message.answer(messages.CATEGORY_OPERATION_FAILED)
                return
            item_id = data.removeprefix("item:folder-new:")
            if not item_id:
                await callback_message.answer(messages.ITEM_NOT_FOUND)
                return
            await state.clear()
            await state.set_state(LibraryFlow.creating_category)
            await state.update_data(category_parent_id=None, category_item_id=item_id)
            await _prompt_category_input(callback_message, messages.CATEGORY_NAME_PROMPT)
            return
        if self.retrieval_service is None:
            await callback_message.answer(messages.ITEM_RETRIEVE_FAILED)
            return
        item_id = data.removeprefix("item:").removeprefix("retrieve:")
        if not item_id:
            await callback_message.answer(messages.ITEM_NOT_FOUND)
            return
        loading_message = await callback_message.answer(messages.UI_LOADING)
        result = await self.retrieval_service.retrieve(
            user.id,
            item_id=item_id,
            chat_id=callback_message.chat.id,
        )
        if not result.success:
            await loading_message.edit_text(result.user_message)
            return
        await loading_message.edit_text(messages.ITEM_RETRIEVED)
        if result.details is not None and self.category_service is not None:
            await callback_message.answer(
                messages.ITEM_ACTIONS,
                reply_markup=item_actions_keyboard(str(result.details.item["id"])),
            )

    async def handle_item_command(self, message: Message, item_id: str) -> None:
        """Retrieve an item selected by `/item <uuid>`."""
        user = message.from_user
        if self.retrieval_service is None or user is None:
            await message.answer(messages.ITEM_RETRIEVE_FAILED)
            return
        result = await self.retrieval_service.retrieve(
            user.id,
            item_id=item_id,
            chat_id=message.chat.id,
        )
        if not result.success:
            await message.answer(result.user_message)
        elif result.details is not None:
            await message.answer(
                messages.ITEM_ACTIONS,
                reply_markup=item_actions_keyboard(str(result.details.item["id"])),
            )

    async def _handle_item_delete_callback(
        self,
        callback: CallbackQuery,
        data: str,
        owner_id: int,
    ) -> None:
        """Confirm and execute one owner-scoped permanent item deletion."""
        callback_message = callback.message
        if self.item_service is None or callback_message is None:
            return

        parts = data.split(":")
        if len(parts) == 3 and parts[1] == "delete":
            action, item_id = "delete", parts[2]
        elif len(parts) == 4 and parts[1] == "delete":
            action, item_id = parts[2], parts[3]
        else:
            action, item_id = "", ""
        if not item_id:
            await callback_message.answer(messages.ITEM_NOT_FOUND)
            return

        if action == "delete":
            if self.retrieval_service is None:
                await callback_message.answer(messages.ITEM_DELETE_FAILED)
                return
            details = await self.retrieval_service.get_details(owner_id, item_id)
            if details is None:
                await callback_message.answer(messages.ITEM_NOT_FOUND)
                return
            await _show_item_delete_confirmation(callback_message, item_id)
            return

        if action == "cancel":
            await _show_item_category_result(
                callback_message,
                messages.CANCELLED,
                reply_markup=item_actions_keyboard(item_id),
            )
            return

        if action == "confirm":
            result = await self.item_service.delete(owner_id, item_id)
            await _show_item_category_result(
                callback_message,
                result.user_message,
                reply_markup=flow_cancel_keyboard()
                if result.success
                else item_actions_keyboard(item_id),
            )
            return

        await callback_message.answer(messages.STALE_ACTION)

    async def _handle_item_category_callback(
        self,
        callback: CallbackQuery,
        state: FSMContext,
        data: str,
        owner_id: int,
    ) -> None:
        """Navigate or assign from the item category picker using FSM state."""
        callback_message = callback.message
        if self.category_service is None or callback_message is None:
            return
        item_id = (await state.get_data()).get("category_item_id")
        if not isinstance(item_id, str):
            if callback_message is not None:
                await callback_message.answer(messages.ITEM_NOT_FOUND)
            return
        parts = data.split(":")
        action = parts[1] if len(parts) > 1 else ""
        if action in {"root", "open", "select"} and isinstance(callback_message, Message):
            await callback_message.edit_text(messages.UI_LOADING)
        try:
            if action == "cancel":
                await state.clear()
                await _show_item_category_result(
                    callback_message,
                    messages.CANCELLED,
                    reply_markup=item_actions_keyboard(item_id),
                )
                return
            if action == "root":
                view = await self.category_service.browse(owner_id)
                await _show_item_category_picker(callback_message, view)
                return
            if action == "open" and len(parts) == 3:
                view = await self.category_service.browse(owner_id, require_uuid(parts[2]))
                await _show_item_category_picker(callback_message, view)
                return
            if action == "select" and len(parts) == 3:
                await self.category_service.move_item(
                    owner_id,
                    item_id=item_id,
                    category_id=require_uuid(parts[2], "category ID"),
                )
                await state.clear()
                await _show_item_category_result(
                    callback_message,
                    messages.CATEGORY_MOVED,
                )
                return
        except ProtectedCategoryError:
            await callback_message.answer(messages.CATEGORY_PROTECTED)
            return
        except RecordNotFoundError:
            await callback_message.answer(messages.CATEGORY_NOT_FOUND)
            return
        except (DatabaseApplicationError, TypeError, ValueError):
            await callback_message.answer(messages.CATEGORY_OPERATION_FAILED)
            return
        await callback_message.answer(messages.STALE_ACTION)

    async def handle_category_command(
        self,
        message: Message,
        command: str,
        args: str | None = None,
    ) -> None:
        """Route category commands while keeping parsing out of Telegram handlers."""
        user = message.from_user
        if self.category_service is None or user is None:
            await message.answer(messages.SERVICE_NOT_READY)
            return
        try:
            if command == "categories":
                parent_id = args.strip() if args and args.strip() else None
                loading_message = await message.answer(messages.UI_LOADING)
                view = await self.category_service.browse(user.id, parent_id)
                await _edit_category_page(loading_message, view)
                return
            if command == "category_new":
                parent_id, name = _parse_create_args(args)
                await self.category_service.create(
                    user.id,
                    name=name,
                    parent_category_id=parent_id,
                )
                await message.answer(messages.CATEGORY_CREATED)
                return
            if command == "category_rename":
                category_id, name = _parse_id_and_name(args, "category ID")
                await self.category_service.rename(user.id, category_id, name=name)
                await message.answer(messages.CATEGORY_RENAMED)
                return
            if command == "category_delete":
                category_id = _parse_single_id(args, "category ID")
                await self.category_service.delete(user.id, category_id)
                await message.answer(messages.CATEGORY_DELETED)
                return
            if command == "category_assign":
                item_id, category_id = _parse_two_ids(args)
                assigned = await self.category_service.assign_item(
                    user.id,
                    item_id=item_id,
                    category_id=category_id,
                )
                await message.answer(
                    messages.CATEGORY_ASSIGNED if assigned else messages.CATEGORY_ALREADY_ASSIGNED
                )
                return
        except ProtectedCategoryError:
            await message.answer(messages.CATEGORY_PROTECTED)
        except RecordNotFoundError:
            await message.answer(messages.CATEGORY_NOT_FOUND)
        except (DatabaseApplicationError, TypeError, ValueError):
            await message.answer(messages.CATEGORY_OPERATION_FAILED)

    async def handle_category_callback(self, callback: CallbackQuery, state: FSMContext) -> None:
        """Handle category browsing, actions, and the delete confirmation."""
        # A category query can require several remote PostgreSQL round trips.
        await callback.answer()
        user = callback.from_user
        callback_message = callback.message
        if self.category_service is None or user is None or callback_message is None:
            return

        data = callback.data or ""
        parts = data.split(":")
        try:
            action = parts[1] if len(parts) > 1 else ""
            if action in {
                "root",
                "open",
                "enter",
                "detail",
                "confirm_delete",
                "confirm_items",
                "confirm_delete_items",
                "cancel_delete",
                "cancel_items",
                "cancel_delete_items",
            }:
                if isinstance(callback_message, Message):
                    await callback_message.edit_text(messages.UI_LOADING)
                else:
                    await callback_message.answer(messages.UI_LOADING)
            if action == "root":
                view = await self.category_service.browse(user.id)
                await _edit_category_page(callback_message, view)
            elif action in {"open", "enter"} and len(parts) == 3:
                view = await self.category_service.browse(user.id, require_uuid(parts[2]))
                await _edit_category_page(callback_message, view)
            elif action == "detail" and len(parts) in {3, 4}:
                page = int(parts[3]) if len(parts) == 4 else 1
                view = await self.category_service.browse(
                    user.id,
                    require_uuid(parts[2]),
                    page=page,
                )
                if view.parent is None:
                    raise RecordNotFoundError("The requested category was not found.")
                await _edit_category_detail(callback_message, view)
            elif action == "create" and len(parts) == 3:
                parent_id = None if parts[2] == "root" else str(require_uuid(parts[2]))
                if parent_id is not None:
                    await self.category_service.browse(user.id, parent_id)
                await state.set_state(LibraryFlow.creating_category)
                await state.update_data(category_parent_id=parent_id)
                await _prompt_category_input(callback_message, messages.CATEGORY_NAME_PROMPT)
            elif action == "rename" and len(parts) == 3:
                category_id = str(require_uuid(parts[2], "category ID"))
                view = await self.category_service.browse(user.id, category_id)
                if view.parent is None:
                    raise RecordNotFoundError("The requested category was not found.")
                await state.set_state(LibraryFlow.renaming_category)
                await state.update_data(category_id=category_id)
                await _prompt_category_input(callback_message, messages.CATEGORY_RENAME_PROMPT)
            elif action == "delete" and len(parts) == 3:
                category_id = str(require_uuid(parts[2], "category ID"))
                await _edit_category_delete_confirmation(callback_message, category_id)
            elif action == "delete_items" and len(parts) == 3:
                category_id = str(require_uuid(parts[2], "category ID"))
                if self.item_service is None:
                    await callback_message.answer(messages.ITEMS_DELETE_FAILED)
                    return
                await _edit_category_items_delete_confirmation(callback_message, category_id)
                return
            elif action == "confirm_delete" and len(parts) == 3:
                await self.category_service.delete(user.id, require_uuid(parts[2], "category ID"))
                view = await self.category_service.browse(user.id)
                await _edit_category_page(callback_message, view)
            elif action in {"confirm_items", "confirm_delete_items"} and len(parts) == 3:
                if self.item_service is None:
                    await callback_message.answer(messages.ITEMS_DELETE_FAILED)
                    return
                category_id = str(require_uuid(parts[2], "category ID"))
                result = await self.item_service.delete_folder_items(user.id, category_id)
                if result.success:
                    view = await self.category_service.browse(user.id, category_id)
                    text = f"{result.user_message}\n\n{_category_page_text(view)}"
                    if isinstance(callback_message, Message):
                        await callback_message.edit_text(
                            text,
                            reply_markup=category_keyboard(view),
                        )
                    else:
                        await callback_message.answer(text, reply_markup=category_keyboard(view))
                else:
                    await callback_message.answer(result.user_message)
                return
            elif action == "cancel_delete":
                if len(parts) != 3:
                    await callback_message.answer(messages.STALE_ACTION)
                    return
                category_id = str(require_uuid(parts[2], "category ID"))
                view = await self.category_service.browse(user.id, category_id)
                await _edit_category_detail(callback_message, view)
            elif action in {"cancel_items", "cancel_delete_items"} and len(parts) == 3:
                category_id = str(require_uuid(parts[2], "category ID"))
                view = await self.category_service.browse(user.id, category_id)
                await _edit_category_detail(callback_message, view)
            else:
                await callback_message.answer(messages.STALE_ACTION)
                return
        except ProtectedCategoryError:
            await callback_message.answer(messages.CATEGORY_PROTECTED)
            return
        except RecordNotFoundError:
            await callback_message.answer(messages.CATEGORY_NOT_FOUND)
            return
        except (DatabaseApplicationError, TypeError, ValueError):
            await callback_message.answer(messages.CATEGORY_OPERATION_FAILED)
            return

    async def handle_category_input(self, message: Message, state: FSMContext) -> None:
        """Create or rename a category after the user sends its name."""
        user = message.from_user
        if self.category_service is None or user is None:
            await message.answer(messages.SERVICE_NOT_READY)
            return
        name = (message.text or "").strip()
        if not name:
            await message.answer(messages.CATEGORY_NAME_REQUIRED)
            return

        current_state = await state.get_state()
        data = await state.get_data()
        try:
            if current_state and current_state.endswith("creating_category"):
                parent_id = data.get("category_parent_id")
                created = await self.category_service.create(
                    user.id,
                    name=name,
                    parent_category_id=parent_id,
                )
                item_id = data.get("category_item_id")
                if isinstance(item_id, str) and item_id:
                    await self.category_service.move_item(
                        user.id,
                        item_id=item_id,
                        category_id=created["id"],
                    )
                view = await self.category_service.browse(user.id, parent_id)
                await state.clear()
                await message.answer(
                    messages.CATEGORY_CREATED_AND_ASSIGNED
                    if isinstance(item_id, str) and item_id
                    else messages.CATEGORY_CREATED
                )
                await _send_category_page(message, view)
                return
            if current_state and current_state.endswith("renaming_category"):
                category_id = str(data.get("category_id", ""))
                await self.category_service.rename(user.id, category_id, name=name)
                view = await self.category_service.browse(user.id, category_id)
                await state.clear()
                await message.answer(messages.CATEGORY_RENAMED)
                if view.parent is not None:
                    await message.answer(
                        _category_detail_text(view),
                        reply_markup=category_detail_keyboard(
                            view.parent,
                            view.items,
                            children=view.children,
                            page=view.page,
                            has_next=view.has_next,
                        ),
                    )
                return
        except ProtectedCategoryError:
            await message.answer(messages.CATEGORY_PROTECTED)
        except RecordNotFoundError:
            await message.answer(messages.CATEGORY_NOT_FOUND)
        except (DatabaseApplicationError, TypeError, ValueError):
            await message.answer(messages.CATEGORY_OPERATION_FAILED)

    async def handle_favorite_command(
        self,
        message: Message,
        command: str,
        args: str | None = None,
    ) -> None:
        """Handle `/favorite`, `/unfavorite`, and paginated `/favorites`."""
        user = message.from_user
        if self.favorite_service is None or user is None:
            await message.answer(messages.SERVICE_NOT_READY)
            return

        if command in {"favorite", "unfavorite"}:
            item_id = (args or "").strip()
            if not item_id or len(item_id.split()) != 1:
                await message.answer(messages.FAVORITE_ITEM_ID_REQUIRED)
                return
            result = (
                await self.favorite_service.favorite(user.id, item_id=item_id)
                if command == "favorite"
                else await self.favorite_service.unfavorite(user.id, item_id=item_id)
            )
            await message.answer(self._favorite_mutation_message(result, command))
            return

        loading_message = (
            await message.answer(messages.UI_LOADING) if command == "favorites" else None
        )
        page = self._favorite_page(args)
        result = await self.favorite_service.list_page(user.id, page=page)
        text = self._favorite_list_message(result)
        markup = favorite_page_keyboard(
            result.favorites,
            page=result.page,
            has_next=result.has_next,
        )
        if loading_message is not None:
            await loading_message.edit_text(text, reply_markup=markup)
        else:
            await message.answer(text, reply_markup=markup)

    async def handle_favorite_callback(self, callback: CallbackQuery) -> None:
        """Handle favorite action and page callbacks with owner validation in the service."""
        await callback.answer()
        user = callback.from_user
        target = callback.message
        if self.favorite_service is None or user is None or target is None:
            return

        parts = (callback.data or "").split(":")
        action = parts[1] if len(parts) > 1 else ""
        if action == "page" and len(parts) == 3:
            try:
                page = int(parts[2])
            except ValueError:
                await target.answer(messages.FAVORITE_INVALID_PAGE)
                return
            loading_message = await target.answer(messages.UI_LOADING)
            result = await self.favorite_service.list_page(user.id, page=page)
            await loading_message.edit_text(
                self._favorite_list_message(result),
                reply_markup=favorite_page_keyboard(
                    result.favorites,
                    page=result.page,
                    has_next=result.has_next,
                ),
            )
            return

        if action in {"add", "remove"} and len(parts) == 3:
            loading_message = await target.answer(messages.UI_LOADING)
            result = (
                await self.favorite_service.favorite(user.id, item_id=parts[2])
                if action == "add"
                else await self.favorite_service.unfavorite(user.id, item_id=parts[2])
            )
            await loading_message.edit_text(self._favorite_mutation_message(result, action))
            return

        await target.answer(messages.STALE_ACTION)

    @staticmethod
    def _favorite_page(args: str | None) -> int:
        value = (args or "").strip()
        if not value:
            return 1
        if len(value.split()) != 1:
            return 0
        try:
            return int(value)
        except ValueError:
            return 0

    @staticmethod
    def _favorite_mutation_message(result: FavoriteOperationResult, action: str) -> str:
        if not result.success:
            error_code = result.error_code
            if error_code is None:
                return messages.FAVORITE_FAILED
            return {
                "item_not_found": messages.FAVORITE_ITEM_NOT_FOUND,
                "invalid_id": messages.FAVORITE_INVALID_ID,
            }.get(error_code, messages.FAVORITE_FAILED)
        if action in {"favorite", "add"}:
            return messages.FAVORITE_ADDED if result.changed else messages.FAVORITE_ALREADY_ADDED
        return messages.FAVORITE_REMOVED if result.changed else messages.FAVORITE_NOT_ADDED

    @staticmethod
    def _favorite_list_message(result: FavoriteOperationResult) -> str:
        if not result.success:
            error_code = result.error_code
            if error_code is None:
                return messages.FAVORITE_FAILED
            return {
                "invalid_page": messages.FAVORITE_INVALID_PAGE,
                "invalid_pagination": messages.FAVORITE_FAILED,
            }.get(error_code, messages.FAVORITE_FAILED)
        if not result.favorites:
            return messages.FAVORITE_EMPTY
        lines = [messages.FAVORITE_LIST_HEADER.format(page=result.page)]
        for row in result.favorites:
            lines.append(f"• {favorite_item_label(row)}")
        return "\n".join(lines)


def _category_page_text(view: CategoryView) -> str:
    title = (
        category_display_name(view.parent)
        if view.parent is not None
        else messages.CATEGORY_LIST_TITLE
    )
    path = _category_path_text(view)
    sections: list[str] = []
    if view.parent is None:
        folder_count = sum(1 for category in view.children if not category.get("is_system"))
        sections.extend(
            [
                messages.CATEGORY_DEFAULT_HINT,
                messages.CATEGORY_FOLDER_COUNT.format(count=folder_count),
            ]
        )
    if view.items:
        sections.append(
            f"{messages.FOLDER_ITEMS_HEADER} {messages.FOLDER_COUNT.format(count=len(view.items))}"
        )
    if not sections:
        sections.append(messages.CATEGORY_EMPTY)
    return f"{title}\n{path}\n" + "\n".join(sections)


def _category_detail_text(view: CategoryView) -> str:
    if view.parent is None:
        return messages.CATEGORY_NOT_FOUND
    title = category_display_name(view.parent)
    path = _category_path_text(view)
    sections: list[str] = []
    if view.children:
        children = "\n".join(f"• {category_display_name(category)}" for category in view.children)
        sections.append(f"{messages.CATEGORY_SUBCATEGORIES}\n{children}")
    elif not view.items:
        sections.append(messages.CATEGORY_NO_SUBCATEGORIES)
    if view.items:
        sections.append(
            f"{messages.FOLDER_ITEMS_HEADER} {messages.FOLDER_COUNT.format(count=len(view.items))}"
        )
    return f"{title}\n{path}\n" + "\n".join(sections)


def _category_path_text(view: CategoryView) -> str:
    """Render the owner folder hierarchy so the current location is obvious."""
    names = [category_display_name(category) for category in view.breadcrumb]
    if not names and view.parent is not None:
        names = [category_display_name(view.parent)]
    if not names:
        names = [messages.CATEGORY_ROOT_LABEL]
    return f"{messages.FOLDER_PATH_LABEL} " + " › ".join(names)


async def _send_category_page(message: Message | InaccessibleMessage, view: CategoryView) -> None:
    await message.answer(_category_page_text(view), reply_markup=category_keyboard(view))


async def _edit_category_page(
    message: Message | InaccessibleMessage,
    view: CategoryView,
) -> None:
    if isinstance(message, Message):
        await message.edit_text(_category_page_text(view), reply_markup=category_keyboard(view))
    else:
        await _send_category_page(message, view)


async def _edit_category_detail(message: Message | InaccessibleMessage, view: CategoryView) -> None:
    if isinstance(message, Message) and view.parent is not None:
        await message.edit_text(
            _category_detail_text(view),
            reply_markup=category_detail_keyboard(
                view.parent,
                view.items,
                children=view.children,
                page=view.page,
                has_next=view.has_next,
            ),
        )
    else:
        await _send_category_page(message, view)


async def _edit_category_delete_confirmation(
    message: Message | InaccessibleMessage,
    category_id: str,
) -> None:
    if isinstance(message, Message):
        await message.edit_text(
            messages.CATEGORY_DELETE_CONFIRM,
            reply_markup=category_delete_confirmation(category_id),
        )
    else:
        await message.answer(
            messages.CATEGORY_DELETE_CONFIRM,
            reply_markup=category_delete_confirmation(category_id),
        )


async def _edit_category_items_delete_confirmation(
    message: Message | InaccessibleMessage,
    category_id: str,
) -> None:
    if isinstance(message, Message):
        await message.edit_text(
            messages.ITEMS_DELETE_CONFIRM,
            reply_markup=category_items_delete_confirmation(category_id),
        )
    else:
        await message.answer(
            messages.ITEMS_DELETE_CONFIRM,
            reply_markup=category_items_delete_confirmation(category_id),
        )


async def _prompt_category_input(
    message: Message | InaccessibleMessage,
    prompt: str,
) -> None:
    if isinstance(message, Message):
        await message.edit_text(prompt, reply_markup=flow_cancel_keyboard())
    else:
        await message.answer(prompt, reply_markup=flow_cancel_keyboard())


async def _show_item_category_picker(
    message: Message | InaccessibleMessage,
    view: CategoryView,
) -> None:
    text = f"{messages.CATEGORY_PICK_TITLE}\n\n{_category_page_text(view)}"
    markup = item_category_keyboard(view)
    if isinstance(message, Message):
        await message.edit_text(text, reply_markup=markup)
    else:
        await message.answer(text, reply_markup=markup)


async def _show_item_delete_confirmation(
    message: Message | InaccessibleMessage,
    item_id: str,
) -> None:
    """Show permanent-delete confirmation without exposing database details."""
    if isinstance(message, Message):
        await message.edit_text(
            messages.ITEM_DELETE_CONFIRM,
            reply_markup=item_delete_confirmation(item_id),
        )
    else:
        await message.answer(
            messages.ITEM_DELETE_CONFIRM,
            reply_markup=item_delete_confirmation(item_id),
        )


async def _show_item_category_result(
    message: Message | InaccessibleMessage,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    if isinstance(message, Message):
        await message.edit_text(text, reply_markup=reply_markup)
    else:
        await message.answer(text, reply_markup=reply_markup)


def _parse_create_args(args: str | None) -> tuple[str | None, str]:
    if not args or not args.strip():
        raise ValueError("category name is required")
    value = args.strip()
    first, separator, remainder = value.partition(" ")
    if separator:
        try:
            return str(require_uuid(first, "parent category ID")), remainder.strip()
        except ValueError:
            return None, value
    return None, value


def _parse_single_id(args: str | None, field_name: str) -> str:
    if not args or not args.strip():
        raise ValueError(f"{field_name} is required")
    return str(require_uuid(args.strip().split()[0], field_name))


def _parse_id_and_name(args: str | None, field_name: str) -> tuple[str, str]:
    if not args or not args.strip():
        raise ValueError(f"{field_name} and name are required")
    value = args.strip()
    identifier, separator, name = value.partition(" ")
    if not separator or not name.strip():
        raise ValueError(f"{field_name} and name are required")
    return str(require_uuid(identifier, field_name)), name.strip()


def _parse_two_ids(args: str | None) -> tuple[str, str]:
    if not args:
        raise ValueError("item ID and category ID are required")
    values = args.split()
    if len(values) != 2:
        raise ValueError("item ID and category ID are required")
    return str(require_uuid(values[0], "item ID")), str(require_uuid(values[1], "category ID"))
