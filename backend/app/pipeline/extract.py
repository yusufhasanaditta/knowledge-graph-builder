"""Transcript -> structured Extraction. LLM when a free key is configured, otherwise a
deterministic rule-based extractor so the app stays fully functional offline."""
from __future__ import annotations

import re

from ..providers.llm import get_llm, wrap_data
from ..schemas import Extraction, XAction, XEdge, XNode

SYSTEM = """You build a live knowledge graph from a meeting or lecture transcript window.
Extract ONLY what is actually said:
- nodes: concept (topic/idea), decision (something agreed or decided), system (software/component/service/tool),
  question (open, unanswered question), claim (factual statement with a date, number or commitment).
  Labels: 1-5 words, Title Case, reuse an EXISTING label verbatim when it refers to the same thing.
  summary: one sentence with the concrete details (dates, numbers, owners).
- edges between node labels with relation in: depends_on, blocks, part_of, contradicts, relates_to, decides, answers, implements.
- action_items: concrete tasks someone committed to or was asked to do; owner = speaker name/label who will do it; deadline as said.
Prefer fewer, high-quality nodes. Skip greetings and small talk. Return empty lists if nothing new."""


async def extract_llm(window: str, existing_labels: list[str]) -> Extraction | None:
    user = (
        f"EXISTING NODE LABELS: {', '.join(existing_labels[-60:]) or '(none)'}\n\n"
        f"TRANSCRIPT WINDOW (speaker [mm:ss]: text):\n{wrap_data(window)}"
    )
    return await get_llm().structured(SYSTEM, user, Extraction)


# =========================================================================== offline extractor
_STOP = set(
    """a an the and or but if then so to of in on at for from by with about as is are was were be been being this that these
    those it its we our you your they their i me my he she him her them us do does did done have has had will would can could
    should shall may might must not no yes ok okay right yeah also just really very let lets let's what which who whom how why
    when where there here all any some more most other such only own same than too into over under again further once both each
    few up down out off now going gonna want think know say said get got make made need needs one two next""".split()
)

_TECH = {
    "api", "apis", "service", "services", "database", "db", "server", "cache", "gateway", "queue", "pipeline", "cluster",
    "redis", "postgres", "postgresql", "mysql", "kafka", "kubernetes", "k8s", "docker", "aws", "gcp", "azure", "s3", "lambda",
    "oauth", "oauth2", "jwt", "sso", "cdn", "frontend", "backend", "sdk", "app", "microservice", "endpoint", "websocket",
    "graphql", "rest", "mongodb", "elasticsearch", "terraform", "ci", "cd", "react", "next.js", "fastapi", "python",
    "model", "llm", "network", "router", "compiler", "algorithm", "stack", "heap", "kernel", "protocol",
}

_DECISION = re.compile(
    r"\b(?:we(?:'ve| have)? (?:decided|agreed)(?: to| that| on)?|let'?s go with|we(?:'ll| will) go with|we(?:'re| are) going with|"
    r"the decision is(?: to| that)?|decision:|we(?:'re| are) going to|approved|final answer is|it'?s settled[:,]?)\s+(.*)",
    re.I,
)
_ACTION = re.compile(
    r"\b(?:(?i:i'?ll|i will|i can take|i'?m going to|can you|could you|please|action item[:,]?|todo[:,]?)|"
    r"(?P<name>[A-Z][a-z]+) (?:will|is going to)|(?P<name2>[A-Z][a-z]+), (?:can|could) you)\s+(?P<task>.+)",
)
_DEADLINE = re.compile(
    r"\b(?:by|before|until|on|due)\s+((?:next |this )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|"
    r"today|tonight|end of (?:the )?(?:day|week|month|sprint|quarter)|eod|eow|next week|"
    r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]* \d{1,2}(?:st|nd|rd|th)?|q[1-4]))",
    re.I,
)
_REL = [
    (re.compile(r"\b(?:is )?blocked by\b", re.I), "blocks", True),
    (re.compile(r"\bblocks?\b|\bblocking\b", re.I), "blocks", False),
    (re.compile(r"\bdepends? on\b|\brequires?\b|\bneeds?\b|\brelies on\b", re.I), "depends_on", False),
    (re.compile(r"\b(?:is )?part of\b|\bbelongs to\b", re.I), "part_of", False),
    (re.compile(r"\bimplements?\b|\bbuilt on\b|\buses\b", re.I), "implements", False),
    (re.compile(r"\bcontradicts?\b|\bconflicts? with\b", re.I), "contradicts", False),
]
_CAPS = re.compile(r"\b([A-Z][A-Za-z0-9.+-]*(?:\s+(?:[A-Z][A-Za-z0-9.+-]*|[0-9]+))*)\b")
_SENT = re.compile(r"(?<=[.!?])\s+")


def _title(words: str, max_words: int = 6) -> str:
    ws = re.sub(r"[^\w\s.+/-]", "", words).split()
    ws = [w for w in ws if w]
    while ws and ws[-1].lower() in _STOP:
        ws.pop()
    ws = ws[:max_words]
    return " ".join(w if (w.isupper() or any(c.isdigit() for c in w)) else w[:1].upper() + w[1:] for w in ws)


