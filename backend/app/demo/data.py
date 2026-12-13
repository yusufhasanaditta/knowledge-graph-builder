"""Deterministic demo content: 3 historical meetings (seeded memory) + a replayable live meeting
whose statements deliberately conflict with earlier decisions. Zero network required."""
from __future__ import annotations

# Fixture helpers ----------------------------------------------------------------------------
def N(label, type_="concept", summary="", conf=0.9, speaker=None):
    return {"label": label, "type": type_, "summary": summary, "confidence": conf, "speaker": speaker}


def E(source, target, relation="relates_to"):
    return {"source": source, "target": target, "relation": relation}


def A(task, owner, deadline=None):
    return {"task": task, "owner": owner, "deadline": deadline}


# Historical meetings ---------------------------------------------------------------------------
HISTORICAL = {
    "ws_default": [
        {
            "title": "Q3 Architecture Planning (Sep 10)",
            "days_ago": 94,
            "lines": [
                ("Sarah", "We need to replace legacy session auth. The plan is an OAuth2 migration in Q3."),
                ("Dev", "For tokens we agreed to use Redis as the token store with a 15 minute TTL."),
                ("Marcus", "Public API rate limit stays at 500 rpm per client until we have better capacity numbers."),
                ("Dev", "The API Gateway will front all mobile traffic."),
            ],
            "extract": {
                "nodes": [
                    N("OAuth2 Migration", "concept", "Replace legacy session auth with OAuth2 during Q3."),
                    N("Redis Token Store", "decision", "Tokens stored in Redis with a 15 minute TTL."),
                    N("API Rate Limit", "decision", "Public API rate limit fixed at 500 rpm per client."),
                    N("API Gateway", "system", "Gateway fronts all mobile traffic."),
                    N("Legacy Session Auth", "system", "Cookie-based session auth being retired."),
                ],
                "edges": [
                    E("OAuth2 Migration", "Legacy Session Auth", "relates_to"),
                    E("OAuth2 Migration", "Redis Token Store", "depends_on"),
                    E("API Gateway", "API Rate Limit", "implements"),
                ],
                "action_items": [A("Draft OAuth2 migration RFC", "Sarah", "Sep 17")],
            },
        },
        {
            "title": "Security Review (Sep 24)",
            "days_ago": 80,
            "lines": [
                ("Priya", "No mobile release ships before security signs off on the OAuth2 migration."),
                ("Priya", "External penetration test is scheduled for October 20."),
                ("Dev", "Refresh tokens must be rotated on every use."),
            ],
            "extract": {
                "nodes": [
                    N("Security Sign-off Gate", "decision", "No mobile release before security signs off on the OAuth2 migration."),
                    N("Penetration Test", "claim", "External penetration test scheduled for October 20."),
                    N("Refresh Token Rotation", "decision", "Refresh tokens are rotated on every use."),
                    N("OAuth2 Migration", "concept", "Security review of the OAuth2 migration."),
                ],
                "edges": [
                    E("Security Sign-off Gate", "OAuth2 Migration", "depends_on"),
                    E("Penetration Test", "Security Sign-off Gate", "part_of"),
                    E("Refresh Token Rotation", "OAuth2 Migration", "part_of"),
                ],
                "action_items": [A("Book external pen-test vendor", "Priya", "Oct 1")],
            },
        },
        {
            "title": "Sprint 12 Sync (Oct 1)",
            "days_ago": 73,
            "lines": [
                ("Marcus", "Given the security gate, the mobile launch is frozen until November 1 pending security sign-off."),
                ("Sarah", "Mobile Release scope is login, profile and payments."),
                ("Dev", "We will keep Postgres as the primary database."),
            ],
            "extract": {
                "nodes": [
                    N("Mobile Launch Freeze", "decision", "Launch frozen until November 1 pending security sign-off."),
                    N("Mobile Release", "concept", "Scope: login, profile and payments."),
                    N("Postgres", "system", "Primary database."),
                    N("Security Sign-off Gate", "decision", "Launch waits for security sign-off."),
                ],
                "edges": [
                    E("Mobile Launch Freeze", "Mobile Release", "decides"),
                    E("Security Sign-off Gate", "Mobile Release", "blocks"),
                ],
                "action_items": [A("Update launch calendar to November 1", "Marcus", "Oct 3")],
            },
        },
    ],
    "ws_partner": [
        {
            "title": "Partner Kickoff (Oct 5)",
            "days_ago": 69,
            "lines": [("Paula", "Our mobile launch date is December 3.")],
            "extract": {
                "nodes": [N("Partner Launch Date", "decision", "Partner mobile launch date is December 3.")],
                "edges": [],
                "action_items": [],
            },
        }
    ],
}

