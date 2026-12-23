1차 프로젝트 제출물 (넷플릭스 Top 10 잔류 예측)
================================================

1. 1_EDA_리포트.pdf                   — EDA 리포트: 목적·질문·품질·발견·한계·다음 단계 (10쪽)
2. 2_분석_코드.txt                  — 노트북 1.0~7.0 코드 + src/app/scripts/tests 전체
3. 3_모델링_결과_보고서.pdf           — 모델 비교·보정·오차 분석·따로 떼어 둔 시험·운영 적용 (10쪽)
4. 4_비즈니스_인사이트_리포트.pdf     — 3줄 요약·구간별 전략·비용·절반 비교 실험·기대 효과 (11쪽)
5. 5_발표자료.pptx                 — 발표용 포트폴리오 덱 (10장, 서론·본론·결론)
6. 6_GitLab_주소.txt                — 저장소 URL·브랜치·기준 커밋(2026-12-23)
7. 7_대시보드_URL.txt              — https://netflix-top10-dashboard.vercel.app
   (예비) 7_대시보드.zip           — 정적 대시보드 + Streamlit 앱 실행 묶음

재생성
- `python scripts/build_submission.py` — PDF·코드 TXT·발표자료·대시보드 zip·GitLab 주소를 한 번에 다시 만든다
- PDF: reports/analysis/eda_report.md, reports/analysis/modeling_report.md, reports/analysis/insight_report.md를 HTML로 변환 후 Edge headless 인쇄
- 코드 TXT: notebooks/*.ipynb(1.0~7.0) 코드·설명 셀 + src/*.py + app/app.py + scripts/*.ps1·*.py + tests/*.py
