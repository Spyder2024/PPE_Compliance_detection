import os
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, TypedDict

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# LangGraph and LangChain integrations
from langgraph.graph import StateGraph, END
from langchain_community.llms import Ollama


# ---------------------------------------------------------------------------
# Configuration & Database Setup
# ---------------------------------------------------------------------------
DB_PATH = os.getenv("DB_PATH", str(Path(__file__).resolve().parent / "ppe_compliance.db"))
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama-3.2-3b")


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    os.makedirs(Path(DB_PATH).parent, exist_ok=True)
    with get_db_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS violations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                worker_id INTEGER NOT NULL,
                violation TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                audit_log TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


# Initialize database table on load
init_db()


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------
class ViolationPayload(BaseModel):
    worker_id: int
    violation: str
    timestamp: str


class ViolationResponse(BaseModel):
    status: str
    id: int
    worker_id: int
    violation: str
    timestamp: str
    audit_log: Optional[str] = None


# ---------------------------------------------------------------------------
# LangGraph Stateful Audit Workflow
# ---------------------------------------------------------------------------
class AuditWorkflowState(TypedDict):
    worker_id: int
    violation: str
    timestamp: str
    event_id: int
    prior_count: int
    audit_log: str


def fetch_historical_context(worker_id: int) -> int:
    """Fetch total historical violations for this worker from SQLite."""
    try:
        with get_db_connection() as conn:
            cur = conn.execute(
                "SELECT COUNT(*) as count FROM violations WHERE worker_id = ?",
                (worker_id,),
            )
            row = cur.fetchone()
            return row["count"] if row else 0
    except Exception:
        return 0


def generate_llm_safety_audit(state: AuditWorkflowState) -> dict:
    """
    LangGraph node: Prompts local Ollama (llama-3.2-3b) to generate a Safety Compliance Audit Log.
    Provides graceful fallback if Ollama is offline or unavailable.
    """
    worker_id = state["worker_id"]
    violation = state["violation"]
    timestamp = state["timestamp"]
    prior_count = state.get("prior_count", 0)

    prompt = (
        f"You are a certified site safety officer on an active construction zone.\n"
        f"Generate a professional, concise 2-sentence 'Safety Compliance Audit Log' for this incident:\n"
        f"- Worker ID: #{worker_id}\n"
        f"- Missing / Non-Compliant PPE: {violation}\n"
        f"- Incident Timestamp: {timestamp}\n"
        f"- Historical Violations on Record: {prior_count}\n\n"
        f"Identify the primary occupational hazard and state the mandatory corrective enforcement required under OSHA safety standards. "
        f"Keep the output professional, authoritative, and direct."
    )

    try:
        llm = Ollama(model=OLLAMA_MODEL, base_url=OLLAMA_BASE_URL, timeout=10)
        audit_text = llm.invoke(prompt).strip()
        if not audit_text:
            raise ValueError("Empty response from Ollama")
    except Exception as exc:
        audit_text = (
            f"[SAFETY AUDIT] Worker #{worker_id} recorded critical non-compliance: {violation} at {timestamp}. "
            f"Occupational hazard requires immediate work stoppage until certified PPE is properly donned and verified by site foreman."
        )

    return {"audit_log": audit_text}


def build_langgraph_workflow():
    """Construct and compile the LangGraph state machine."""
    graph = StateGraph(AuditWorkflowState)
    graph.add_node("audit_generator", generate_llm_safety_audit)
    graph.set_entry_point("audit_generator")
    graph.add_edge("audit_generator", END)
    return graph.compile()


audit_graph = build_langgraph_workflow()


def execute_workflow_and_save(event_id: int, worker_id: int, violation: str, timestamp: str):
    """Executes LangGraph workflow and saves audit log into SQLite."""
    prior_count = fetch_historical_context(worker_id)
    initial_state = {
        "event_id": event_id,
        "worker_id": worker_id,
        "violation": violation,
        "timestamp": timestamp,
        "prior_count": prior_count,
        "audit_log": "",
    }
    result = audit_graph.invoke(initial_state)
    audit_log = result.get("audit_log", "")

    with get_db_connection() as conn:
        conn.execute(
            "UPDATE violations SET audit_log = ? WHERE id = ?",
            (audit_log, event_id),
        )
        conn.commit()


# ---------------------------------------------------------------------------
# FastAPI Application & Endpoints
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="PPE Safety Compliance Event Router",
    version="1.0.0",
    description="FastAPI + LangGraph + Ollama microservice for real-time PPE compliance logging",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/api/violations", response_model=ViolationResponse, status_code=202)
def record_violation(payload: ViolationPayload, background_tasks: BackgroundTasks):
    """
    Receives JSON violation from edge inference script, records event in SQLite,
    and dispatches LangGraph Ollama audit generation in background.
    """
    now_iso = datetime.now(timezone.utc).isoformat()
    with get_db_connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO violations (worker_id, violation, timestamp, audit_log, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (payload.worker_id, payload.violation, payload.timestamp, None, now_iso),
        )
        event_id = cursor.lastrowid
        conn.commit()

    # Process LangGraph LLM workflow asynchronously
    background_tasks.add_task(
        execute_workflow_and_save,
        event_id,
        payload.worker_id,
        payload.violation,
        payload.timestamp,
    )

    return ViolationResponse(
        status="received",
        id=event_id,
        worker_id=payload.worker_id,
        violation=payload.violation,
        timestamp=payload.timestamp,
        audit_log="Generating Safety Compliance Audit Log via LangGraph...",
    )


@app.get("/api/violations")
def list_violations(limit: int = 50):
    """Fetch recent violation events with completed LLM audit logs."""
    with get_db_connection() as conn:
        cursor = conn.execute(
            "SELECT id, worker_id, violation, timestamp, audit_log, created_at FROM violations ORDER BY id DESC LIMIT ?",
            (limit,),
        )
        rows = cursor.fetchall()
        return [dict(row) for row in rows]


@app.get("/api/metrics")
def get_metrics():
    """Summary metrics for the dashboard."""
    with get_db_connection() as conn:
        total = conn.execute("SELECT COUNT(*) as count FROM violations").fetchone()["count"]
        workers = conn.execute("SELECT COUNT(DISTINCT worker_id) as count FROM violations").fetchone()["count"]
        class_counts_cur = conn.execute(
            "SELECT violation, COUNT(*) as count FROM violations GROUP BY violation ORDER BY count DESC"
        )
        class_counts = {row["violation"]: row["count"] for row in class_counts_cur.fetchall()}

    most_common = max(class_counts, key=class_counts.get) if class_counts else "None"

    return {
        "total_violations": total,
        "unique_flagged_workers": workers,
        "most_common_violation": most_common,
        "violations_by_class": class_counts,
    }


@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "ppe-backend"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