def _entities(sentence: str) -> list[tuple[str, str]]:
    found: dict[str, str] = {}
    first_word = sentence.split(" ", 1)[0] if sentence else ""
    for m in _CAPS.finditer(sentence):
        phrase = m.group(1).strip(" .")
        tokens = phrase.split()
        if tokens and tokens[0] == first_word and len(tokens) == 1 and tokens[0].lower() in _STOP | {"so", "well", "okay"}:
            continue
        tokens = [t for t in tokens if t.lower() not in _STOP]
        if not tokens or (len(tokens) == 1 and len(tokens[0]) < 3 and not tokens[0].isupper()):
            continue
        label = _title(" ".join(tokens), 4)
        if label and label.lower() not in {"speaker", "i", "ok"} and not re.fullmatch(r"(?i)(monday|tuesday|wednesday|thursday|friday|today|tomorrow)", label):
            kind = "system" if any(t.lower().strip(".") in _TECH for t in tokens) else "concept"
            found.setdefault(label, kind)
    # lower-case tech phrases: "the token service", "redis cache"
    for m in re.finditer(r"\b((?:[a-z0-9]+\s){0,2}(?:service|api|database|cache|gateway|queue|pipeline|cluster|server|endpoint))\b", sentence, re.I):
        words = [w for w in m.group(1).split() if w.lower() not in _STOP]
        if len(words) >= 2:
            found.setdefault(_title(" ".join(words), 4), "system")
    return list(found.items())


def extract_offline(lines: list[tuple[str, str]]) -> Extraction:
    """lines: [(speaker, text)]"""
    nodes: dict[str, XNode] = {}
    edges: list[XEdge] = []
    actions: list[XAction] = []

    def add(label: str, type_: str, summary: str, conf: float, speaker: str) -> str:
        if label not in nodes:
            nodes[label] = XNode(label=label, type=type_, summary=summary[:600], confidence=conf, speaker=speaker)
        return label

    for speaker, text in lines:
        for sent in _SENT.split(text.strip()):
            sent = sent.strip()
            if len(sent) < 8:
                continue
            ents = _entities(sent)
            ent_labels = [add(l, k, sent, 0.6, speaker) for l, k in ents]

            dm = _DECISION.search(sent)
            if dm and len(dm.group(1)) > 3:
                dl = add(_title(dm.group(1), 7), "decision", sent, 0.75, speaker)
                edges += [XEdge(source=dl, target=e, relation="decides") for e in ent_labels if e != dl][:3]
            elif re.search(r"\b(?:\d{1,2}(?:st|nd|rd|th)?\b|q[1-4]\b|\d+%|\$\d)", sent, re.I) and ents and re.search(
                r"\b(?:launch|release|deadline|ship|budget|date|due|target|limit|freeze|frozen|cost)\w*", sent, re.I
            ):
                cl = add(_title(sent, 7), "claim", sent, 0.6, speaker)
                edges += [XEdge(source=cl, target=e, relation="relates_to") for e in ent_labels if e != cl][:2]

            if sent.endswith("?") and len(sent.split()) >= 4:
                q = add(_title(sent.rstrip("?"), 7) + "?", "question", sent, 0.65, speaker)
                edges += [XEdge(source=q, target=e, relation="relates_to") for e in ent_labels][:2]

            am = _ACTION.search(sent)
            named = am and (am.group("name") or am.group("name2"))
            if named and named.lower() in _STOP | {"this", "that", "it", "there"}:
                am = None
            if am and (not sent.endswith("?") or re.search(r"(?i)(can|could) you", am.group(0))):
                task = am.group("task").rstrip(".!? ")
                owner = named
                if not owner:
                    owner = speaker if re.match(r"(?i)i", am.group(0)) else "Unassigned"
                dl_m = _DEADLINE.search(sent)
                if len(task.split()) >= 2:
                    actions.append(XAction(task=task[:1].upper() + task[1:300], owner=owner, deadline=dl_m.group(1) if dl_m else None))

            # explicit relations between the two nearest entities around the cue
            for pat, rel, reverse in _REL:
                m = pat.search(sent)
                if not m or len(ent_labels) < 2:
                    continue
                before = [l for l in ent_labels if sent.find(l.split()[0]) < m.start()]
                after = [l for l in ent_labels if sent.find(l.split()[0]) > m.end()]
                if before and after:
                    a, b = before[-1], after[0]
                    edges.append(XEdge(source=b, target=a, relation=rel) if reverse else XEdge(source=a, target=b, relation=rel))
                break
            else:
                if len(ent_labels) >= 2:
                    edges.append(XEdge(source=ent_labels[0], target=ent_labels[1], relation="relates_to"))

    return Extraction(nodes=list(nodes.values())[:25], edges=edges[:40], action_items=actions[:15])


async def extract(lines: list[tuple[str, str, str]], existing_labels: list[str]) -> tuple[Extraction, str]:
    """lines: [(speaker, ts_label, text)] -> (Extraction, mode)"""
    llm = get_llm()
    if llm.available:
        window = "\n".join(f"{sp} [{ts}]: {tx}" for sp, ts, tx in lines)
        res = await extract_llm(window, existing_labels)
        if res is not None:
            return res, llm.provider
    return extract_offline([(sp, tx) for sp, _, tx in lines]), "offline"