SPEAKERS = {"Speaker 0": "Sarah", "Speaker 1": "Marcus", "Speaker 2": "Priya", "Speaker 3": "Dev"}

# Live demo meeting (replay). t = seconds from start. --------------------------------------------
DEMO_TITLE = "Architecture Sync #4 - Mobile Launch"
DEMO_SCRIPT = [
    {"t": 2, "speaker": "Sarah", "text": "Okay, let's start. Today is about the OAuth2 migration and the mobile launch plan.", "slide": "slide1",
     "extract": {"nodes": [N("OAuth2 Migration", "concept", "Team is migrating legacy session auth to OAuth2.", speaker="Sarah"),
                           N("Mobile Release", "concept", "Upcoming mobile app release.", speaker="Sarah")],
                 "edges": [E("OAuth2 Migration", "Mobile Release", "relates_to")]}},
    {"t": 12, "speaker": "Dev", "text": "Status on auth: the authorization server is up, and the API Gateway now validates JWT access tokens.",
     "extract": {"nodes": [N("Authorization Server", "system", "OAuth2 authorization server is deployed.", speaker="Dev"),
                           N("API Gateway", "system", "Gateway validates JWT access tokens.", speaker="Dev"),
                           N("JWT Access Tokens", "concept", "Short-lived JWT access tokens.", speaker="Dev")],
                 "edges": [E("Authorization Server", "OAuth2 Migration", "part_of"), E("API Gateway", "JWT Access Tokens", "implements"),
                           E("API Gateway", "Authorization Server", "depends_on")]}},
    {"t": 24, "speaker": "Dev", "text": "Token lookups go through Redis. I'm a bit worried about latency under load though."},
    {"t": 31, "speaker": "Sarah", "text": "Dev, can you benchmark Redis token lookup latency by Friday?",
     "extract": {"nodes": [N("Redis Token Store", "system", "Redis stores and serves token lookups; latency under load is a concern.", speaker="Dev")],
                 "edges": [E("OAuth2 Migration", "Redis Token Store", "depends_on")],
                 "action_items": [A("Benchmark Redis token lookup latency", "Dev", "Friday")]}},
    {"t": 42, "speaker": "Dev", "text": "Sure, I'll benchmark it with production-like traffic."},
    {"t": 50, "speaker": "Marcus", "text": "On the release: the business wants the mobile launch earlier. Let's set the mobile launch date for October 15.", "slide": "slide2",
     "extract": {"nodes": [N("Mobile Launch Date", "decision", "Mobile launch date set for October 15.", 0.94, "Marcus")],
                 "edges": [E("Mobile Launch Date", "Mobile Release", "decides")]}},
    {"t": 63, "speaker": "Priya", "text": "Hold on. The OAuth2 migration blocks the mobile release. The penetration test isn't done yet.",
     "extract": {"nodes": [N("Penetration Test", "concept", "Pen test of the new auth flow is not finished.", speaker="Priya")],
                 "edges": [E("OAuth2 Migration", "Mobile Release", "blocks"), E("Penetration Test", "Mobile Release", "blocks")]}},
    {"t": 74, "speaker": "Priya", "text": "Who owns the security sign-off for the token rotation work?",
     "extract": {"nodes": [N("Who Owns Security Sign-off?", "question", "Unclear owner for the security sign-off of token rotation.", speaker="Priya"),
                           N("Refresh Token Rotation", "concept", "Rotating refresh tokens on each use.", speaker="Priya")],
                 "edges": [E("Who Owns Security Sign-off?", "Refresh Token Rotation", "relates_to")]}},
    {"t": 84, "speaker": "Sarah", "text": "Good question, let's park that for now and come back to it."},
    {"t": 92, "speaker": "Marcus", "text": "Second topic. Partners are hitting the API rate limit. I propose we raise it to 1000 rpm per client.", "slide": "slide3",
     "extract": {"nodes": [N("API Rate Limit Increase", "claim", "Proposal to raise the public API rate limit to 1000 rpm per client.", 0.9, "Marcus")],
                 "edges": [E("API Rate Limit Increase", "API Gateway", "relates_to")]}},
    {"t": 104, "speaker": "Dev", "text": "The gateway can handle it if we add a second Redis replica. That replica depends on the infra budget."},
    {"t": 112, "speaker": "Sarah", "text": "We decided to add a second Redis replica for the token store.",
     "extract": {"nodes": [N("Add Redis Replica", "decision", "Add a second Redis replica for the token store.", 0.9, "Sarah"),
                           N("Infra Budget", "concept", "Budget required for additional infrastructure.", speaker="Dev")],
                 "edges": [E("Add Redis Replica", "Redis Token Store", "decides"), E("Add Redis Replica", "Infra Budget", "depends_on"),
                           E("API Rate Limit Increase", "Add Redis Replica", "depends_on")]}},
    {"t": 122, "speaker": "Marcus", "text": "Marcus will get the infra budget approved by next Wednesday.",
     "extract": {"action_items": [A("Get infra budget approved for Redis replica", "Marcus", "next Wednesday")]}},
    {"t": 131, "speaker": "Priya", "text": "For the record, my email is priya.k@example.com and the staging api key is sk-test-51HxQ2abcdEFGhijk. Please don't share it.",
     "extract": None},
    {"t": 142, "speaker": "Priya", "text": "I'll write the threat model for the token rotation flow before the pen test.",
     "extract": {"nodes": [N("Threat Model", "concept", "Threat model for the refresh token rotation flow.", speaker="Priya")],
                 "edges": [E("Threat Model", "Refresh Token Rotation", "relates_to"), E("Threat Model", "Penetration Test", "relates_to")],
                 "action_items": [A("Write threat model for token rotation flow", "Priya", "before pen test")]}},
    {"t": 154, "speaker": "Sarah", "text": "Should mobile use PKCE for the login flow, or a custom token exchange?",
     "extract": {"nodes": [N("PKCE vs Custom Exchange?", "question", "Open question: PKCE or a custom token exchange for mobile login.", speaker="Sarah"),
                           N("Mobile Login Flow", "system", "Login flow for the mobile app.", speaker="Sarah")],
                 "edges": [E("PKCE vs Custom Exchange?", "Mobile Login Flow", "relates_to"), E("Mobile Login Flow", "Mobile Release", "part_of"),
                           E("Mobile Login Flow", "OAuth2 Migration", "depends_on")]}},
    {"t": 166, "speaker": "Dev", "text": "PKCE. It's the standard for public clients. Let's go with PKCE for the mobile login.",
     "extract": {"nodes": [N("Use PKCE for Mobile", "decision", "Mobile login uses OAuth2 Authorization Code + PKCE.", 0.93, "Dev")],
                 "edges": [E("Use PKCE for Mobile", "PKCE vs Custom Exchange?", "answers"), E("Use PKCE for Mobile", "Mobile Login Flow", "decides")]}},
    {"t": 178, "speaker": "Sarah", "text": "Great. Marcus, can you update the launch calendar after we resolve the date conflict?",
     "extract": {"action_items": [A("Update the launch calendar after resolving the date conflict", "Marcus", None)]}},
    {"t": 188, "speaker": "Sarah", "text": "Thanks everyone, that's it for today."},
]

