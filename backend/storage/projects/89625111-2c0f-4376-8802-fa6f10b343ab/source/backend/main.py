from fastapi import FastAPI

from database import connect_db
from routers import router

app = FastAPI(
    title="AI Contact Intelligence Platform"
)


@app.on_event("startup")
def startup():
    connect_db()


app.include_router(router)