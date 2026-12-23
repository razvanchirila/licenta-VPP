"""
The tables that grow with every simulated step keep the last KEEP_DAYS simulated days, enough for the yearly
charts. At 5-minute steps a day adds about 12 000 rows; without a limit the server disk fills in a few months.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    DeviceModel,
    EnergyLogModel,
    HouseModel,
    HouseStepModel,
    TradeTransactionModel,
    WalletModel,
    WalletTransactionModel,
)

KEEP_DAYS = 400
BATCH_ROWS = 50_000     # per table and simulated day, so a large backlog does not block the step

# (table, its time column, its foreign key, the parent): going through the parent uses the (parent, time) indexes
HISTORY = (
    (HouseStepModel, HouseStepModel.sim_timestamp, HouseStepModel.house_id, HouseModel),
    (EnergyLogModel, EnergyLogModel.timestamp, EnergyLogModel.device_id, DeviceModel),
    (TradeTransactionModel, TradeTransactionModel.sim_timestamp, TradeTransactionModel.seller_house_id, HouseModel),
    (WalletTransactionModel, WalletTransactionModel.sim_timestamp, WalletTransactionModel.wallet_id, WalletModel),
)


async def prune_history(session: AsyncSession, today: date, batch_rows: int = BATCH_ROWS) -> None:
    cutoff = datetime.combine(today - timedelta(days=KEEP_DAYS), datetime.min.time())
    for model, timestamp, parent_id, parent in HISTORY:
        old = select(model.id).join(parent, parent_id == parent.id).where(timestamp < cutoff).limit(batch_rows)
        await session.execute(delete(model).where(model.id.in_(old)).execution_options(synchronize_session=False))


async def clear_history(session: AsyncSession) -> None:
    tables = ", ".join(model.__tablename__ for model, *_ in HISTORY)
    await session.execute(text(f"TRUNCATE {tables} RESTART IDENTITY"))
