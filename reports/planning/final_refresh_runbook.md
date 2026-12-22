# 12-23 제출물 갱신 런북

- 목적: 2026-12-23 09:00 주간 자동 실행 결과(2026-12-20 주)를 제출물에 반영한다.
- 마감: 2026-12-23 14:00. 13:00까지 끝내고 1시간 버퍼를 둔다.
- 기준선: 2026-12-22 제출물(최신 주 2026-12-13, 드리프트 9주 360행)은 커밋 `d784844`에 있다. 실행이 실패하면 이 기준선으로 낸다.

## 0. 사전 확인 (12-22까지)

- [ ] 작업 트리 깨끗함(`git status`), 기준선 커밋이 origin에 푸시됨
- [ ] 스케줄러 다음 실행이 2026-12-23 09:00인지 확인
- [ ] `C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe` 존재
- [ ] `submission/` 파일 9개(7종 + README + URL) 존재

## 1. 자동 실행 확인 (09:00~09:30)

`scripts/run_weekly.ps1`이 자동 실행한다. 성공 판정:

- [ ] `reports/monitoring/monitoring_2026-12-20.md` 생성, 품질 7항목 통과
- [ ] `data/processed/stay_scores_2026-12-20.csv` 40행, 구간 합 40
- [ ] `reports/dashboards/dashboard_2026-12-20.html` 생성, `deploy/vercel/index.html`이 2026-12-20 주를 봄
- [ ] `reports/model/drift_2026-12-20.md` 생성(정답 확정 구간 10주 400행, AUC·ECE 판정 확인)
- [ ] 새 커밋 생성·푸시됨, Vercel production 배포 성공

실패하면 10:30까지 재실행(`-NoFetch` 등)을 시도하고, 안 되면 플랜 B로 전환한다.

## 2. 리포트 수치 갱신 (09:30~10:00)

새 수치를 먼저 확정한다.

- 최신 주(2026-12-20) 안정/경계/위험 개수: `stay_scores_2026-12-20.csv`의 `band` 빈도
- 직전 주(2026-12-13) 수치: 기존 값(18/11/11)
- 최신 채점일: 2026-12-20

`reports/analysis/modeling_report.md`

- 4행: `운영 채점은 2026-12-13까지` → `운영 채점은 2026-12-20까지`
- 176행: `2026-12-13 주는 안정 18, 경계 11, 위험 11이고` → 새 주 수치로 교체 (직전 주 비교 문장은 `reports/analysis/insight_report.md`에만 있다)

`reports/analysis/insight_report.md`

- 5행: `최신 채점: 2026-12-13 (안정 18 / 경계 11 / 위험 11)` → `최신 채점: 2026-12-20 (…)`
- 146행: 직전 주·최신 주 문장(2026-12-06 안정 16 → 2026-12-13 안정 18)을 새 주 기준으로 교체. 경계 후보 개수도 새 값으로

`reports/analysis/report.md`

- 132행: `2026-12-13 주 결과는 안정 18 / 경계 11 / 위험 11` → 12-20 새 값
- 225행: 드리프트 문구 `(2026-12-13: 9주 360행, AUC 0.8874·95% CI 0.851~0.926, ECE 0.0494·0.040~0.097, 판정 정상)` → 12-20 기준 새 수치·판정(10주 400행 예상)
- 238행: `stay_scores_2026-12-13.csv`·`stay_alerts_2026-12-13.csv`·`promo_targets_2026-12-13.csv` → 2026-12-20, 경계 후보 개수도 새 값
- 239행: `dashboard_2026-12-13.html`, `monitoring_2026-12-13.md`, `drift_2026-12-13.md` → 2026-12-20

`README.md`

- 243행: 12-13 결과 줄 → 12-20 새 값(12-06 줄은 이력이라 유지)
- 273행: 드리프트 12-13 기준 → 12-20 새 수치·판정
- 116·119행의 `--week 2026-12-13`은 명령 예시라 그대로 둔다

md 수정 후 HTML 재생성:

```
python -m src.build_report_html
```

