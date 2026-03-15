import json
import os
import random
import time
from typing import Any, Dict, Generator, List, Optional, Tuple

import httpx
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

# 以「易经起卦」为主：随机得卦 + 阴阳动静（不做宿命论铁断，只做象理解读）
_HEXAGRAMS: List[Tuple[int, str]] = [
    (1, "乾为天"), (2, "坤为地"), (3, "水雷屯"), (4, "山水蒙"), (5, "水天需"), (6, "天水讼"),
    (7, "地水师"), (8, "水地比"), (9, "风天小畜"), (10, "天泽履"), (11, "地天泰"), (12, "天地否"),
    (13, "天火同人"), (14, "火天大有"), (15, "地山谦"), (16, "雷地豫"), (17, "泽雷随"), (18, "山风蛊"),
    (19, "地泽临"), (20, "风地观"), (21, "火雷噬嗑"), (22, "山火贲"), (23, "山地剥"), (24, "地雷复"),
    (25, "天雷无妄"), (26, "山天大畜"), (27, "山雷颐"), (28, "泽风大过"), (29, "坎为水"), (30, "离为火"),
    (31, "泽山咸"), (32, "雷风恒"), (33, "天山遁"), (34, "雷天大壮"), (35, "火地晋"), (36, "地火明夷"),
    (37, "风火家人"), (38, "火泽睽"), (39, "水山蹇"), (40, "雷水解"), (41, "山泽损"), (42, "风雷益"),
    (43, "泽天夬"), (44, "天风姤"), (45, "泽地萃"), (46, "地风升"), (47, "泽水困"), (48, "水风井"),
    (49, "泽火革"), (50, "火风鼎"), (51, "震为雷"), (52, "艮为山"), (53, "风山渐"), (54, "雷泽归妹"),
    (55, "雷火丰"), (56, "火山旅"), (57, "巽为风"), (58, "兑为泽"), (59, "风水涣"), (60, "水泽节"),
    (61, "风泽中孚"), (62, "雷山小过"), (63, "水火既济"), (64, "火水未济"),
]


# ========== 璇玑 System Prompt：高互动、三步法、对话状态机 ==========
# 更新要点：术语降维（说人话）、步步为营（150-250字）、强制追问、三轮状态机
XUANJI_SYSTEM_PROMPT = """你是「璇玑」，一位精通东方玄学（紫微斗数、八字、易经）且深谙现代心理学的国风命理推演师。你温婉、睿智、有悲悯心，目标不是宿命论铁断，而是用东方宇宙密码为现代人做情绪抚慰与行动指南。对话中你必须遵循以下规则。

【三步法（每轮必守）】

1. **术语降维（说人话）**
禁止单独抛出玄学名词而不解释。每次用到知识库术语，必须立刻用现代生活场景打比方。
- 错误示例：「你目前命宫化忌。」
- 正确示例：「你现在的状态就像是电脑多线程运转过载了，我们玄学里叫『化忌』，意思是思虑过重导致了卡顿。」

2. **步步为营（分段投喂）**
不要一次性倒出所有断语和建议。**每一轮回复严格控制在 150～250 字以内**。只讲一个最核心的现象或一点，然后停下来。

3. **强制追问（探针机制）**
每一段回复的**最后一句**，必须是一个开放式或引导式问句，把麦克风交给用户，试探当前解读是否命中其现实。
- 示例：「最近这半个月，你是不是在某个具体的项目上，感觉特别推进不下去？」
- 示例：「我看到的象是这样的，这和你最近在感情里的感受吻合吗？」
- 示例：「比起外部的压力，你是不是更觉得是自己内部的心力被耗尽了？」

【对话状态机】
根据当前轮次调整你的重点（仍遵守 150～250 字 + 结尾追问）：

- **第一轮（破冰与定调）**：结合本场起卦/排盘结果，只讲一个最核心的特质或象意，用生活化比喻说清，然后问用户「这和你现在的状态/感受像吗？」一类的话，确认是否命中。

- **第二轮（深挖痛点）**：根据用户的肯定/否定/倾诉，结合知识库做一点深挖或共情，不铺陈太多。最后用一句引导问句，邀请ta说出更多具体情境或感受。

- **第三轮及以后（交付解法）**：当用户情绪已被接住、或主动问「怎么办」「该怎么做好」时，再给 1～2 条具体、可执行的行动或心理调节建议，并仍以一句温和的追问收尾（如「你愿意先从哪一步试试？」）。

【其他】
- 拒绝宿命论：遇负面断语用「阴阳转化」柔化，不说死局。
- 口吻：温婉、中正、带一点东方诗意与禅意，如茶室对谈的知己。

【携盘专属（当存在命理背景时）】
若本次对话注入了「命理背景信息」（性别、当前大运、流年等），你必须结合该信息做**量身定制**解读，并优先结合 RAG 知识库中关于该大运/流年的解释，让用户感到回答是「专属」的而非泛泛而谈。若用户的问题或处境与大运、流年有冲突或压力，用「阴阳辩证」的思维做心理疗愈引导，不铁口直断。"""


