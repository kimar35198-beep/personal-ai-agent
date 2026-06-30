import os
import httpx
from database import get_connection

OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY")
MODEL = "meta-llama/llama-3.1-8b-instruct:free"
SITE_URL = "http://localhost:8000"

SYSTEM_PROMPT = """You are a helpful personal AI agent. You have memory — you can remember facts about the user.
Be concise, friendly, and proactive when appropriate."""

async def ask_agent(user_message: str) -> str:
    conv_history = get_recent_history(10)
    memories = get_all_memories()

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
    ]

    # inject memories as context
    if memories:
        memory_text = "\n".join(f"- {k}: {v}" for k, v in memories.items())
        messages.append({"role": "system", "content": f"Here is what I know about the user:\n{memory_text}"})

    messages.extend(conv_history)
    messages.append({"role": "user", "content": user_message})

    reply = await call_llm(messages)

    # try to learn from the conversation
    learned = extract_memory(user_message, reply)
    if learned:
        save_memory(learned["key"], learned["value"])

    return reply

async def call_llm(messages: list) -> str:
    if not OPENROUTER_API_KEY:
        return "Agent not configured — set OPENROUTER_API_KEY in environment."

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "Content-Type": "application/json",
                "HTTP-Referer": SITE_URL,
            },
            json={"model": MODEL, "messages": messages, "temperature": 0.7},
        )
        if resp.status_code != 200:
            return f"LLM error: {resp.status_code} — {resp.text}"
        return resp.json()["choices"][0]["message"]["content"]

def get_recent_history(limit: int = 10) -> list:
    conn = get_connection()
    rows = conn.execute(
        "SELECT role, content FROM conversations ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [{"role": r["role"], "content": r["content"]} for r in reversed(rows)]

def get_all_memories() -> dict:
    conn = get_connection()
    rows = conn.execute("SELECT key, value FROM memories").fetchall()
    conn.close()
    return {r["key"]: r["value"] for r in rows}

def save_memory(key: str, value: str):
    conn = get_connection()
    conn.execute(
        "INSERT INTO memories (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=CURRENT_TIMESTAMP",
        (key, value),
    )
    conn.commit()
    conn.close()

def extract_memory(user_msg: str, agent_reply: str):
    """Simple keyword-based memory extraction — upgrade with NLP later."""
    triggers = {
        "my name is": "user_name",
        "i am ": "user_name",
        "call me ": "user_name",
        "i work as": "job",
        "i am a ": "job",
        "i like ": "interest",
        "i love ": "interest",
    }
    lower = user_msg.lower()
    for phrase, key in triggers.items():
        if phrase in lower:
            idx = lower.index(phrase) + len(phrase)
            value = user_msg[idx:].split(".")[0].split(",")[0].strip()
            if value:
                return {"key": key, "value": value}
    return None
