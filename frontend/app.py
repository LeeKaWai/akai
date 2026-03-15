"""
璇玑 — 前端（Streamlit）

国风命理推演助手：生辰排盘 + 大运流年 + 多轮携盘问答。
环境变量 BACKEND_URL 指定后端地址，默认 http://127.0.0.1:8000
"""

import json
import os
from datetime import date, timedelta

import httpx
import streamlit as st
from dotenv import load_dotenv

load_dotenv()
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000").rstrip("/")
STREAM_URL = f"{BACKEND_URL}/divination/stream"
BAZI_CALCULATE_URL = f"{BACKEND_URL}/bazi/calculate"

st.set_page_config(
    page_title="卦了么",
    page_icon="🔮",
    layout="centered",
    initial_sidebar_state="expanded",
)

# 只隐藏头部全屏等干扰按钮，侧栏保留用于「命理档案/起盘」
st.markdown(
    """
    <style>
    header [data-testid="stToolbar"] button[title="View fullscreen"] { display: none; }
    [data-testid="stChatMessage"] [data-testid="stMarkdown"] {
        line-height: 1.75;
        letter-spacing: 0.02em;
        font-size: 1rem;
    }
    [data-testid="stChatMessage"] [data-testid="stMarkdown"] p { margin-bottom: 0.75em; }
    [data-testid="stChatMessage"] [data-testid="stMarkdown"] p:last-child { margin-bottom: 0; }
    [data-testid="stChatMessage"] [data-testid="stMarkdown"] strong { font-weight: 600; color: inherit; }
    .xuanji-loading {
        display: inline-flex; align-items: center; gap: 0.5rem; color: #666; font-size: 0.95rem;
    }
    .xuanji-loading::before {
        content: ""; width: 1rem; height: 1rem;
        border: 2px solid #e0e0e0; border-top-color: #888; border-radius: 50%;
        animation: xuanji-spin 0.8s linear infinite;
    }
    @keyframes xuanji-spin { to { transform: rotate(360deg); } }
    .logo-guale {
        font-size: 3.2rem;
        font-weight: 700;
        letter-spacing: 0.35em;
        color: #0d0d0d;
        margin-bottom: 0;
        font-family: "STKaiti", "KaiTi", "楷体", serif;
        text-shadow: 0 1px 2px rgba(0,0,0,0.08);
    }
    .logo-sub {
        font-size: 1rem;
        color: #444;
        letter-spacing: 0.15em;
        margin-top: 0.25rem;
    }
    /* 典籍级八字精批按钮栏：在文档流中紧贴输入框上方，回复内容始终在按钮上方 */
    #sticky-bazi-marker + div {
        padding: 0.5rem 0 0.75rem 0;
        margin-bottom: 0;
        border-top: 1px solid rgba(0,0,0,0.06);
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------- 深度八字精批：Prompt 模板（四柱由系统排盘结果注入，减少 LLM 算错）----------
DEEP_BAZI_PROMPT_TEMPLATE = """你现在是一个中国传统八字命理的专业研究人员，你熟读《穷通宝典》、《三命通会》、《滴天髓》、《渊海子平》这些书籍。你熟读《千里命稿》、《协纪辨方书》、《果老星宗》、《子平真诠》、《神峰通考》等一系列书籍。

根据排盘规则：排大运分阳年、阴年。阳年：甲丙戊庚壬。阴年：乙丁己辛癸。阳年男、阴年女为顺排，阴年男、阳年女为逆排。具体排法以月干支为基准，进行顺逆。小孩交大运前，以月柱干支为大运。十天干：甲乙丙丁戊己庚辛壬癸，十二地支：子丑寅卯辰巳午未申酉戌亥。

我的基本信息如下：
出生时间（公历）：{birth_date_str} {time_str}
性别：{gender}
出生地：{location}
（注：系统已测算出排盘结果，四柱为：{bazi_result}）

请你以一个专业四柱八字研究者的角色，根据以上我所提到的书籍及相关四柱八字的经验和理论，给出完整的八字排盘结果（可对照系统四柱），并对我的八字格局、喜忌用神、性格特质以及一生的大运走势进行深度的专业分析。分析时请保持客观、中正，遇到凶煞之象请用现代心理学或哲学视角进行柔化和建议。"""


# 十二时辰 + 兜底
SHICHEN_OPTIONS = [
    "子时 (23:00～01:00)",
    "丑时 (01:00～03:00)",
    "寅时 (03:00～05:00)",
    "卯时 (05:00～07:00)",
    "辰时 (07:00～09:00)",
    "巳时 (09:00～11:00)",
    "午时 (11:00～13:00)",
    "未时 (13:00～15:00)",
    "申时 (15:00～17:00)",
    "酉时 (17:00～19:00)",
    "戌时 (19:00～21:00)",
    "亥时 (21:00～23:00)",
    "未知时辰",
]


def _has_complete_bazi_for_deep_analysis() -> bool:
    """是否已录入完整生辰信息（性别、出生日期、四柱排盘结果）；出生地可选，无则填「未提供」。"""
    info = st.session_state.get("user_bazi_info")
    if not info or not isinstance(info, dict):
        return False
    if not info.get("gender") or not info.get("birth_date"):
        return False
    if not info.get("year_zhu") or not info.get("day_zhu"):
        return False
    return True


def _build_deep_bazi_prompt() -> str:
    """用 session 中的排盘信息组装「深度八字精批」专属 Prompt。"""
    info = st.session_state["user_bazi_info"]
    birth_date = info.get("birth_date", "")
    time_str = "时辰未知"
    if info.get("hour_zhu"):
        time_str = info["hour_zhu"] + " 时"
    elif info.get("has_hour") and info.get("hour_zhu"):
        time_str = info["hour_zhu"] + " 时"
    year_zhu = info.get("year_zhu", "")
    month_zhu = info.get("month_zhu", "")
    day_zhu = info.get("day_zhu", "")
    hour_zhu = info.get("hour_zhu") or "（未知）"
    bazi_result = f"{year_zhu}年 {month_zhu}月 {day_zhu}日 {hour_zhu}时"
    location = (info.get("location") or "").strip() or "未提供"
    return DEEP_BAZI_PROMPT_TEMPLATE.format(
        birth_date_str=birth_date,
        time_str=time_str,
        gender=info.get("gender", ""),
        location=location,
        bazi_result=bazi_result,
    )


def stream_from_backend(question: str, history: list, divination_snapshot: dict | None, user_bazi_info: dict | None):
    """请求后端流式接口；支持多轮与携盘（传入 user_bazi_info 时做专属解读）。"""
    payload = {
        "question": question,
        "history": [{"role": m["role"], "content": m["content"]} for m in history],
        "divination_snapshot": divination_snapshot,
        "user_bazi_info": user_bazi_info,
    }
    try:
        with httpx.Client(timeout=120.0) as client:
            with client.stream("POST", STREAM_URL, json=payload) as r:
                r.raise_for_status()
                for chunk in r.iter_text():
                    if chunk:
                        yield chunk
    except httpx.HTTPError:
        yield "⚠️ 服务暂时不可用，请稍后再试。"
    except Exception:
        yield "⚠️ 出了点小问题，请稍后再试。"


def _request_full_reply(question: str) -> str:
    """请求后端流式接口并收集完整回复正文（跳过首行 JSON 卦象若有）。"""
    history = list(st.session_state.get("messages", []))
    chunks = []
    content_start = 0
    for chunk in stream_from_backend(
        question,
        history=history,
        divination_snapshot=st.session_state.get("divination_snapshot"),
        user_bazi_info=st.session_state.get("user_bazi_info"),
    ):
        chunks.append(chunk)
        full = "".join(chunks)
        if content_start == 0 and "\n" in full:
            idx = full.index("\n")
            first_line = full[:idx].strip()
            try:
                data = json.loads(first_line)
                if "hexagram_index" in data and "hexagram_name" in data:
                    st.session_state["divination_snapshot"] = {
                        "hexagram_index": data["hexagram_index"],
                        "hexagram_name": data["hexagram_name"],
                        "motion": data.get("motion", "静"),
                    }
            except (json.JSONDecodeError, TypeError):
                pass
            content_start = idx + 1
    return ("".join(chunks))[content_start:].strip()


def main():
    # Logo：卦了么
    st.markdown(
        '<p class="logo-guale">卦了么</p><p class="logo-sub">东方玄学 · 命理推演与情绪抚慰</p>',
        unsafe_allow_html=True,
    )

    # ---------- 侧栏：命理档案 / 起盘 ----------
    with st.sidebar:
        st.subheader("命理档案 / 起盘")
        st.caption("填写后点击「开启星盘」即可携盘问答，排盘数据会贯穿整场对话。")

        # 已排盘则收起表单，只显示状态
        if st.session_state.get("user_bazi_info"):
            st.success("星盘已生成")
            info = st.session_state["user_bazi_info"]
            st.markdown(f"**性别** {info.get('gender', '')} · **大运** {info.get('dayun', '')} · **流年** {info.get('liunian', '')}")
            if st.button("重新起盘", type="secondary"):
                for key in ("user_bazi_info", "bazi_submitted"):
                    st.session_state.pop(key, None)
                st.session_state.messages = [
                    {"role": "assistant", "content": "你好，我是璇玑。如需结合生辰深度解读，请在侧栏填写「命理档案」后开启星盘；也可直接在此问我任何事。"}
                ]
                st.rerun()
        else:
            gender = st.radio("性别（排大运用）", ["男", "女"], horizontal=True)
            birth_date = st.date_input(
                "出生日期（公历）",
                value=date.today() - timedelta(days=365 * 25),
                max_value=date.today(),
            )
            time_slot = st.selectbox("出生时辰", SHICHEN_OPTIONS, index=len(SHICHEN_OPTIONS) - 1)
            location_input = st.text_input("出生地（选填，精批时用于参考）", placeholder="如：北京、上海")
            if st.button("开启星盘 / 结缘", type="primary"):
                with st.spinner("排盘中…"):
                    try:
                        r = httpx.post(
                            BAZI_CALCULATE_URL,
                            json={
                                "gender": gender,
                                "birth_date": birth_date.isoformat(),
                                "birth_time_slot": None if time_slot == "未知时辰" else time_slot,
                            },
                            timeout=15.0,
                        )
                        r.raise_for_status()
                        data = r.json()
                    except Exception as e:
                        st.error("排盘请求失败，请检查后端或网络。")
                        st.stop()
                if not data.get("ok"):
                    st.error(data.get("error", "排盘失败"))
                    st.stop()
                info = data["user_bazi_info"]
                info["location"] = (location_input or "").strip()
                st.session_state["user_bazi_info"] = info
                st.session_state["bazi_submitted"] = True
                onboarding = data.get("onboarding_message", "")
                # 用排盘后的破冰欢迎语作为首条消息，建立专属感
                st.session_state["messages"] = [{"role": "assistant", "content": onboarding}]
                st.success("星盘已生成")
                st.rerun()

    # ---------- 多轮对话状态（与是否排盘无关，刷新后仍保留在 session 内）----------
    if "messages" not in st.session_state:
        st.session_state.messages = [
            {
                "role": "assistant",
                "content": (
                    "你好，我是璇玑。\n\n"
                    "若想得到**专属**解读，请先在左侧「命理档案」填写性别与出生日期并点击「开启星盘」；"
                    "之后你的每个问题都会结合大运、流年与知识库为你量身作答。\n\n"
                    "也可以直接在此问我任何事，我会用易经起卦与你聊。"
                ),
            }
        ]
    if "divination_snapshot" not in st.session_state:
        st.session_state.divination_snapshot = None

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    # ---------- 按钮在文档流中：对话 → 按钮 → 输入框，回复始终在按钮上方 ----------
    st.markdown('<div id="sticky-bazi-marker"></div>', unsafe_allow_html=True)
    with st.container():
        deep_bazi_clicked = st.button("📜 典籍级八字精批", type="primary", key="deep_bazi_btn")
    if deep_bazi_clicked:
        if not _has_complete_bazi_for_deep_analysis():
            st.session_state.messages.append({
                "role": "assistant",
                "content": "星象未明，我还不知道您的生辰信息呢。请在左侧「命理档案」面板输入您的出生时间与性别并点击「开启星盘」，有需要也可填出生地，璇玑才好为您起盘、再做典籍级精批哦～",
            })
            st.rerun()
        else:
            prompt_text = _build_deep_bazi_prompt()
            # 前端只展示简短占位文案，完整 Prompt 不展示、仅发给后端
            st.session_state.messages.append({"role": "user", "content": "请根据我的生辰做典籍级八字精批"})
            with st.spinner("正在生成典籍级八字精批，请稍候…"):
                full_reply = _request_full_reply(prompt_text)
            st.session_state.messages.append({"role": "assistant", "content": full_reply or "本次精批未能生成内容，请稍后再试或换一种问法。"})
            st.rerun()

    question = st.chat_input("写下你想询问宇宙的问题……")

    if question:
        history_for_api = list(st.session_state.messages)
        st.session_state.messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)

        chunks = []
        content_start_index = 0
        with st.chat_message("assistant"):
            loading_ph = st.empty()
            loading_ph.markdown('<p class="xuanji-loading">璇玑正在推演……</p>', unsafe_allow_html=True)
            for chunk in stream_from_backend(
                question.strip(),
                history=history_for_api,
                divination_snapshot=st.session_state.divination_snapshot,
                user_bazi_info=st.session_state.get("user_bazi_info"),
            ):
                chunks.append(chunk)
                full = "".join(chunks)
                if content_start_index == 0 and "\n" in full:
                    idx = full.index("\n")
                    first_line = full[:idx].strip()
                    try:
                        data = json.loads(first_line)
                        if "hexagram_index" in data and "hexagram_name" in data:
                            st.session_state.divination_snapshot = {
                                "hexagram_index": data["hexagram_index"],
                                "hexagram_name": data["hexagram_name"],
                                "motion": data.get("motion", "静"),
                            }
                    except (json.JSONDecodeError, TypeError):
                        pass
                    content_start_index = idx + 1
                to_show = full[content_start_index:] if content_start_index else full
                loading_ph.markdown(to_show)

            final_content = ("".join(chunks))[content_start_index:].strip()
            if not final_content:
                loading_ph.markdown("⚠️ 未能收到回复，请稍后再试。")
            else:
                st.session_state.messages.append({"role": "assistant", "content": final_content})


if __name__ == "__main__":
    main()
