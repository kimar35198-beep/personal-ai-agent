from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from apscheduler.schedulers.background import BackgroundScheduler
from database import init_db, get_connection
from agent import ask_agent
import os

app = FastAPI()
templates = Jinja2Templates(directory="templates")

if os.path.exists("static"):
    app.mount("/static", StaticFiles(directory="static"), name="static")

# ---------- background scheduler loop (runs 24/7) ----------
scheduler = BackgroundScheduler()

@scheduler.scheduled_job("interval", minutes=15)
def background_task():
    """Periodic loop — runs every 15 mins even when you're away."""
    print("[background loop] checking scheduled tasks...")
    # TODO: add your own tasks — fetch email, check weather, daily summary, etc.

@app.on_event("startup")
def on_start():
    init_db()
    scheduler.start()

@app.on_event("shutdown")
def on_stop():
    scheduler.shutdown()

# ---------- routes ----------
@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})

@app.post("/chat")
async def chat(body: dict):
    user_msg = body.get("message", "")

    # save user message
    conn = get_connection()
    conn.execute("INSERT INTO conversations (role, content) VALUES (?, ?)", ("user", user_msg))

    # call the AI agent
    reply = await ask_agent(user_msg)

    # save agent reply
    conn.execute("INSERT INTO conversations (role, content) VALUES (?, ?)", ("agent", reply))
    conn.commit()
    conn.close()

    return {"response": reply}

@app.get("/history")
async def history():
    conn = get_connection()
    rows = conn.execute("SELECT role, content FROM conversations ORDER BY id").fetchall()
    conn.close()
    return [{"role": r["role"], "content": r["content"]} for r in rows]
