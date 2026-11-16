"""Live pilot of the project-intelligence loop on a SYNTHETIC hotel project.

Real models through the user's OpenRouter key (from .env); throwaway in-memory DB,
so no real project data is read or sent. Run: uv run pytest -m integration -s
tests/integration/test_pilot_intelligence.py
Findings are written to PILOT_REPORT (default: scratch JSON) for review.
"""
import io
import json
import os

import pytest

from app.core.security import encrypt_secret
from app.models import Artifact, KnowledgeRecord, Project, ProviderKey, ResearchNote, SearchChunk, SourcePage, User
from app.services import artifacts as A, jobs, knowledge as kn, memory_curator as mc
from app.services.agent_roles import save_role_config

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not os.environ.get("OPENROUTER_API_KEY"), reason="needs OPENROUTER_API_KEY"),
    pytest.mark.timeout(900),
]
FAST = "deepseek/deepseek-v4.1-flash"
STRONG = "deepseek/deepseek-v4-pro-0813"
REPORT = {}


@pytest.fixture
def pilot(client, auth_headers, db_session):
    user = db_session.query(User).first()
    jobs.SessionFactory = lambda: db_session  # run the pilot's jobs against THIS throwaway DB, never the dev DB
    if not db_session.query(ProviderKey).filter_by(user_id=user.id, provider="openrouter").first():
        db_session.add(ProviderKey(user_id=user.id, provider="openrouter", label="pilot", is_default=True,
                                   encrypted_api_key=encrypt_secret(os.environ["OPENROUTER_API_KEY"]), default_model=STRONG))
        db_session.commit()
    for role, model in [("memory_curator", FAST), ("source_analyst", FAST), ("research_analyst", FAST),
                        ("strategy_critic", FAST), ("conversation_agent", STRONG)]:
        save_role_config(db_session, user, role, provider="openrouter", model=model, enabled=True, mode="apply")
    pid = client.post("/projects", json={"name": "Pilot Harbour Hotel", "project_type": "hotel"}, headers=auth_headers).json()["id"]
    yield user, db_session.get(Project, pid), pid
    jobs.SessionFactory = None


def _scanned_pdf() -> bytes:
    """Page 1 native text, page 2 an image-only page (forces vision OCR)."""
    from PIL import Image, ImageDraw, ImageFont
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfgen import canvas
    img = Image.new("RGB", (900, 500), "white")
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=34)
    except TypeError:
        font = ImageFont.load_default()
    for i, line in enumerate(["DESIGN DIRECTION", "Palette: terracotta, brass, deep teal", "Mood: warm, social, unfussy", "Signage: hand-painted serif"]):
        d.text((40, 40 + i * 90), line, fill="black", font=font)
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(72, 740, "Owner brief: the Harbour Hotel has 180 rooms and opens in March 2027 in Lisbon's harbour district.")
    c.drawString(72, 720, "Target guests: young local professionals and creative business travellers.")
    c.showPage()
    c.drawImage(ImageReader(img), 40, 300, width=500, height=280)
    c.showPage()
    c.save()
    return buf.getvalue()


