from typing import Callable

from distribution.domain.commands import (
    AuthenticateOperator, ConfirmDelivery, CreateDispatch, CreateProduct,
    CreateWarehouse, MarkInTransit, ReceiveStock, RecordPayment,
    RegisterCustomer, RegisterOperator,
)
from distribution.domain.events import DeliveryConfirmed, StockReceived
from distribution.service_layer.unit_of_work import AbstractUnitOfWork

Command = (
    RegisterOperator | AuthenticateOperator | RegisterCustomer |
    CreateProduct | CreateWarehouse | ReceiveStock |
    CreateDispatch | MarkInTransit | ConfirmDelivery | RecordPayment
)
Event = StockReceived | DeliveryConfirmed


class AsyncMessageBus:
    def __init__(
        self,
        uow: AbstractUnitOfWork,
        command_handlers: dict[type, Callable],
        event_handlers: dict[type, list[Callable]],
    ):
        self._uow = uow
        self._command_handlers = command_handlers
        self._event_handlers = event_handlers

    async def handle(self, message) -> list:
        queue = [message]
        results = []
        while queue:
            msg = queue.pop(0)
            if isinstance(msg, tuple(self._command_handlers.keys())):
                result = await self._handle_command(msg)
                results.append(result)
            else:
                await self._handle_event(msg)
            queue.extend(self._uow.collect_new_events())
        return results

    async def _handle_command(self, cmd):
        handler = self._command_handlers[type(cmd)]
        return await handler(cmd)

    async def _handle_event(self, event):
        for handler in self._event_handlers.get(type(event), []):
            await handler(event)
