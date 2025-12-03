from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncAttrs, AsyncSession

DATABASE_URL = "sqlite+aiosqlite:///./mini_crm.db"

engine = create_async_engine(url=DATABASE_URL)
async_session_maker = async_sessionmaker(bind=engine, class_=AsyncSession ,expire_on_commit=False)

async def get_db() -> AsyncSession:
    async with async_session_maker() as session:
        try:
            yield session
        finally:
            await session.close()

class Base(AsyncAttrs, DeclarativeBase):
    __abstract__ = True