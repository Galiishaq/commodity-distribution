from contextlib import asynccontextmanager

from fastapi import FastAPI

from distribution.bootstrap import bootstrap


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.container = bootstrap()
    yield


app = FastAPI(title="Commodity Distribution API", lifespan=lifespan)