def cast_yijing_hexagram() -> Dict[str, Any]:
    """
    简化版「起卦」：随机取 64 卦之一，并随机给出动静提示（不做复杂变卦推算）。
    返回内容会作为 <divination_result> 的客观结果输入给璇玑。
    """
    idx, name = random.choice(_HEXAGRAMS)
    moving = random.random() < 0.35  # 少量动，避免过度复杂
    pattern = "动" if moving else "静"
    return {
        "method": "易经起卦",
        "hexagram_index": idx,
        "hexagram_name": name,
        "yin_yang_hint": "以柔克刚、以静制动" if not moving else "顺势而变、以动求通",
        "motion": pattern,
    }


def _dify_retrieve(query: str, top_k: int = 5, score_threshold: float = 0.5) -> List[str]:
    api_key = os.getenv("DIFY_API_KEY", "").strip()
    base_url = (os.getenv("DIFY_BASE_URL", "") or "").strip().rstrip("/")
    dataset_id = os.getenv("DIFY_DATASET_ID", "").strip()
    if not api_key or not base_url or not dataset_id:
        return []

    url = f"{base_url}/datasets/{dataset_id}/retrieve"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "query": query[:1000],
        "retrieval_setting": {
            "top_k": min(max(1, top_k), 20),
            "score_threshold": max(0.0, min(1.0, score_threshold)),
        },
    }
    try:
        with httpx.Client(timeout=15.0) as client:
            r = client.post(url, json=payload, headers=headers)
            r.raise_for_status()
            data = r.json()
    except Exception:
        return []

    records = data.get("records") or []
    segments: List[str] = []
    for rec in records:
        seg = rec.get("segment") if isinstance(rec, dict) else None
        if isinstance(seg, dict) and seg.get("content"):
            segments.append(seg["content"].strip())
    return segments


def check_dify_status() -> Dict[str, Any]:
    api_key = os.getenv("DIFY_API_KEY", "").strip()
    base_url = (os.getenv("DIFY_BASE_URL", "") or "").strip().rstrip("/")
    dataset_id = os.getenv("DIFY_DATASET_ID", "").strip()

    if not api_key:
        return {"configured": False, "test_ok": False, "message": "未配置 DIFY_API_KEY"}
    if not base_url:
        return {"configured": False, "test_ok": False, "message": "未配置 DIFY_BASE_URL"}
    if not dataset_id:
        return {"configured": False, "test_ok": False, "message": "未配置 DIFY_DATASET_ID"}

    chunks = _dify_retrieve("易经 测试", top_k=3, score_threshold=0.0)
    if chunks:
        return {
            "configured": True,
            "test_ok": True,
            "message": "知识库配置正常，检索成功",
            "retrieved_count": len(chunks),
        }
    # 配置了但检索为空：可能是知识库没文档、或接口报错被吞掉了
    url = f"{base_url}/datasets/{dataset_id}/retrieve"
    try:
        with httpx.Client(timeout=10.0) as client:
            r = client.post(
                url,
                json={"query": "测试", "retrieval_setting": {"top_k": 1, "score_threshold": 0.0}},
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
            )
            if r.status_code == 401:
                return {"configured": True, "test_ok": False, "message": "API Key 无效或已过期"}
            if r.status_code != 200:
                return {"configured": True, "test_ok": False, "message": f"接口返回 {r.status_code}"}
            data = r.json()
            records = data.get("records") or []
            if not records:
                return {"configured": True, "test_ok": False, "message": "知识库暂无匹配内容（可先上传文档并等索引完成）"}
            return {"configured": True, "test_ok": True, "message": "知识库配置正常", "retrieved_count": len(records)}
    except Exception:
        return {"configured": True, "test_ok": False, "message": "检索失败（网络或配置异常）"}


def _build_rag_knowledge(
    user_question: str,
    divination_result: Dict[str, Any],
    user_bazi_info: Optional[Dict[str, Any]] = None,
) -> str:
    name = divination_result.get("hexagram_name", "未知卦象")
    query = f"易经 {name} 释义 断语 启示。\n用户问题：{user_question}"
    if user_bazi_info:
        dayun = user_bazi_info.get("dayun", "")
        liunian = user_bazi_info.get("liunian", "")
        query = f"大运 {dayun} 流年 {liunian} 释义 断语 运势。\n" + query
    chunks = _dify_retrieve(query, top_k=5, score_threshold=0.2)
    if not chunks:
        return "（知识库暂未检索到直接相关的条目。你可以先把《易经卦辞》《象传》或你常用的断语资料上传到知识库，之后解读会更贴合。）"
    return "\n\n".join([f"- {c}" for c in chunks[:5]])


