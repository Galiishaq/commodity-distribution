from contextlib import asynccontextmanager

from fastapi import FastAPI

from distribution.bootstrap import bootstrap


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.container = bootstrap()
    yield


app = FastAPI(title="Commodity Distribution API", lifespan=lifespan)

from distribution.entrypoints.routers import operators  # noqa: E402
app.include_router(operators.router)
