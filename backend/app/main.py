from contextlib import asynccontextmanager
import logging
from threading import Event, Thread

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from .api.routes import router
from .services import platform


@asynccontextmanager
async def lifespan(app):
    platform.initialize()
    stop=Event()

    def simulate():
        while not stop.wait(1):
            try:
                platform.tick()
            except Exception:
                logging.exception("充电模拟与预约扫描失败")

    worker=Thread(target=simulate,daemon=True)
    worker.start()
    try:
        yield
    finally:
        stop.set()
        worker.join()
        platform.shutdown()


app=FastAPI(title="VoltGrid",version="1.0",lifespan=lifespan)
app.include_router(router)


def error(code,message):
    return JSONResponse({"code":code,"message":message,"data":None},status_code=code)


@app.exception_handler(platform.BusinessError)
async def business_error(request,exc):
    return error(exc.status,exc.message)


@app.exception_handler(RequestValidationError)
async def invalid(request,exc):
    item=exc.errors()[0]
    return error(422,"参数无效 "+ ".".join(map(str,item["loc"]))+" "+item["msg"])


@app.exception_handler(HTTPException)
async def http_error(request,exc):
    return error(exc.status_code,exc.detail)


@app.exception_handler(Exception)
async def internal_error(request,exc):
    logging.exception("服务请求失败")
    return error(500,"服务暂时无法处理请求")
