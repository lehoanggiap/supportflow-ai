import io
import os
import secrets
from contextlib import asynccontextmanager
from typing import Literal
from uuid import UUID

import psycopg
from fastapi import FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field
from pypdf import PdfReader
from pypdf.errors import PyPdfError
from starlette.middleware.trustedhost import TrustedHostMiddleware

import agent as a


def connect():
    return psycopg.connect(
        os.getenv("SF_DB", "postgresql://support:localonly@localhost:55435/support"),
        row_factory=dict_row,
    )


cases = [
    (
        "Maya Chen",
        10482,
        "Atlas Weekender",
        85000,
        2,
        "Damaged item · Refund request",
        "Hi, my Atlas Weekender arrived with a torn strap. Can I get a full refund for order #10482?",
    ),
    (
        "James Wilson",
        10481,
        "Field Jacket",
        16900,
        None,
        "Where is my order?",
        "Can you track order #10481?",
    ),
    (
        "Sofia Reyes",
        10480,
        "Linen Shirt",
        7900,
        5,
        "Size exchange",
        "I need to return my shirt from order #10480.",
    ),
    (
        "Noah Brooks",
        10479,
        "Canvas Tote",
        6400,
        7,
        "Change delivery address",
        "I need a human to help with my address.",
    ),
    (
        "Amelia Park",
        10478,
        "Travel Set",
        34900,
        3,
        "Missing pieces",
        "Please refund my order #10478. Two pieces are missing.",
    ),
    (
        "Liam Davis",
        10477,
        "Weekday Tee",
        3900,
        None,
        "Shipping options",
        "How long does standard shipping take?",
    ),
    (
        "Olivia Hart",
        10476,
        "Leather Belt",
        8900,
        None,
        "Delivery update",
        "Track my order #10476.",
    ),
    (
        "Ethan Kim",
        10475,
        "Crew Sweater",
        12900,
        12,
        "Return request",
        "I want to return #10475.",
    ),
    (
        "Ava Bennett",
        10474,
        "Weekend Cap",
        4900,
        None,
        "Order tracking",
        "Where is #10474?",
    ),
]


def ticket(name, subject):
    return {
        "name": name,
        "subject": subject,
        "status": "Open",
        "messages": [],
        "events": [],
        "version": 0,
    }


def init(db):
    db.execute("""create extension if not exists vector;
    create table if not exists knowledge(title text, body text, embedding vector(384));
    create table if not exists orders(id int primary key,owner text,item text,cents int,days int,shipping text,action text);
    create table if not exists tickets(id serial primary key,data jsonb);
    create table if not exists requests(key uuid primary key, ticket int references tickets);""")
    if db.execute("select 1 from tickets limit 1").fetchone():
        return
    for title, body in a.POLICIES.items():
        a.index(db, title, body)
    for i, (name, n, item, cents, days, subject, q) in enumerate(cases):
        db.execute(
            "insert into orders values (%s,%s,%s,%s,%s,%s,null)",
            (
                n,
                name,
                item,
                cents,
                days,
                f"Delivered {days} days ago"
                if days
                else "In transit · Estimated delivery Friday · Parcel SF" + str(n),
            ),
        )
        t = ticket(name, subject)
        a.say(t, "Customer", q)
        if i == 3:
            t["status"] = "Human"
            a.event(t, "Requested specialist")
        elif i == 5:
            a.say(t, "SupportFlow", a.POLICIES["Shipping guide"])
            t["status"] = "Resolved"
        else:
            t["order"] = n
            a.respond(
                {
                    "ticket": t,
                    "db": db,
                    "query": q,
                    "intent": "refund"
                    if i in [0, 4]
                    else "return"
                    if days
                    else "tracking",
                }
            )
        for e in t["messages"] + t["events"]:
            e["at"] -= 60 * [2, 5, 12, 18, 24, 35, 50, 74, 98][i]
        db.execute("insert into tickets(data) values(%s)", (Jsonb(t),))
    db.execute(
        "insert into orders values(10501,'Maya Chen','Linen Shirt',7900,4,'Delivered 4 days ago',null),(10502,'Maya Chen','Trail Pack',11900,null,'In transit · Estimated delivery Friday · Parcel SF10502',null)"
    )


@asynccontextmanager
async def lifespan(app):
    with connect() as db:
        init(db)
    yield


app = FastAPI(lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)


