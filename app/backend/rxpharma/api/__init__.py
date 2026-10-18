"""API — the composition root + the localhost IPC surface (FastAPI over
HTTP; Electron talks to this on 127.0.0.1). This is the ONLY place ports are
wired to adapters and handlers to buses (ADR-015). No business logic here.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from fastapi import FastAPI, Query as ApiQuery, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, SecretStr
from starlette.concurrency import run_in_threadpool

from .. import API_LEVEL, APP_VERSION, MIN_DEVICE_API
from ..contexts import admin, billing, compliance, customer, delivery, doctors, inventory, ledger, mailbox, messaging, notifications, payments, prescriptions, printing, procurement, receiving, reporting, search
from ..contexts.mailbox.reading import ReaderBusy, ReaderUnavailable
from ..contracts.envelopes import Command, Query, Rejection
from ..contracts.errors import DomainRejection, ErrorCode, InfraError
from ..contracts.printing import PreviewPrint
from ..kernel import access, network
from ..kernel.buses import CommandBus, QueryBus
from ..kernel.clock import Clock, IdGen, Rng
from ..kernel.db import Database
from ..kernel.devices import SCANNER_COMMANDS, SCANNER_QUERIES, DeviceRegistry, PairingCodes, device_key, scanner_may_call
from ..kernel.event_store import EventStore
from ..kernel.projection import ProjectionRegistry
from ..kernel.stations import StationBoard, StationLinks
from .lan import LanListener

FRONTEND_DIR = Path(__file__).resolve().parents[3] / "frontend" / "dist"

_INFRA_STATUS = {
    ErrorCode.AGGREGATE_CONFLICT: 409,
    ErrorCode.UNKNOWN_COMMAND: 404,
    ErrorCode.UNKNOWN_QUERY: 404,
    ErrorCode.INTEGRITY_FAILURE: 503,
}


class LoginInput(BaseModel):
    passcode: SecretStr


class ColumnsInput(BaseModel):
    headers: dict[str, str]            # a bill's header label -> what the column is ("" = not used)
    save: bool = True                  # remember this for every later bill of the same export format


class TrialJudgment(BaseModel):
    trialId: str
    correct: bool
    reason: str = ""
    truthBatch: str = ""
    truthExp: str = ""
    note: str = ""


def build_container(db_url: str | None = None) -> dict:
    db_url = db_url or os.environ.get("RXPHARMA_DB", "sqlite:///rxpharma.db")
    db = Database(db_url)
    db.create_all()

    clock = Clock(node_id=os.environ.get("RXPHARMA_NODE", "node-0"))
    idgen = IdGen(Rng())
    event_store = EventStore(clock, idgen)
    projections = ProjectionRegistry()
    query_bus = QueryBus(db)
    from ..kernel.changes import ChangeFeed
    from ..kernel.integrity import GetIntegrityQuery, IntegrityGuard
    from ..kernel.metrics import GetLatencyQuery, LatencyTracker
    latency = LatencyTracker()
    integrity = IntegrityGuard(db)
    changes = ChangeFeed()
    command_bus = CommandBus(db, event_store, projections, clock, idgen, query_bus,
                             latency=latency, integrity=integrity, changes=changes)
    query_bus.register(GetLatencyQuery(latency))
    query_bus.register(GetIntegrityQuery(integrity))

    for context in (admin, receiving, inventory, ledger, search, doctors, customer, compliance, billing, printing, notifications, procurement, payments, messaging, delivery, mailbox, reporting, prescriptions):
        context.register(command_bus, query_bus, projections)

    # HAL printer adapter + the print-outbox drain service — wired only here
    # (ADR-015). The drain runs off the command path (main.py starts the sweep).
    from ..contexts.printing.adapters import FilePrinter
    from ..contexts.printing.service import PrintService
    print_dir = os.environ.get("RXPHARMA_PRINT_DIR", os.path.join(os.getcwd(), "print_out"))
    print_service = PrintService(db, FilePrinter(print_dir), Clock(node_id="printer"))

    # WhatsApp courier (ADR-019) behind its port + the messaging-outbox drain —
    # opt-in, one-to-one, offline-queued. Wired only here.
    from ..contexts.messaging import FileCourier, MessagingService
    msg_dir = os.environ.get("RXPHARMA_MSG_DIR", os.path.join(os.getcwd(), "msg_out"))
    messaging_service = MessagingService(db, FileCourier(msg_dir), Clock(node_id="courier"))

    # OCR device (Module 11) behind its port — proposals only; verify gate enforced.
    from ..contexts.receiving.adapters import DemoOcrEngine
    from ..contexts.receiving.handlers import OcrProposeQuery
    query_bus.register(OcrProposeQuery(DemoOcrEngine()))

    # Expiry sweep (Module 02 / INV-13) — background job; runs off the request path.
    from ..contexts.inventory.sweep import ExpirySweepService
    expiry_sweep = ExpirySweepService(command_bus, query_bus, clock)

    # Reading photos and scanned bills: a separate low-priority process on a PC that
    # can afford it, nothing on one that cannot (phones read for it). RXPHARMA_READER:
    # auto (default) | worker | local | off.
    from ..contexts.mailbox.reading import GetReaderQuery, make_reader
    reader = make_reader(os.environ.get("RXPHARMA_READER", "auto"), latency)
    query_bus.register(GetReaderQuery(reader))

    # Mailbox (Receiving import, Stage 1) — IMAP fetch of distributor bills OFF the
    # request path. The app password is sealed by DPAPI (crypto adapter) and the
    # mailbox is opened read-only. ConfigureMailboxHandler needs the crypto
    # adapter, so it is wired here (like the OCR query), not in register().
    from ..contexts.mailbox import ConfigureMailboxHandler
    from ..contexts.mailbox.columnmaps import ColumnMapStore
    from ..contexts.mailbox.crypto import DpapiCrypto
    from ..contexts.mailbox.fetcher import ImapMailFetcher
    from ..contexts.mailbox.parser import FileBillParser
    from ..contexts.mailbox.service import MailFetchService
    mail_crypto = DpapiCrypto()
    command_bus.register(ConfigureMailboxHandler(mail_crypto))
    bills_dir = os.environ.get("RXPHARMA_BILLS_DIR", os.path.join(os.getcwd(), "bills_in"))
    mail_fetch_service = MailFetchService(db, command_bus, query_bus, mail_crypto, ImapMailFetcher(), FileBillParser(reader, ColumnMapStore(db)), bills_dir, Clock(node_id="mailfetch"))

    # Strip reader (counter + receiving) — OCR of one photographed strip against the
    # batches of that medicine on the shelf. Reads nothing but the read model.
    from ..contexts.receiving.mat_service import MatService
    from ..contexts.receiving.reader import StripReadService
    from ..contexts.receiving.trials import StripTrialService
    strip_reader = StripReadService(query_bus, reader=reader)

    # Who is on which receiving bill right now (phones report while they work).
    from ..contexts.receiving.presence import GetPresenceQuery, PresenceBoard
    presence = PresenceBoard()
    query_bus.register(GetPresenceQuery(presence))

    strip_trials = StripTrialService(db, query_bus, reader=reader)
    stations = StationBoard()
    scans_dir = os.environ.get("RXPHARMA_SCANS_DIR", os.path.join(os.getcwd(), "scans_in"))
    mats = MatService(db, command_bus, reader, stations, changes,
                      os.environ.get("RXPHARMA_MATS_DIR", os.path.join(os.getcwd(), "mats_in")), scans_dir,
                      trials=strip_trials)

    # start-up integrity check — fail closed (Database §12). Only what was written
    # since the last verified point; main.py re-checks the whole log in the background.
    integrity.verify_new()

    # read models whose rules changed since they were built are refolded from the log
    projections.rebuild_outdated(db)

    return {
        "db": db,
        "command_bus": command_bus,
        "query_bus": query_bus,
        "projections": projections,
        "event_store": event_store,
        "clock": clock,
        "idgen": idgen,
        "print_service": print_service,
        "messaging_service": messaging_service,
        "expiry_sweep": expiry_sweep,
        "mail_fetch_service": mail_fetch_service,
        "strip_reader": strip_reader,
        "strip_trials": strip_trials,
        "reader": reader,
        "tokens": access.TokenStore(),
        "login_limiter": access.AttemptLimiter(),
        "latency": latency,
        "integrity": integrity,
        "changes": changes,
        "devices": DeviceRegistry(db, clock),
        "pairing_codes": PairingCodes(),
        "pair_limiter": access.AttemptLimiter(),
        "tls_dir": os.environ.get("RXPHARMA_TLS_DIR", os.path.join(os.getcwd(), "tls")),
        "presence": presence,
        "stations": stations,
        "station_links": StationLinks(db),
        "mats": mats,
        "scans_dir": scans_dir,
        "rx_dir": os.environ.get("RXPHARMA_RX_DIR", os.path.join(os.getcwd(), "prescriptions_in")),
    }


def _denied(message: str) -> JSONResponse:
    return JSONResponse(status_code=403, content=Rejection(
        code=ErrorCode.PERMISSION_DENIED.value, rule="device.scope", message=message).model_dump())


def _reader_message(exc: Exception) -> str:
    from ..contexts.mailbox.reading import ReaderUnavailable
    if isinstance(exc, ReaderUnavailable):
        return f"This PC does not read photos ({exc}). Scan with a phone instead."
    return str(exc)


def create_app(db_url: str | None = None) -> FastAPI:
    container = build_container(db_url)
    app = FastAPI(title="RxPharma Backend", version="0.0.0")
    app.state.container = container
    app.state.lan = LanListener(app, container["db"], container["tls_dir"],
                                announce=os.environ.get("RXPHARMA_MDNS", "1") != "0")

    @app.middleware("http")
    async def require_access(request: Request, call_next):
        path = request.url.path
        remote = not access.is_local(access.client_host(request))
        if remote and path != "/health" and request.url.scheme != "https":
            return JSONResponse(status_code=403, content={"ok": False, "message": "Use HTTPS for network access."})
        public = (request.method, path) in {
            ("GET", "/health"), ("GET", "/capture"), ("POST", "/auth/login"), ("POST", "/pair"),
        }
        key = None if public else device_key(request.headers.get("authorization"))
        if key is not None:
            # A paired device is that device however it connects (also over loopback, e.g.
            # a phone on USB through `adb reverse`): its key says who it is, and a phone
            # may only do scanner work.
            device_api = request.headers.get("x-rxpharma-device-api", "")
            if device_api.isdigit() and int(device_api) < MIN_DEVICE_API:
                return JSONResponse(status_code=426, content={
                    "ok": False, "message": "Update the RxPharma app on this phone to work with this shop's PC."})
            device = container["devices"].resolve(key)
            if device is None:
                return JSONResponse(status_code=401, content={
                    "ok": False, "message": "This device is not paired with this shop, or was removed."})
            if device["scope"] == "scanner" and not scanner_may_call(path):
                return JSONResponse(status_code=403, content={"ok": False, "message": "A phone cannot do that."})
            request.state.device = device
            return await call_next(request)
        if not public and remote:
            if not access.is_configured(container["db"]):
                return JSONResponse(status_code=403, content={"ok": False, "message": "Network access is not configured."})
            if not container["tokens"].check(access.bearer(request)):
                return JSONResponse(status_code=401, content={"ok": False, "message": "Sign in to this shop."})
        return await call_next(request)

    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Content-Type", "Authorization", "X-Capture-Meta"],
    )

    @app.post("/auth/login")
    def login(data: LoginInput, request: Request):
        if not access.is_configured(container["db"]):
            return JSONResponse(status_code=403, content={"ok": False, "message": "Set the shop passcode on the local computer first."})
        host = access.client_host(request)
        limiter = container["login_limiter"]
        remaining = limiter.locked_for(host)
        if remaining > 0:
            return JSONResponse(status_code=429, headers={"Retry-After": str(int(remaining) + 1)},
                                content={"ok": False, "message": "Too many attempts. Try again later."})
        passcode = data.passcode.get_secret_value()
        if len(passcode) > 256 or not access.verify_passcode(container["db"], passcode):
            limiter.record_failure(host)
            return JSONResponse(status_code=401, content={"ok": False, "message": "Incorrect passcode."})
        limiter.record_success(host)
        token, ttl = container["tokens"].issue()
        return JSONResponse(content={"token": token, "expiresIn": ttl}, headers={"Cache-Control": "no-store"})

    @app.post("/auth/logout")
    def logout(request: Request) -> dict:
        container["tokens"].revoke(access.bearer(request))
        return {"ok": True}

    @app.get("/capture", response_class=HTMLResponse)
    def capture_page() -> str:
        from .capture_page import PAGE
        return PAGE

    @app.get("/health")
    def health() -> dict:
        # also the version handshake: a phone checks it can work with this server
        return {"ok": True, "offline": True, "app": APP_VERSION, "api": API_LEVEL,
                "minDeviceApi": MIN_DEVICE_API, "server": network.server_name()}

    @app.post("/printing/preview")
    def printing_preview(data: PreviewPrint):
        from ..contexts.printing.renderer import render_bill, sample_bill
        document = container["query_bus"].dispatch(Query(name="printing.getBill", params={"saleId": data.saleId})).data if data.saleId else sample_bill(data.settings.pharmacy.model_dump())
        if not document:
            return JSONResponse(status_code=404, content={"message": "Saved bill not found."})
        layout = getattr(data.settings.printing, data.mode)
        try:
            return render_bill(document, layout.model_dump(), data.mode, preview=data.guides, test=not data.saleId)
        except ValueError as error:
            return JSONResponse(status_code=422, content={"message": str(error)})

    @app.get("/printing/output/{job_id}")
    def printing_output(job_id: str):
        result = container["query_bus"].dispatch(Query(name="printing.getOutput", params={"jobId": job_id})).data
        if result is None:
            return JSONResponse(status_code=404, content={"message": "Print request not found."})
        return JSONResponse(content=result, headers={"Cache-Control": "no-store"})

    @app.get("/strip/bills")
    def trial_bills() -> list:
        rows = container["query_bus"].dispatch(Query(name="mailbox.getInbound", params={})).data
        return [row for row in rows if row.get("parseStatus") == "parsed"]

    @app.post("/strip/trials/read")
    async def trial_read(request: Request, fetch_id: str = ApiQuery("", alias="fetchId"),
                         filename: str = "", max_side: int | None = ApiQuery(None, alias="maxSide", ge=640, le=4096),
                         capture: str = ApiQuery("", max_length=2000)):
        data = await request.body()
        if not data or len(data) > 20 * 1024 * 1024:
            return JSONResponse(status_code=400, content={"ok": False, "message": "Send an image of up to 20 MB."})
        meta = None
        if capture:
            try:
                meta = json.loads(capture)
            except ValueError:
                return JSONResponse(status_code=400, content={"ok": False, "message": "capture must be JSON."})
        try:
            return await run_in_threadpool(container["strip_trials"].read, data, filename, fetch_id, max_side,
                                           meta if isinstance(meta, dict) else None)
        except (ReaderBusy, ReaderUnavailable) as exc:
            return JSONResponse(status_code=503, content={"ok": False, "message": _reader_message(exc)})

    @app.post("/strip/judge")
    def judge_trial(data: TrialJudgment) -> dict:
        return container["strip_trials"].judge(data.trialId, data.correct, data.reason,
                                              data.truthBatch, data.truthExp, data.note)

    @app.get("/strip/summary")
    def trial_summary() -> dict:
        return container["strip_trials"].summary()

    @app.get("/strip/trials")
    def trial_list(limit: int = ApiQuery(300, ge=1, le=5000), unjudged: bool = False) -> list:
        return container["strip_trials"].trials(limit, unjudged)

    @app.get("/strip/experiment")
    def trial_experiment(min_judged: int = ApiQuery(100, alias="minJudged", ge=1, le=100000)) -> dict:
        return container["strip_trials"].experiment(min_judged)

    @app.get("/strip/export")
    def trial_export() -> Response:
        return Response(container["strip_trials"].export(), media_type="application/json",
                        headers={"Content-Disposition": 'attachment; filename="strip-trials.json"'})

    # Operational trigger for the mailbox sweep (the "Fetch now" button). Runs the
    # service directly, off the command bus, so it never nests a SQLite write tx.
    @app.post("/mailbox/fetch")
    def mailbox_fetch() -> dict:  # noqa: ANN202
        svc = container.get("mail_fetch_service")
        if svc is None:
            return {"fetched": 0, "skipped": "unavailable"}
        return svc.fetch_once()

    @app.post("/mailbox/bring-in/{fetch_id}")
    def mailbox_bring_in(fetch_id: str) -> dict:  # noqa: ANN202
        """Take a read bill into receiving as an invoice + open receipt. Off the
        command bus for the same reason as the sweep: it dispatches several
        commands and must not nest them inside one write transaction."""
        svc = container.get("mail_fetch_service")
        if svc is None:
            return {"ok": False, "reason": "unavailable"}
        return svc.bring_in(fetch_id)

    @app.get("/mailbox/columns/{fetch_id}")
    def mailbox_columns(fetch_id: str) -> dict:  # noqa: ANN202
        """The columns of a tabular bill and what each was taken for, to be confirmed by a person."""
        svc = container.get("mail_fetch_service")
        return svc.columns(fetch_id) if svc is not None else {"ok": False, "reason": "unavailable"}

    @app.post("/mailbox/columns/{fetch_id}")
    def mailbox_set_columns(fetch_id: str, data: ColumnsInput) -> dict:  # noqa: ANN202
        """Read the bill again with the columns the person confirmed, and remember them if asked."""
        svc = container.get("mail_fetch_service")
        if svc is None:
            return {"ok": False, "reason": "unavailable"}
        return svc.apply_columns(fetch_id, data.headers, data.save)

    @app.post("/strip/read")
    async def strip_read(request: Request, med_id: str = ApiQuery("", alias="medId"),
                         max_side: int | None = ApiQuery(None, alias="maxSide", ge=640, le=4096)):
        """Read one photographed strip, against the shelf batches of `medId` when one
        is given and as a bare transcription when it is not.

        The image arrives as the raw request body rather than as multipart, which
        keeps a file-upload dependency out of an offline desktop app. Unlike the
        mailbox sweep this runs on the request path on purpose: the pharmacist is
        holding the strip and waiting for the answer.
        """
        svc = container.get("strip_reader")
        if svc is None:
            return JSONResponse(status_code=503, content={"verdict": "unmatched", "reason": "reader unavailable"})
        container["latency"].mark_counter_activity()   # someone is billing: background reading waits
        data = await request.body()
        if not data or len(data) > 20 * 1024 * 1024:
            return JSONResponse(status_code=400, content={"verdict": "unmatched", "reason": "Send an image of up to 20 MB."})
        try:
            return await run_in_threadpool(svc.read, data, med_id, max_side)
        except (ReaderBusy, ReaderUnavailable) as exc:
            return JSONResponse(status_code=503, content={"verdict": "unmatched", "reason": _reader_message(exc)})

    @app.post("/command")
    def command(cmd: Command, request: Request):  # noqa: ANN202
        if cmd.name.startswith("device."):
            return _denied("Devices are paired and removed from Settings, not by command.")
        device = getattr(request.state, "device", None)
        if device is not None:
            if device["scope"] == "scanner" and cmd.name not in SCANNER_COMMANDS:
                return _denied("A phone cannot do that.")
            # who did it comes from the device key, never from what the request says
            cmd = cmd.model_copy(update={"actor": device["owner"] or device["name"], "device": device["deviceId"]})
        try:
            return container["command_bus"].dispatch(cmd).model_dump()
        except DomainRejection as dr:
            return JSONResponse(
                status_code=422,
                content=Rejection(code=dr.code.value, rule=dr.rule, message=dr.message).model_dump(),
            )
        except InfraError as ie:
            return JSONResponse(
                status_code=_INFRA_STATUS.get(ie.code, 503),
                content=Rejection(code=ie.code.value, rule=ie.code.value, message=ie.message).model_dump(),
            )

    @app.post("/query")
    def query(q: Query, request: Request):  # noqa: ANN202
        device = getattr(request.state, "device", None)
        if device is not None and device["scope"] == "scanner" and q.name not in SCANNER_QUERIES:
            return _denied("A phone cannot see that.")
        try:
            return container["query_bus"].dispatch(q).model_dump()
        except InfraError as ie:
            return JSONResponse(
                status_code=_INFRA_STATUS.get(ie.code, 400),
                content=Rejection(code=ie.code.value, rule=ie.code.value, message=ie.message).model_dump(),
            )

    from .devices_api import mount as mount_device_routes
    from .events_api import mount as mount_event_routes
    from .prescriptions_api import mount as mount_prescription_routes
    from .receiving_api import mount as mount_receiving_routes
    from .station_api import mount as mount_station_routes
    mount_device_routes(app, container)
    mount_event_routes(app, container)
    mount_prescription_routes(app, container)
    mount_receiving_routes(app, container)
    mount_station_routes(app, container)

    if FRONTEND_DIR.is_dir():
        app.mount("/app", StaticFiles(directory=FRONTEND_DIR, html=True), name="desktop")

    return app