SLIDES = {
    "slide1": ("OAuth2 Migration - Status", ["Authorization server: deployed", "API Gateway validates JWTs", "Token store: Redis", "Next: mobile login flow"]),
    "slide2": ("Mobile Release Plan", ["Scope: login, profile, payments", "Proposed launch: Oct 15", "Dependency: security sign-off", "Pen test: pending"]),
    "slide3": ("API Rate Limits", ["Current: 500 rpm / client", "Partner demand: ~900 rpm", "Proposal: 1000 rpm", "Needs: 2nd Redis replica"]),
}


def slide_svg(key: str) -> bytes:
    from html import escape

    title, bullets = SLIDES[key]
    items = "".join(
        f'<circle cx="90" cy="{214 + i * 62}" r="7" fill="#6366f1"/><text x="116" y="{222 + i * 62}" font-size="30" fill="#1e293b">{escape(b)}</text>'
        for i, b in enumerate(bullets)
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="720" viewBox="0 0 1280 720" font-family="Segoe UI, Arial, sans-serif">'
        '<rect width="1280" height="720" fill="#f8fafc"/><rect width="1280" height="12" fill="#6366f1"/>'
        f'<text x="80" y="130" font-size="52" font-weight="700" fill="#0f172a">{escape(title)}</text>'
        f'<line x1="80" y1="160" x2="1200" y2="160" stroke="#cbd5e1" stroke-width="2"/>{items}'
        '<text x="80" y="680" font-size="20" fill="#94a3b8">Architecture Sync #4</text></svg>'
    ).encode()


def slide_ocr(key: str) -> str:
    title, bullets = SLIDES[key]
    return title + ". " + ". ".join(bullets)
