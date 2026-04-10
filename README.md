# 검침챗봇

1. 가상환경 생성 및 활성화
python -m venv venv
venv\Scripts\activate

2. 패키지 설치
pip install -r requirements.txt

3. 환경변수 설정 (.env)
GOOGLE_API_KEY=YOUR_API_KEY

4. 실행
streamlit run app_langchain.py

📁 프로젝트 구조
.
├── app.py
├── 검침QA.txt
├── 검침_manual.txt
├── requirements.txt
└── .env

🚀 향후 개선 방향
임베딩 기반 검색 적용 (Vector Search)
Query Rewrite 기능 추가
LangGraph 기반 Agent 구조 확장
검색 정확도 고도화

📝 기타
본 프로젝트는 무료 환경에서도 안정적으로 동작하도록 설계되었습니다.

