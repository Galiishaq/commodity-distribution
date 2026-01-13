from contextlib import asynccontextmanager

from fastapi import FastAPI

from distribution.bootstrap import bootstrap


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.container = bootstrap()
    yield


app = FastAPI(title="Commodity Distribution API", lifespan=lifespan)

from distribution.entrypoints.routers import customers, dispatches, operators, products, warehouses  # noqa: E402
app.include_router(operators.router)
app.include_router(customers.router)
app.include_router(products.router)
app.include_router(warehouses.router)
app.include_router(dispatches.router)