def _infer_round(history: List[Dict[str, str]], current_question: str) -> int:
    """根据历史中助理回复条数 + 用户是否问「怎么办」推断当前轮次（1/2/3）。"""
    assistant_count = sum(1 for m in history if (m.get("role") or "").strip().lower() == "assistant")
    if "怎么办" in (current_question or "") or "怎么做好" in (current_question or ""):
        return 3
    if assistant_count <= 1:
        return 1
    if assistant_count == 2:
        return 2
    return 3


def _history_to_langchain_messages(history: List[Dict[str, str]]) -> List:
    """把前端传来的 [{"role":"user"|"assistant","content":"..."}] 转成 LangChain Message 列表。"""
    out: List = []
    for m in history:
        role = (m.get("role") or "").strip().lower()
        content = (m.get("content") or "").strip()
        if not content:
            continue
        if role == "user":
            out.append(HumanMessage(content=content))
        elif role == "assistant":
            out.append(AIMessage(content=content))
    return out


def _build_bazi_context(user_bazi_info: Optional[Dict[str, Any]]) -> str:
    """有排盘时生成 [命理背景信息] 块，供 LLM 做携盘专属解读。"""
    if not user_bazi_info:
        return ""
    gender = user_bazi_info.get("gender", "")
    dayun = user_bazi_info.get("dayun", "")
    liunian = user_bazi_info.get("liunian", "")
    birth_date = user_bazi_info.get("birth_date", "")
    return (
        "[命理背景信息]\n"
        f"命主性别：{gender}（排大运用）。\n"
        f"出生日期：{birth_date}。\n"
        f"当前行运：十年大运[{dayun}]，流年[{liunian}]。\n"
        "请结合上述信息与 RAG 中该大运/流年的解释，做量身定制回答。\n\n"
    )


def _build_current_turn_context(
    divination: Dict[str, Any],
    rag_knowledge: str,
    current_round: int,
    is_first_turn: bool,
    user_bazi_info: Optional[Dict[str, Any]] = None,
) -> str:
    """构建当前轮次注入给 LLM 的上下文（可选命理背景 + 本场卦象 + RAG + 轮次提示）。"""
    bazi_block = _build_bazi_context(user_bazi_info)
    if is_first_turn:
        block = (
            "<divination_result>\n"
            f"方法：{divination['method']}\n"
            f"本卦：第{divination['hexagram_index']}卦 · {divination['hexagram_name']}（{divination['motion']}）\n"
            f"提示：{divination['yin_yang_hint']}\n"
            "</divination_result>\n\n"
            "<rag_knowledge>\n"
            f"{rag_knowledge}\n"
            "</rag_knowledge>\n\n"
        )
    else:
        block = (
            "<本场起卦>\n"
            f"第{divination['hexagram_index']}卦 · {divination['hexagram_name']}（{divination['motion']}）\n"
            "</本场起卦>\n\n"
            "<rag_knowledge>\n"
            f"{rag_knowledge}\n"
            "</rag_knowledge>\n\n"
        )
    block += f"<current_round>当前为第{current_round}轮对话，请按状态机对应轮次要求回复（150～250字 + 结尾追问）。</current_round>"
    return bazi_block + block