@app.middleware("http")
async def local(request: Request, call_next):
    if request.headers.get("sec-fetch-site") == "cross-site" or (
        request.method == "POST" and request.headers.get("x-supportflow") != "1"
    ):
        return Response(status_code=403)
    password = os.getenv("SF_PASSWORD")
    if password:
        import base64

        expected = "Basic " + base64.b64encode(("staff:" + password).encode()).decode()
        if not secrets.compare_digest(
            request.headers.get("authorization", ""), expected
        ):
            return Response(
                status_code=401,
                headers={"WWW-Authenticate": 'Basic realm="SupportFlow"'},
            )
    return await call_next(request)


@app.get("/api")
def state():
    with connect() as db:
        tickets = [
            dict(id=r["id"], **r["data"], details=r["details"])
            for r in db.execute(
                """select t.*,to_jsonb(o) details from tickets t left join orders o on o.id=(t.data->>'order')::int and o.owner=t.data->>'name' order by (data->'messages'->-1->>'at')::float desc"""
            )
        ]
        docs = db.execute(
            "select title,count(*) chunks,count(embedding) vectors from knowledge group by title order by title"
        ).fetchall()
        return {
            "tickets": tickets,
            "docs": docs,
            "provider": os.getenv("SF_PROVIDER", "ollama"),
        }


class Action(BaseModel):
    key: UUID
    id: int | None = None
    version: int = 0
    action: Literal["chat", "approve", "reject", "reply", "take", "resolve"]
    text: str = Field(default="", max_length=2000)
    cents: int | None = None


@app.post("/api/action")
def action(req: Action):
    with connect() as db:
        if not db.execute(
            "insert into requests(key) values(%s) on conflict do nothing returning key",
            (req.key,),
        ).fetchone():
            return db.execute(
                "select ticket as id from requests where key=%s", (req.key,)
            ).fetchone()
        q = req.text.strip()
        if req.action in ("chat", "reply") and not q:
            raise HTTPException(422, "Enter a message")
        n = req.id
        if n is None and req.action == "chat":
            t = ticket("Maya Chen", q[:65])
            n = db.execute(
                "insert into tickets(data) values(null) returning id"
            ).fetchone()["id"]
        else:
            row = db.execute(
                "select data from tickets where id=%s for update", (n,)
            ).fetchone()
            if not row:
                raise HTTPException(404, "Unknown ticket")
            t = row["data"]
        if req.version != t["version"]:
            raise HTTPException(
                409, "Conversation changed. Review the latest messages."
            )
        if req.action == "chat":
            a.turn(db, t, q)
        elif req.action in ("approve", "reject"):
            if t["status"] != "Approval":
                raise HTTPException(409, "No pending approval")
            if req.action == "approve":
                if not req.cents or not 0 < req.cents <= t["proposal"]:
                    raise HTTPException(422, "Check refund amount")
                q = a.execute(db, t, "refund", req.cents)
            else:
                q = "Your refund request was declined. Please reply if you have more details."
            a.event(t, "Reviewer decision · " + req.action)
            a.say(t, "Specialist", q)
            t.pop("proposal")
            t["status"] = "Resolved"
        elif t["status"] == "Approval":
            raise HTTPException(409, "Decide the refund first")
        else:
            t.pop("confirm", None)
            t.pop("await", None)
            t["status"] = "Resolved" if req.action == "resolve" else "Human"
            if req.action == "reply":
                a.say(t, "Specialist", q)
            a.event(t, "Specialist · " + req.action)
        t["version"] += 1
        db.execute("update tickets set data=%s where id=%s", (Jsonb(t), n))
        db.execute("update requests set ticket=%s where key=%s", (n, req.key))
        return {"id": n}


@app.post("/api/docs")
def upload(file: UploadFile):
    title = (file.filename or "")[:120]
    raw = file.file.read(2_000_001)
    if len(raw) > 2_000_000 or not title.lower().endswith((".md", ".pdf")):
        raise HTTPException(422, "Use a PDF or Markdown file under 2 MB")
    try:
        body = (
            "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(raw)).pages)
            if title.lower().endswith(".pdf")
            else raw.decode()
        ).strip()
    except (PyPdfError, ValueError, KeyError, TypeError, IndexError, OSError):
        raise HTTPException(422, "Unable to read document")
    if not body or len(body) > 50000 or "\0" in body:
        raise HTTPException(422, "Use 1–50,000 characters of readable text")
    with connect() as db:
        a.index(db, title, body)


app.mount("/", StaticFiles(directory="web/dist", html=True, check_dir=False))