- `reports/analysis/report.html`·`eda_report.html`이 다시 만들어지고, 리포트 본문이 12-20 기준이 된다.
- 작성일(`작성: 2026-12-16`)과 데이터 기준(2023-06-18~2026-11-29)은 바꾸지 않는다.

## 3. 발표자료 갱신 (10:00~10:20)

```
python scripts/update_deck_week.py --week 2026-12-20
```

- 바뀌는 곳: 슬라이드 8 요약·발표자 노트, 슬라이드 6 그림 설명, 슬라이드 10 후보 수
- 레거시 8장용 `scripts/update_presentation_week.py`는 현재 10장 발표자료에서 도형 인덱스 오류가 나므로 쓰지 않는다
- 슬라이드 1의 발표일 `2026-12-23`은 그대로 둔다. 슬라이드 4·5의 표(검증 2026 고정 수치)는 바꾸지 않는다

## 4. 제출물 재생성 (10:20~10:50)

```
python scripts/build_submission.py --week 2026-12-20 --date 2026-12-23
```

이 스크립트가 하는 일:

- PDF 3종: `reports/analysis/{eda,modeling,insight}_report.md` → HTML → Edge headless 인쇄
- `2_분석_코드.txt`: 현재 코드로 재생성(코드 변경이 없으면 생성일만 바뀜)
- `5_발표자료.pptx`: `reports/presentations/포트폴리오_발표자료.pptx` 복사
- `7_대시보드.zip`: 2026-12-20 대시보드 + 실행 묶음 21항목(총 23개)
- `6_GitLab_주소.txt`: 현재 git HEAD를 최신 커밋으로 기록

## 5. 검증·커밋 (10:50~12:30)

- [ ] `python -m pytest` 21개 통과
- [ ] PDF 쪽수 10 / 10 / 11, 파일 크기 10KB 이상
- [ ] `7_대시보드.zip` 항목 23개, `dashboard_2026-12-20.html` 포함
- [ ] 대시보드 URL이 2026-12-20 주를 표시
- [ ] PPT 10장·발표자 노트 10개, 새 수치와 일치
- [ ] `git status`에 의도한 파일만 있음
- [ ] `report.html`·`README.md`·`report.md`에 12-13 최신 수치가 남아 있지 않음(직전 주 비교 문장은 예외)

```
git add reports submission README.md
git commit -m "[submission] 2026-12-20 주 기준 제출물 갱신"
git push origin main
git push github main
```

커밋 후 `6_GitLab_주소.txt`는 주간 실행 커밋을 가리킨다(이전 관행과 동일, 한 커밋 뒤처짐). 시간이 남으면 갱신 커밋을 다시 적고 amend한다.

## 플랜 B — 12:00까지 갱신이 안 되면

1. `git checkout -- reports submission`으로 기준선 복원
2. 기준선 PDF·PPT·zip 그대로 제출 (최신 주 2026-12-13)
3. 제출 후 `이번 주 결과는 12-23 자동 실행 전 기준`임을 발표에서 한 줄 언급

기준선은 이미 완성·커밋돼 있으므로 복원만 하면 14:00 마감을 지킬 수 있다.

## 발표 동선 (13:30~14:00)

- 13:35 Streamlit 기동: `.venv\Scripts\streamlit.exe run app/app.py --server.port 8501` (백그라운드), 「잔류 예측」 탭을 미리 열어 모델 로드
- 13:40 정적 대시보드를 탭으로 열기: https://netflix-top10-dashboard.vercel.app (새 주 표시 확인), 로컬 백업 `reports/dashboards/dashboard_2026-12-20.html`
- 발표: 슬라이드 5 후보 → 정적 대시보드에서 후보 11개 확인 → 질문이 나오면 Streamlit 「잔류 예측」 탭으로 즉석 계산
- 「주간 채점」 탭은 비상용으로만 둔다(Supabase 의존). 네트워크가 불안하면 정적 대시보드만 쓴다
- 대시보드 URL은 슬라이드 6 하단에 있다