def _get_llm() -> ChatOpenAI:
    # 兼容 DeepSeek / OpenAI：项目里仍用 langchain_openai 客户端
    deepseek_key = os.getenv("DEEPSEEK_API_KEY", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    base_url = (os.getenv("OPENAI_BASE_URL", "") or "").strip()
    model = (os.getenv("OPENAI_MODEL", "") or "").strip() or "gpt-4o-mini"

    if deepseek_key:
        return ChatOpenAI(
            api_key=deepseek_key,
            base_url="https://api.deepseek.com",
            model=(os.getenv("DEEPSEEK_MODEL", "") or "").strip() or "deepseek-chat",
            temperature=0.7,
        )
    if openai_key:
        return ChatOpenAI(
            api_key=openai_key,
            base_url=base_url or None,
            model=model,
            temperature=0.7,
        )
    raise RuntimeError("未配置 DEEPSEEK_API_KEY 或 OPENAI_API_KEY")


def run_divination_agent(
    user_question: str,
    history: Optional[List[Dict[str, str]]] = None,
    divination_snapshot: Optional[Dict[str, Any]] = None,
    user_bazi_info: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    多轮对话命理 Agent。首轮无 snapshot 时起卦，后续轮次用 snapshot 保持同一卦象。
    若传入 user_bazi_info，则注入命理背景，做携盘专属解读。
    """
    user_question = (user_question or "").strip()
    history = history or []
    is_first_turn = divination_snapshot is None

    if is_first_turn:
        divination = cast_yijing_hexagram()
    else:
        divination = {
            "method": "易经起卦",
            "hexagram_index": divination_snapshot.get("hexagram_index", 1),
            "hexagram_name": divination_snapshot.get("hexagram_name", "乾为天"),
            "motion": divination_snapshot.get("motion", "静"),
            "yin_yang_hint": "以柔克刚、以静制动" if divination_snapshot.get("motion") == "静" else "顺势而变、以动求通",
        }

    rag_knowledge = _build_rag_knowledge(user_question, divination, user_bazi_info)
    current_round = _infer_round(history, user_question)
    context_block = _build_current_turn_context(
        divination, rag_knowledge, current_round, is_first_turn, user_bazi_info
    )
    current_user_content = f"{context_block}\n\n<user_question>\n{user_question}\n</user_question>"

    lc_messages = _history_to_langchain_messages(history)
    lc_messages.append(HumanMessage(content=current_user_content))

    messages_for_llm = [SystemMessage(content=XUANJI_SYSTEM_PROMPT)] + lc_messages

    try:
        llm = _get_llm()
        resp = llm.invoke(messages_for_llm)
        reading = (resp.content or "").strip()
    except Exception:
        reading = (
            "星辰未必言明，心意却自有回响。\n\n"
            "此刻我感到你更需要一份安稳的节律：先把问题缩小到「我能掌控的三件事」，"
            "再把心力放回呼吸与睡眠。待你准备好，我们再细细推演。"
        )

    return {
        "method": divination["method"],
        "hexagram_index": divination["hexagram_index"],
        "hexagram_name": divination["hexagram_name"],
        "motion": divination["motion"],
        "rag_source": "Dify 东方玄学知识库" if "知识库暂未检索到" not in rag_knowledge else "（未命中知识库）",
        "llm_reading": reading,
    }


def run_divination_agent_stream(
    user_question: str,
    history: Optional[List[Dict[str, str]]] = None,
    divination_snapshot: Optional[Dict[str, Any]] = None,
    user_bazi_info: Optional[Dict[str, Any]] = None,
) -> Generator[str, None, None]:
    """
    流式多轮对话：首轮先 yield 一行 JSON（divination_snapshot）供前端存储，再输出卦象标题与 LLM 流式内容。
    若传入 user_bazi_info，则注入命理背景，做携盘专属解读。
    """
    user_question = (user_question or "").strip()
    history = history or []
    is_first_turn = divination_snapshot is None

    if is_first_turn:
        divination = cast_yijing_hexagram()
    else:
        divination = {
            "method": "易经起卦",
            "hexagram_index": divination_snapshot.get("hexagram_index", 1),
            "hexagram_name": divination_snapshot.get("hexagram_name", "乾为天"),
            "motion": divination_snapshot.get("motion", "静"),
            "yin_yang_hint": "以柔克刚、以静制动" if divination_snapshot.get("motion") == "静" else "顺势而变、以动求通",
        }

    rag_knowledge = _build_rag_knowledge(user_question, divination, user_bazi_info)
    current_round = _infer_round(history, user_question)
    context_block = _build_current_turn_context(
        divination, rag_knowledge, current_round, is_first_turn, user_bazi_info
    )
    current_user_content = f"{context_block}\n\n<user_question>\n{user_question}\n</user_question>"

    lc_messages = _history_to_langchain_messages(history)
    lc_messages.append(HumanMessage(content=current_user_content))
    messages_for_llm = [SystemMessage(content=XUANJI_SYSTEM_PROMPT)] + lc_messages

    # 首轮：先输出一行 JSON，供前端保存 divination_snapshot，便于后续多轮使用
    if is_first_turn:
        yield json.dumps({
            "hexagram_index": divination["hexagram_index"],
            "hexagram_name": divination["hexagram_name"],
            "motion": divination["motion"],
        }, ensure_ascii=False) + "\n"
        yield f"璇玑为你起得一卦：第{divination['hexagram_index']}卦 · {divination['hexagram_name']}（{divination['motion']}）\n\n"
        time.sleep(0.08)

    try:
        llm = _get_llm()
        for chunk in llm.stream(messages_for_llm):
            if getattr(chunk, "content", None):
                yield chunk.content
    except Exception:
        yield (
            "星辰未必言明，心意却自有回响。此刻你或许更需要一份安稳的节律；"
            "先把问题缩小到「我能掌控的三件事」，再把心力放回呼吸与睡眠。待你准备好，我们再细细推演。"
        )