async def test_live_pilot(client, auth_headers, db_session, pilot, tmp_path):
    user, project, pid = pilot
    pid_ = pid

    # 1. conversation → Memory Curator (live)
    msgs = [
        "We're building a 180-room hotel in Lisbon's harbour district, opening in March 2027.",
        "The brand should feel youthful and playful.",
        "Actually the client thinks playful is too casual. We want something more sophisticated but still unconventional.",
        "Thanks, that's great.",
    ]
    for m in msgs:
        r = await mc.curate(db_session, user, db_session.get(Project, pid_), message=m, mode="apply")
        REPORT.setdefault("curator", []).append({"msg": m[:50], "skipped": r.get("skipped"), "committed": r.get("committed")})
    live = {r.subject: r.content for r in kn.active_records(db_session, pid_)}
    REPORT["live_knowledge_after_conversation"] = live
    assert any("180" in v for v in live.values()), live  # facts captured
    assert REPORT["curator"][3]["skipped"] == "not_material"
    tone = [r for r in db_session.query(KnowledgeRecord).filter(KnowledgeRecord.project_id == pid_)
            if "playful" in r.content.lower() or "sophisticat" in r.content.lower()]
    REPORT["tone_records"] = [(r.content, r.status, r.supersedes_id) for r in tone]

    # 2. upload (native + scanned page) → Source Analyst (live OCR/vision)
    r = client.post(f"/projects/{pid_}/source-materials/upload", files={"file": ("owner-brief.pdf", _scanned_pdf(), "application/pdf")}, headers=auth_headers)
    sid = r.json()["id"]
    await jobs.run_pending()
    from app.models import Job
    REPORT["source_job"] = [(j.kind, j.status, j.attempts, j.error[:300]) for j in db_session.query(Job).filter(Job.kind.like("source.%"))]
    print("SOURCE JOBS:", REPORT["source_job"])
    pages = {p.page: (p.status, p.method, p.error) for p in db_session.query(SourcePage).filter(SourcePage.source_id == sid)}
    frags = db_session.query(SearchChunk).filter(SearchChunk.ref_type == "source", SearchChunk.ref_id == sid).all()
    REPORT["source_pages"] = pages
    REPORT["source_fragments"] = [(f.page, f.kind, f.content[:90]) for f in frags]
    assert pages.get(2, ("",))[0] == "done" and pages[2][1] == "vision", pages
    ocr_text = " ".join(f.content.lower() for f in frags if f.page == 2)
    assert "terracotta" in ocr_text or "teal" in ocr_text, ocr_text  # real OCR read the scanned page
    cited = [r for r in db_session.query(KnowledgeRecord).filter(KnowledgeRecord.source_type == "document")]
    REPORT["source_proposals"] = [(r.subject, r.content, json.loads(r.source_ref).get("page"), r.status) for r in cited]

    # 3. retrieval across the project
    from app.services.retrieval import hybrid_search
    user = db_session.query(User).first()  # the job runner closes the shared session
    hits = await hybrid_search(db_session, user, pid_, "colour palette and mood", k=3)
    REPORT["retrieval_top"] = [(h["collection"], h["page"], h["kind"], h["content"][:60]) for h in hits]
    assert hits

    # 4. research (live web via OpenRouter)
    client.post(f"/projects/{pid_}/research", json={"question": "How are boutique hotels in Lisbon positioning themselves toward younger local guests?"}, headers=auth_headers)
    await jobs.run_pending()
    note = db_session.query(ResearchNote).first()
    n = json.loads(note.findings_json), json.loads(note.sources_json), json.loads(note.unsupported_json)
    REPORT["research"] = {"status": note.status, "summary": note.summary[:200], "findings": len(n[0]), "sources": len(n[1]),
                          "unsupported": len(n[2]), "gaps": json.loads(note.gaps_json)[:3]}
    assert note.status == "done"
    assert all(f["source_ids"] for f in n[0])  # every surfaced finding is cited

    # 5. artifacts: generate directions → critic + reconcile → approve
    client.post(f"/projects/{pid_}/artifacts/generate", json={"kind": "positioning", "instructions": "Two distinct positioning directions grounded in what we know", "count": 2}, headers=auth_headers)
    await jobs.run_pending()
    arts = db_session.query(Artifact).filter(Artifact.project_id == pid_).all()
    REPORT["directions"] = [(a.title, a.status, a.created_by) for a in arts]
    assert len(arts) >= 1 and all(a.created_by == "lead_strategist" and a.status == "drafting" for a in arts)
    a = arts[0]
    aid = a.id
    client.post(f"/projects/{pid_}/artifacts/{aid}/transition", json={"to": "internal_review"}, headers=auth_headers)
    await jobs.run_pending()
    got = client.get(f"/projects/{pid_}/artifacts/{aid}", headers=auth_headers).json()
    REPORT["review"] = {"status": got["status"], "version": got["version"], "surfaced_critiques": len(got.get("critiques", []))}
    events = [e["type"] for e in client.get(f"/projects/{pid_}/agent-events", headers=auth_headers).json()["events"]]
    REPORT["events"] = events
    failed = [e for e in events if e.endswith(".failed")]
    assert not failed, failed
    pending = [(j.kind, j.status, j.attempts, j.error[:200]) for j in db_session.query(__import__("app.models", fromlist=["Job"]).Job).filter(__import__("app.models", fromlist=["Job"]).Job.status.in_(["queued", "running"]))]
    REPORT["jobs_still_pending"] = pending
    assert not pending, pending  # a job stuck retrying must fail the pilot (first run missed this)
    dead = [(j.kind, j.error) for j in db_session.query(__import__("app.models", fromlist=["Job"]).Job).filter_by(status="dead")]
    assert not dead, dead
    path = os.environ.get("PILOT_REPORT", str(tmp_path / "pilot.json"))
    open(path, "w").write(json.dumps(REPORT, indent=2, default=str))
    print("\nPILOT REPORT:", path)
    print(json.dumps(REPORT, indent=2, default=str))


async def test_live_review_cycle(client, auth_headers, db_session, pilot):
    """Critic + Lead reconciliation against real models, with timings. The first full pilot showed the
    critique job never completing (it stayed queued with a retry), which dead-job checks did not catch."""
    import time
    from app.models import Job
    from app.services import critic
    user, project, pid = pilot
    kn.commit_patch(db_session, db_session.get(Project, pid), [
        {"op": "add", "subject": "audience", "content": "Young local professionals and creative business travellers"},
        {"op": "add", "subject": "style", "category": "constraint", "content": "Avoid conventional luxury positioning", "authority": "user_confirmed"}],
        base_revision=0)
    art = A.create_artifact(db_session, db_session.get(Project, pid), "positioning", "The Civic Harbour", [
        {"title": "Idea", "body": "A neighbourhood living room on the water: warm, social and unfussy, built for locals first and visitors second."},
        {"title": "Differentiation", "body": "Where other harbour hotels sell quiet luxury, we sell belonging: a lobby that works as coworking by day and a stage by night."},
        {"title": "Weakness", "body": "Risk of feeling like a hostel for professionals if the design is not elevated."}], actor="lead_strategist")
    aid = art.id
    timings = {}
    orig = A._lead_llm

    async def timed(db, u, messages, project_id, step):
        s = time.time()
        try:
            return await orig(db, u, messages, project_id, step)
        finally:
            timings[step] = round(time.time() - s, 1)
    A._lead_llm = timed
    try:
        user = db_session.query(User).first()
        s = time.time()
        out = await critic.review_cycle(db_session, user, db_session.get(Project, pid), db_session.get(Artifact, aid))
        timings["review_cycle_total"] = round(time.time() - s, 1)
    finally:
        A._lead_llm = orig
    got = client.get(f"/projects/{pid}/artifacts/{aid}", headers=auth_headers).json()
    print("REVIEW:", json.dumps({"out": out, "timings": timings, "status": got["status"], "version": got["version"],
                                 "surfaced": got.get("critiques")}, default=str)[:1500])
    crit_jobs = [(j.kind, j.status, j.error[:200]) for j in db_session.query(Job)]
    assert out["verdict"] in {"pass", "revise", "block"}
    # The artifact started as a draft, so the cycle must not promote it; a high issue was surfaced or resolved.
    assert got["status"] == "drafting"
    assert got["version"] >= 1 and (got["critiques"] or out["verdict"] == "pass")
