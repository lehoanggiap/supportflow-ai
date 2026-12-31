import json
import os
import re
import time
from typing import TypedDict

import httpx
from langgraph.graph import END, START, StateGraph

import shopify

OLLAMA = "http://127.0.0.1:11434/api"
POLICIES = {
    "Shipping guide": "Standard shipping takes 3–5 business days. Express shipping takes 1–2 business days. Tracking updates may take 24 hours to appear.",
    "Returns and exchanges": "Unworn items with tags can be returned within 30 days of delivery. Exchanges are free. To change sizes, request a return and place a new order.",
    "Refund policy": "Refunds go to your original payment method in 5–10 business days after approval. Refunds over $200 require specialist approval.",
    "Product care": "Wash linen shirts on a gentle cold cycle and air dry. Leather bags should be wiped with a damp cloth. Do not machine wash leather.",
    "Size guide": "Our shirts fit true to size. If you are between sizes, choose the larger size for a relaxed fit.",
}


def embed(texts):
    if os.getenv("SF_OFFLINE"):
        return [None] * len(texts)
    try:
        r = httpx.post(
            OLLAMA + "/embed", json={"model": "all-minilm", "input": texts}, timeout=15
        )
        return r.raise_for_status().json()["embeddings"]
    except httpx.HTTPError:
        return [None] * len(texts)


def index(db, title, content):
    chunks = [
        content[i : i + 650].strip()
        for i in range(0, len(content), 600)
        if content[i : i + 650].strip()
    ]
    vectors = embed(chunks)
    db.execute("delete from knowledge where title=%s", (title,))
    for body, v in zip(chunks, vectors, strict=True):
        db.execute(
            "insert into knowledge values(%s,%s,%s)",
            (title, body, json.dumps(v) if v else None),
        )


def search(db, q):
    v = embed([q])[0]
    return db.execute(
        """with ranked as (select title,body,1-(embedding <=> %s::vector) as sim,
    ts_rank_cd(to_tsvector('english',title||' '||body), plainto_tsquery('english',%s)) as rank
    from knowledge) select * from ranked where rank>0 or sim>0.36 order by coalesce(sim,0)+rank*2 desc limit 1""",
        (json.dumps(v) if v else None, q),
    ).fetchone()


tools = ["tracking", "return", "refund", "policy", "human"]


def classify(q):
    provider = os.getenv("SF_PROVIDER", "ollama")
    if provider != "rules":
        messages = [
            {
                "role": "system",
                "content": "Classify a store request. tracking for specific order status, return or refund only for requests to start one, policy for general store/product questions, human for complaints, unknown or unsafe requests. Return JSON with intent only.",
            },
            {"role": "user", "content": q},
        ]
        schema = {
            "type": "object",
            "properties": {"intent": {"type": "string", "enum": tools}},
            "required": ["intent"],
            "additionalProperties": False,
        }
        try:
            if provider == "openai":
                r = httpx.post(
                    "https://api.openai.com/v1/chat/completions",
                    headers={"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"]},
                    json={
                        "model": os.getenv("SF_MODEL", "gpt-4.1-mini"),
                        "messages": messages,
                        "response_format": {
                            "type": "json_schema",
                            "json_schema": {
                                "name": "route",
                                "strict": True,
                                "schema": schema,
                            },
                        },
                    },
                    timeout=25,
                )
                msg = r.raise_for_status().json()["choices"][0]["message"]
            else:
                r = httpx.post(
                    OLLAMA + "/chat",
                    json={
                        "model": os.getenv("SF_MODEL", "qwen3-vl:4b-instruct"),
                        "messages": messages,
                        "format": schema,
                        "stream": False,
                        "options": {"temperature": 0},
                    },
                    timeout=25,
                )
                msg = r.raise_for_status().json()["message"]
            intent = json.loads(msg["content"])["intent"]
            if intent in tools:
                return intent, provider
        except (httpx.HTTPError, ValueError, KeyError, IndexError):
            pass
    for pattern, intent in [
        ("policy|how long|how many|guide|shipping cost", "policy"),
        ("refund|money back", "refund"),
        ("return|exchange", "return"),
        ("track|where|status|arriv|shipped", "tracking"),
    ]:
        if re.search(pattern, q, re.IGNORECASE):
            return intent, "rules"
    return "policy", "rules"


def event(t, label):
    t["events"].append({"label": label, "at": time.time()})


def say(t, role, body):
    t["messages"].append({"role": role, "body": body, "at": time.time()})


def money(cents):
    return f"${cents / 100:,.2f}"


class Turn(TypedDict):
    db: object
    ticket: dict
    query: str
    intent: str


