import os
import re
import time
from typing import List, Dict, Tuple

import streamlit as st
from dotenv import load_dotenv
from google import genai

# -----------------------------
# 환경변수 / Gemini 설정
# -----------------------------
load_dotenv()
api_key = os.getenv("GOOGLE_API_KEY")

st.set_page_config(page_title="검침 챗봇", page_icon="💬")

if not api_key:
    st.error("❌ GOOGLE_API_KEY가 없습니다. .env 파일을 확인해 주세요.")
    st.stop()

client = genai.Client(api_key=api_key)

# -----------------------------
# 파일 로드
# -----------------------------
QA_PATH = "검침QA.txt"
MANUAL_PATH = "검침_manual.txt"


def read_text_file(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception:
        st.error(f"❌ {path} 파일을 읽을 수 없습니다.")
        st.stop()


qa_text = read_text_file(QA_PATH)
manual_text = read_text_file(MANUAL_PATH)

# -----------------------------
# QA 파싱
# -----------------------------
def parse_qa_blocks(raw_text: str) -> List[Dict[str, str]]:
    blocks = [b.strip() for b in raw_text.split("---") if b.strip()]
    items = []

    for block in blocks:
        q = re.search(r"Q\d+:\s*(.*)", block)
        a = re.search(r"A\d+:\s*(.*)", block)
        t = re.search(r"T\d+:\s*(.*)", block)

        items.append(
            {
                "q": q.group(1).strip() if q else "",
                "a": a.group(1).strip() if a else "",
                "t": t.group(1).strip() if t else "",
            }
        )
    return items


qa_items = parse_qa_blocks(qa_text)

# -----------------------------
# 텍스트 전처리 / 키워드 확장
# -----------------------------
def normalize_text(text: str) -> str:
    text = text.strip().lower()

    replacements = {
        "어케": "어떻게",
        "어케함": "어떻게",
        "어떻게함": "어떻게",
        "안됨": "안 되는",
        "안돼": "안 되는",
        "이상함": "이상",
        "제대로": "정상적으로",
        "반영안됨": "반영되지 않음",
        "반영이안됨": "반영되지 않음",
        "요금이": "요금",
        "사용량이": "사용량",
        "뭐야": "",
        "설명해줘": "",
        "알려줘": "",
        "?": " ",
        ".": " ",
        ",": " ",
    }

    for old, new in replacements.items():
        text = text.replace(old, new)

    text = re.sub(r"[^0-9a-zA-Z가-힣\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def expand_question_keywords(question: str) -> List[str]:
    q = normalize_text(question)
    extra_keywords = []

    if "전기검침" in q or ("전기" in q and "검침" in q):
        extra_keywords.extend(["전기검침", "전기", "검침", "전기요금", "사용량"])

    if "수도검침" in q or ("수도" in q and "검침" in q):
        extra_keywords.extend(["수도검침", "수도", "검침", "수도요금", "사용량"])

    if "월분수신" in q:
        extra_keywords.extend(["월분수신", "월분", "수신"])

    if "전월지침" in q:
        extra_keywords.extend(["전월지침", "지침", "수신"])

    if "요금계산" in q or ("요금" in q and "계산" in q):
        extra_keywords.extend(["요금계산", "요금", "사용량"])

    if "사용량 기준 당월지침계산" in q or "당월지침계산" in q:
        extra_keywords.extend(
            ["사용량 기준 당월지침계산", "당월지침", "사용량", "지침", "계산"]
        )

    if "요금" in q and ("반영" in q or "정상적" in q or "안 되는" in q or "오류" in q):
        extra_keywords.extend(
            [
                "요금반영",
                "요금 반영",
                "요금재계산",
                "요금 재계산",
                "사용량 및 요금 재계산",
                "청구요금",
                "업로드",
                "자료 업로드",
                "요금계산",
            ]
        )

    if ("할인" in q and "반영" in q) or "복지할인" in q:
        extra_keywords.extend(
            [
                "복지할인",
                "요금 다른 세대",
                "복지할인 다른 세대",
                "일괄 계산",
                "한전요금조회",
                "전기요금",
                "요금반영",
            ]
        )

    if "사용량" in q and ("이상" in q or "비정상" in q or "업로드" in q):
        extra_keywords.extend(
            [
                "사용량계산오류",
                "사용량 계산 오류",
                "전기 지침 업로드",
                "당월지침",
                "사용량 및 요금 재계산",
                "요금재계산",
            ]
        )

    merged = q.split() + extra_keywords

    seen = set()
    result = []
    for word in merged:
        if word and word not in seen:
            seen.add(word)
            result.append(word)

    return result


def is_definition_question(question: str) -> bool:
    keywords = ["뭐야", "뭔가요", "무엇", "뜻", "설명", "이란", "란", "있나", "있어"]
    return any(k in question for k in keywords)


# -----------------------------
# 로컬 검색
# -----------------------------
def calc_match_score(question_words: List[str], text: str) -> int:
    score = 0
    compact_text = text.replace(" ", "")

    for word in question_words:
        if not word:
            continue

        if word in text:
            score += 2

        compact_word = word.replace(" ", "")
        if compact_word and compact_word in compact_text:
            score += 1

    return score


def search_qa(question: str, top_k: int = 3) -> List[Tuple[int, Dict[str, str]]]:
    results = []
    question_words = expand_question_keywords(question)

    for item in qa_items:
        text = normalize_text(item["q"] + " " + item["a"] + " " + item["t"])
        score = calc_match_score(question_words, text)

        if score > 0:
            results.append((score, item))

    results.sort(key=lambda x: x[0], reverse=True)
    return results[:top_k]


def split_manual_paragraphs(text: str) -> List[str]:
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    refined = []

    for para in paragraphs:
        if len(para) > 1200:
            lines = [line.strip() for line in para.split("\n") if line.strip()]
            refined.extend(lines)
        else:
            refined.append(para)

    return refined


manual_paragraphs = split_manual_paragraphs(manual_text)


def search_manual(question: str, top_k: int = 3) -> List[Tuple[int, str]]:
    results = []
    question_words = expand_question_keywords(question)

    for para in manual_paragraphs:
        normalized_para = normalize_text(para)
        score = calc_match_score(question_words, normalized_para)

        if is_definition_question(question):
            if "메뉴는" in para:
                score += 3
            if "기능" in para:
                score += 2
            if "사용량 기준 당월지침계산" in para:
                score += 5
            if "당월지침" in para:
                score += 2

        if score > 0:
            results.append((score, para))

    results.sort(key=lambda x: x[0], reverse=True)
    return results[:top_k]


# -----------------------------
# fallback
# -----------------------------
def get_fallback_message(question: str) -> str:
    normalized_q = normalize_text(question)

    if "사용량 기준 당월지침계산" in normalized_q or "당월지침계산" in normalized_q:
        return (
            "참고자료 기준으로는 '사용량 기준 당월지침계산' 기능이 있으며, "
            "전월지침만 있고 당월지침 없이 사용량만 등록된 경우 등록된 사용량을 기준으로 당월지침을 계산하는 방식입니다."
        )

    if "요금" in normalized_q and "반영" in normalized_q:
        return (
            "자료 업로드 후 요금이 정상적으로 반영되지 않는 경우, "
            "상단의 '요금 계산' 메뉴에서 '계산 방식'을 누른 후 "
            "'사용량 및 요금 재계산'을 선택하고 '요금 계산' 버튼을 클릭하면 됩니다."
        )

    if ("할인" in normalized_q and "반영" in normalized_q) or "복지할인" in normalized_q:
        return (
            "한전 전기 요금 및 복지 할인이 정확하게 반영되지 않을 경우, "
            "한전요금조회 메뉴에서 '요금 다른 세대'와 '복지할인 다른 세대'를 체크한 뒤 "
            "조회 후 '일괄 계산'을 눌러 저장하면 됩니다."
        )

    if "사용량" in normalized_q and ("이상" in normalized_q or "비정상" in normalized_q):
        return (
            "전기 지침 업로드 후 사용량이 비정상적으로 계산되는 경우에는 "
            "당월 지침을 먼저 정확히 저장한 다음, 요금 계산 메뉴에서 "
            "'사용량 및 요금 재계산'을 선택하여 다시 요금 계산을 실행하면 됩니다."
        )

    if "전기검침" in normalized_q:
        return (
            "참고자료에서 전기검침 관련 내용을 충분히 찾지 못했습니다. "
            "예: 전기검침 등록 방법, 요금계산, 한전요금조회처럼 다시 질문해 주세요."
        )

    if "수도검침" in normalized_q:
        return (
            "참고자료에서 수도검침 관련 내용을 충분히 찾지 못했습니다. "
            "예: 수도검침 입력, 감면구분, 요금계산처럼 다시 질문해 주세요."
        )

    return "현재 참고자료에서는 해당 내용을 찾지 못했습니다. 기능명이나 업무 용어 중심으로 다시 질문해 주세요."


# -----------------------------
# Gemini 호출
# -----------------------------
def is_retryable_error(error_text: str) -> bool:
    error_text = error_text.lower()
    return (
        "503" in error_text
        or "unavailable" in error_text
        or "high demand" in error_text
        or "429" in error_text
        or "resource_exhausted" in error_text
    )


def generate_with_retry(prompt: str, max_retries: int = 3) -> str | None:
    delays = [2, 4, 8]

    for attempt in range(max_retries):
        try:
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=prompt,
            )
            answer = getattr(response, "text", None)
            if answer and answer.strip():
                return answer.strip()
            return None

        except Exception as e:
            error_text = str(e)

            if attempt == max_retries - 1:
                raise e

            if is_retryable_error(error_text):
                time.sleep(delays[min(attempt, len(delays) - 1)])
                continue

            raise e

    return None


# -----------------------------
# 답변 생성
# -----------------------------
def choose_context(question: str):
    qa_results = search_qa(question, top_k=3)
    manual_results = search_manual(question, top_k=3)

    qa_context = []
    for score, item in qa_results:
        qa_context.append(
            {
                "score": score,
                "source": "QA",
                "content": f"질문: {item['q']}\n답변: {item['a']}\n태그: {item['t']}",
            }
        )

    manual_context = []
    for score, para in manual_results:
        manual_context.append(
            {
                "score": score,
                "source": "매뉴얼",
                "content": para,
            }
        )

    return qa_context, manual_context


def get_answer(question: str):
    qa_context, manual_context = choose_context(question)

    if not qa_context and not manual_context:
        return get_fallback_message(question), []

    merged_context = []
    merged_context.extend(qa_context)
    merged_context.extend(manual_context)
    merged_context.sort(key=lambda x: x["score"], reverse=True)

    top_context = merged_context[:3]

    context_text = "\n\n".join(
        [f"[{c['source']} / score={c['score']}]\n{c['content']}" for c in top_context]
    )

    prompt = f"""
너는 검침 업무 지원 챗봇이다.
반드시 참고자료에 있는 내용만 근거로 답변해라.

[중요 규칙]
1. 참고자료에 없는 내용은 절대 생성하지 말 것
2. 추측, 상식, 일반론 추가 금지
3. 질문이 "~이 뭐야", "~설명해줘", "~있나" 처럼 묻는 경우에는
   참고자료에 있는 설명 문장을 바탕으로 자연스럽게 설명할 것
4. 가능하면 2~4문장 내로 간단하고 명확하게 작성할 것
5. 참고자료 표현을 최대한 유지하되, 문장 연결은 자연스럽게 해도 됨
6. 참고자료에 근거가 부족하면 부족하다고 말하고, 확인 가능한 내용만 답할 것

[참고자료]
{context_text}

[질문]
{question}
"""

    try:
        answer = generate_with_retry(prompt, max_retries=3)
        if not answer:
            return get_fallback_message(question), top_context
        return answer, top_context

    except Exception:
        return get_fallback_message(question), top_context


# -----------------------------
# UI
# -----------------------------
st.title("검침 챗봇 💬")
st.caption("무료티어 안전형: 로컬 문서 검색 + Gemini 답변 생성")

with st.expander("구조 설명"):
    st.write(
        """
- QA.txt / 검침_manual.txt를 로컬에서 검색합니다.
- 외부 임베딩 API를 사용하지 않습니다.
- 검색된 참고자료만 Gemini에 전달해 답변을 생성합니다.
- 참고자료가 없으면 fallback 문구를 보여줍니다.
"""
    )

if "messages" not in st.session_state:
    st.session_state.messages = []

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.write(msg["content"])
        if msg.get("sources"):
            with st.expander("참고자료 보기"):
                for idx, src in enumerate(msg["sources"], start=1):
                    st.markdown(f"**{idx}. {src['source']} (score={src['score']})**")
                    st.write(src["content"])

user_input = st.chat_input("질문을 입력하세요")

if user_input:
    st.session_state.messages.append({"role": "user", "content": user_input})

    with st.chat_message("user"):
        st.write(user_input)

    answer, source_docs = get_answer(user_input)

    st.session_state.messages.append(
        {
            "role": "assistant",
            "content": answer,
            "sources": source_docs,
        }
    )

    with st.chat_message("assistant"):
        st.write(answer)
        if source_docs:
            with st.expander("참고자료 보기"):
                for idx, src in enumerate(source_docs, start=1):
                    st.markdown(f"**{idx}. {src['source']} (score={src['score']})**")
                    st.write(src["content"])
