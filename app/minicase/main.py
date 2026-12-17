"""MiniCase API and web page."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import cases, catalog, db, extractor
from .auth import current_role, require_reviewer
from .errors import ApiError
from .models import CasePatch, CreateCaseRequest, ExtractRequest, SeedCase

WEB_DIR = Path(__file__).resolve().parents[2] / "web"


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="MiniCase", version="1.0.0", lifespan=lifespan)


@app.exception_handler(ApiError)
async def api_error(_: Request, exc: ApiError):
    return JSONResponse(status_code=exc.status, content={"errors": exc.errors})


@app.exception_handler(RequestValidationError)
async def request_error(_: Request, exc: RequestValidationError):
    errors = []
    for e in exc.errors():
        errors.append({"field": _field_path(e["loc"]), "message": e["msg"]})
    return JSONResponse(status_code=422, content={"errors": errors})


def _field_path(loc) -> str | None:
    path = ""
    for part in loc:
        if part == "body":
            continue
        path += f"[{part}]" if isinstance(part, int) else (f".{part}" if path else str(part))
    return path or None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/codelists/{name}")
def get_codelist(name: str, _: str = Depends(current_role)):
    if name not in catalog.load_catalog()["codelists"]:
        raise ApiError(404, f"Codelist {name} not found")
    return catalog.codelist(name)


@app.post("/extract")
def post_extract(body: ExtractRequest, _: str = Depends(require_reviewer)):
    if not body.text.strip():
        raise ApiError(422, "text is required", "text")
    return extractor.extract(body.text)


@app.get("/cases")
def get_cases(_: str = Depends(current_role)):
    with db.connect() as conn:
        return cases.list_cases(conn)


@app.post("/cases", status_code=201)
def post_case(body: CreateCaseRequest, _: str = Depends(require_reviewer)):
    with db.connect() as conn:
        case_id = cases.create_from_extraction(conn, body.extraction)
        return cases.get_case(conn, case_id)


@app.get("/cases/{case_id}")
def get_case(case_id: str, _: str = Depends(current_role)):
    with db.connect() as conn:
        return cases.get_case(conn, case_id)


@app.patch("/cases/{case_id}")
def patch_case(case_id: str, body: CasePatch, _: str = Depends(current_role)):
    with db.connect() as conn:
        cases.update_case(conn, case_id, body)
        return cases.get_case(conn, case_id)


@app.post("/test-api/seed", status_code=201)
def seed(body: SeedCase, _: str = Depends(require_reviewer)):
    with db.connect() as conn:
        case_id = cases.seed_case(conn, body)
        return cases.get_case(conn, case_id)


@app.post("/test-api/reset", status_code=204)
def reset(_: str = Depends(require_reviewer)):
    db.reset_db()


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(WEB_DIR / "index.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)


app.mount("/web", StaticFiles(directory=WEB_DIR), name="web")
