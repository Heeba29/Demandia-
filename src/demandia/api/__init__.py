from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import Engine, text

from ..config import Settings, get_settings
from ..db import init_db, make_engine
from ..emailer import get_email_sender
from ..errors import DomainError
from ..plans import PlanLimitError
from ..tasks import TaskRunner
from .auth_routes import build_auth_router
from .data_routes import build_data_router
from .deps import Auth
from .org_routes import build_org_router


def create_app(engine: Engine | None = None, settings: Settings | None = None, runner: TaskRunner | None = None,
               email_sender=None) -> FastAPI:
    settings = settings or get_settings()
    settings.validate()
    engine = engine or make_engine(settings.database_url)
    init_db(engine)
    runner = runner or TaskRunner(engine, settings)
    email_sender = email_sender or get_email_sender(settings)
    auth = Auth(engine, settings)

    app = FastAPI(title="DemandIA", version="2.0.0",
                  description="Prévision de la demande, réapprovisionnement et segmentation clients (SaaS).")
    app.state.engine, app.state.runner, app.state.settings = engine, runner, settings
    app.add_middleware(CORSMiddleware, allow_origins=[settings.app_url], allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(DomainError)
    async def domain_error(_, exc: DomainError):
        return JSONResponse(status_code=exc.status, content={"detail": exc.message})

    @app.exception_handler(PlanLimitError)
    async def plan_limit(_, exc: PlanLimitError):
        return JSONResponse(status_code=403, content={"detail": str(exc)})

    @app.get("/health", tags=["Technique"])
    def health():
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok", "database": engine.dialect.name, "queue": runner.queue.kind}

    app.include_router(build_auth_router(engine, settings, auth))
    app.include_router(build_org_router(engine, settings, auth, email_sender))
    app.include_router(build_data_router(engine, settings, auth, runner))
    return app
