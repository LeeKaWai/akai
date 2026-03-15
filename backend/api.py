from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend.bazi_core import calculate_bazi, generate_onboarding_message
from backend.divination_core import (
    check_dify_status,
    run_divination_agent,
    run_divination_agent_stream,
)

# 固定从项目根目录加载 .env（与启动位置无关）
_project_root = Path(__file__).resolve().parent.parent
load_dotenv(_project_root / ".env")

app = FastAPI(title="Xuanji Divination API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatMessage(BaseModel):
    role: str  # "user" | "assistant"
    content: str


class DivinationSnapshot(BaseModel):
    hexagram_index: int
    hexagram_name: str
    motion: str


class QuestionRequest(BaseModel):
    question: str
    history: List[ChatMessage] = Field(default_factory=list, description="多轮对话历史，不含本条 question")
    divination_snapshot: Optional[Dict[str, Any]] = Field(default=None, description="首轮回复后前端带回的本场卦象，用于后续轮次")
    user_bazi_info: Optional[Dict[str, Any]] = Field(default=None, description="用户生辰排盘结果（大运、流年等），有则注入命理背景做专属解读")


class DivinationResult(BaseModel):
    method: str
    hexagram_index: int
    hexagram_name: str
    motion: str
    rag_source: str
    llm_reading: str


@app.get("/")
def health_check():
    return {"status": "ok", "message": "Xuanji Divination API is running."}


@app.get("/dify-status")
def dify_status():
    """检查 Dify 知识库是否配置成功（不暴露密钥）。"""
    return check_dify_status()


# ---------- 生辰排盘与大运流年 ----------
class BaziCalculateRequest(BaseModel):
    gender: str  # "男" | "女"
    birth_date: str  # YYYY-MM-DD
    birth_time_slot: Optional[str] = None  # 子/丑/寅/卯/辰/巳/午/未/申/酉/戌/亥 或 "未知时辰"


@app.post("/bazi/calculate")
def bazi_calculate(req: BaziCalculateRequest):
    """
    公历生辰 + 性别 + 时辰 -> 排盘（年柱月柱日柱时柱）+ 当前大运、流年。
    返回排盘数据与璇玑破冰欢迎语，供前端存入 session_state 并展示。
    """
    from datetime import date

    try:
        birth = date.fromisoformat(req.birth_date.strip())
    except ValueError:
        return {"ok": False, "error": "出生日期格式应为 YYYY-MM-DD"}
    if birth > date.today():
        return {"ok": False, "error": "出生日期不能晚于今天"}
    info = calculate_bazi(req.gender.strip(), birth, req.birth_time_slot)
    onboarding = generate_onboarding_message(info)
    return {"ok": True, "user_bazi_info": info, "onboarding_message": onboarding}


@app.post("/divination", response_model=DivinationResult)
def divination_reading(req: QuestionRequest):
    """一次性返回完整命理解读（JSON），支持多轮与携盘：history / divination_snapshot / user_bazi_info。"""
    history = [{"role": m.role, "content": m.content} for m in req.history]
    result = run_divination_agent(
        req.question.strip(),
        history=history,
        divination_snapshot=req.divination_snapshot,
        user_bazi_info=req.user_bazi_info,
    )
    return DivinationResult(**result)


@app.post("/divination/stream")
def divination_reading_stream(req: QuestionRequest):
    """流式返回命理解读；首轮首行返回 JSON 卦象；若带 user_bazi_info 则注入命理背景做专属解读。"""
    history = [{"role": m.role, "content": m.content} for m in req.history]

    def gen():
        for chunk in run_divination_agent_stream(
            req.question.strip(),
            history=history,
            divination_snapshot=req.divination_snapshot,
            user_bazi_info=req.user_bazi_info,
        ):
            yield chunk.encode("utf-8")

    return StreamingResponse(
        gen(),
        media_type="text/plain; charset=utf-8",
    )


# 兼容旧路径：仍支持只传 question，history/snapshot 可选
@app.post("/tarot", response_model=DivinationResult)
def tarot_compat(req: QuestionRequest):
    history = [{"role": m.role, "content": m.content} for m in req.history]
    result = run_divination_agent(
        req.question.strip(),
        history=history,
        divination_snapshot=req.divination_snapshot,
        user_bazi_info=req.user_bazi_info,
    )
    return DivinationResult(**result)


@app.post("/tarot/stream")
def tarot_stream_compat(req: QuestionRequest):
    history = [{"role": m.role, "content": m.content} for m in req.history]

    def gen():
        for chunk in run_divination_agent_stream(
            req.question.strip(),
            history=history,
            divination_snapshot=req.divination_snapshot,
            user_bazi_info=req.user_bazi_info,
        ):
            yield chunk.encode("utf-8")

    return StreamingResponse(gen(), media_type="text/plain; charset=utf-8")