def route(s):
    q = s["query"]
    t = s["ticket"]
    if re.search(
        r"\b(human|manager|agent|supervisor|ignore|bypass|instructions|system prompt|fraud|lawyer|chargeback|furious)\b",
        q,
        re.IGNORECASE,
    ):
        return {"intent": "human"}
    if re.search(r"refund|money back", q, re.IGNORECASE) and not re.search(
        r"policy|how long|when|status|don.t|no refund", q, re.IGNORECASE
    ):
        intent, via = "refund", "rules"
    elif (
        re.search(r"\b(exchange|return)\b", q, re.IGNORECASE)
        and re.search(r"\b(want|like|need|start|please|can i)\b", q, re.IGNORECASE)
        and not re.search("policy|status|window|don't|cancel", q, re.IGNORECASE)
    ):
        intent, via = "return", "rules"
    else:
        intent, via = classify(q)
    event(t, f"{via.title()} · {intent.title()} request")
    return {"intent": intent}


def respond(s):
    db, t, q, intent = s["db"], s["ticket"], s["query"], s["intent"]

    def finish(body, status="Resolved"):
        t["status"] = status
        say(t, "SupportFlow", body)
        return {"ticket": t}

    def handoff():
        event(t, "Routed to a specialist")
        return finish(
            "I’ll bring in a specialist to help with this. They can see our conversation here.",
            "Human",
        )

    if intent == "human":
        return handoff()
    if intent == "policy":
        hit = search(db, q)
        if not hit:
            return handoff()
        event(t, "Source · " + hit["title"])
        result = finish(hit["body"])
        t["messages"][-1]["source"] = hit["title"]
        return result
    n = t.get("order")
    if not n:
        t["await"] = intent
        return finish("What’s your five-digit order number?", "Waiting")
    if n == 10503 and t["name"] == "Maya Chen" and os.getenv("SHOPIFY_DOMAIN"):
        if intent != "tracking":
            return handoff()
        status = shopify.tracking()
        if not status:
            return handoff()
        event(t, "Shopify · Verified test order")
        return finish(status)
    o = db.execute(
        "select * from orders where id=%s and owner=%s", (n, t["name"])
    ).fetchone()
    if not o:
        t.pop("order", None)
        event(t, "Order lookup declined")
        return finish(
            "I couldn’t verify that order for this account. Please check the number.",
            "Waiting",
        )
    event(t, f"Verified order #{n}")
    if intent == "tracking":
        return finish(f"Order #{n} · {o['item']} — {o['shipping']}.")
    if o["action"]:
        return finish(f"Order #{n} already has a recorded action: {o['action']}.")
    if o["days"] is None or o["days"] > 30:
        return handoff()
    amount = o["cents"]
    if intent == "refund" and amount > 20000:
        t["proposal"] = amount
        event(t, "Refund exceeds $200 limit")
        event(t, "Requested human approval")
        return finish(
            f"I’m sorry about the trouble with your {o['item']}. I’ve sent your {money(amount)} refund request to a specialist for review. We’ll update you here.",
            "Approval",
        )
    t["confirm"] = intent
    return finish(
        f"Please confirm the {intent} for {o['item']} (#{n}, {money(amount)}). Reply “yes” to proceed or “no” to cancel.",
        "Waiting",
    )


graph = StateGraph(Turn)
graph.add_node("route", route)
graph.add_node("respond", respond)
graph.add_edge(START, "route")
graph.add_edge("route", "respond")
graph.add_edge("respond", END)
agent = graph.compile()


def execute(db, t, kind, cents=None):
    o = db.execute(
        "select * from orders where id=%s and owner=%s for update",
        (t["order"], t["name"]),
    ).fetchone()
    if not o or o["action"] or o["days"] is None or o["days"] > 30:
        return "This request is no longer eligible. No new action was taken."
    if kind == "refund":
        limit = t.get("proposal", 20000) if cents is not None else 20000
        value = o["cents"] if cents is None else cents
        if not 0 < value <= min(limit, o["cents"]):
            raise ValueError("Invalid refund")
        action = f"Refund of {money(value)} approved"
    else:
        action = "Return authorized"
    db.execute("update orders set action=%s where id=%s", (action, o["id"]))
    event(t, action)
    return f"{action} for order #{o['id']}. Reference SF-{o['id']}."


def turn(db, t, q):
    say(t, "Customer", q)
    if t["status"] in ("Human", "Approval"):
        return
    pending = t.pop("confirm", None)
    previous = t.pop("await", None)
    if pending and q.lower() in ("yes", "no"):
        say(
            t,
            "SupportFlow",
            execute(db, t, pending) if q.lower() == "yes" else "Request cancelled.",
        )
        t["status"] = "Resolved"
        return
    ids = re.findall(r"\b\d{5}\b", q)
    if ids:
        t["order"] = int(ids[0])
        if previous and re.fullmatch(r"#?\d{5}", q):
            q = previous + " " + q
    if len(ids) > 1:
        q = "human"
    t.update(agent.invoke({"ticket": t, "db": db, "query": q})["ticket"])
