# 넷플릭스 Top 10 잔류 예측 프로젝트

## 1. 프로젝트 소개
이번 주 넷플릭스 글로벌 Top 10 작품이 다음 주에도 Top 10에 남을지 예측한다.

- **활용 관점**: 마케팅 담당자가 한정된 프로모션 자원(홈 화면 노출, SNS 프로모션)을 어느 작품에 쓸지 정하는 근거를 제공한다.
- **대표 사례**: 케이팝 데몬 헌터스 (데이터 속 이름: `"KPop Demon Hunters"`, 카테고리: `Films (English)`)

## 2. 문제 정의
- **예측할 것**: 다음 주에도 같은 카테고리 글로벌 Top 10에 있으면 `1`(잔류), 없으면 `0`(이탈)으로 정의하는 이진 분류 문제.
- **설명할 것**: 이번 주 순위, 조회수, 시청 시간, Top 10에 든 국가 수 같은 요인 중 무엇이 잔류와 이탈을 가르는가.
- **데이터 한 줄의 단위**: 어느 주의 어느 작품 하나.

## 3. 데이터
- **출처**: Netflix Top 10 (https://www.netflix.com/tudum/top10)
- **다운로드 날짜**: 2026-12-09
- **파일 설명**:
  - `data/raw/all-weeks-global.tsv`: 전 세계 주간 Top 10 (순위·시청 시간·조회수 포함)
  - `data/raw/all-weeks-countries.tsv`: 국가별 주간 Top 10 (순위만 있음)
- **읽는 방법**: 탭으로 구분된 TSV 파일이므로 `pd.read_csv(경로, sep="\t")`로 읽는다.
- **주의할 점**:
  - 원본은 수정하지 않는다. 용량이 커서 GitLab에 올리지 않으므로, 위 주소에서 직접 받아 `data/raw/`에 넣어야 한다.
  - 파일이 매주 업데이트되므로 다운로드 날짜(2026-12-09)의 파일로 끝까지 분석한다.
  - **순위 기준 변경**: 2023년 6월에 순위 기준이 시청 시간에서 조회수(`weekly_views`)로 바뀌었다. 분석 기간은 조회수가 처음 나오는 2023-06-18 주부터로 확정.
  - **누적 주수 의미**: `cumulative_weeks_in_top_10`은 연속 주수가 아니라 Top 10에 들었던 주를 모두 더한 값이다.

## 4. 폴더 구조
```text
1차 개인프로젝트/
├── app/                # Streamlit 대시보드 (선택)
├── data/
│   ├── interim/        # 전처리 중간 산출물
│   ├── processed/      # 분석과 모델링에 바로 쓰는 데이터 (정답 칸 포함)
│   └── raw/            # 넷플릭스 공식 TSV 원본 데이터 (수정 금지)
├── models/             # 학습한 모델 파일
├── notebooks/          # 단계별 분석 및 모델링 노트북
│   ├── 1.0-data-understanding.ipynb
│   ├── 2.0-eda.ipynb
│   ├── 3.0-modeling.ipynb
│   └── 4.0-insight.ipynb
├── references/         # 컬럼 설명표, 순위 기준 변경(2023년 6월) 메모
├── reports/
│   └── figures/        # 리포트에 넣을 그래프 이미지
├── src/                # 전처리·정답 칸 만들기 함수 (__init__.py 포함)
├── .gitignore
├── README.md
└── requirements.txt
```

## 5. 실행 방법 (Windows 기준)
```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```
1. 위 명령어로 가상환경을 만들고 필요한 패키지를 설치한다.
2. 데이터 파일 2개(`all-weeks-global.tsv`, `all-weeks-countries.tsv`)를 받아 `data/raw/`에 넣는다.
3. `notebooks/` 안의 노트북을 번호 순서대로 실행한다.

## 6. 진행 단계와 현황
**현재 상황**: 1단계(데이터 이해와 문제 정의) 완료, 2단계(EDA) 진행 예정

1. 데이터 이해와 문제 정의: `notebooks/1.0-data-understanding.ipynb` (완료)
2. EDA: `notebooks/2.0-eda.ipynb`
3. 기초 모델링 (시간 순서 기준 검증, 기준 모델·로지스틱 회귀·트리 모델 비교): `notebooks/3.0-modeling.ipynb`
4. 인사이트 도출: `notebooks/4.0-insight.ipynb`
5. 리포트 작성: `reports/` (여유가 있으면 Streamlit 대시보드: `app/`)

## 7. 결과

### 7-1. 데이터 요약 (1.0-data-understanding)
- 분석 기간: 2023-06-18 ~ 2026-11-29 주 (181주, week는 집계 주의 마지막 날인 일요일). 2026-12-06 주는 정답 칸 계산에만 사용
- 표본 수 (주×작품, 마지막 주 제외): 7,240
- 전체 잔류율: 56.17% (4,067개)
- 카테고리별 잔류율: Films (English) 48.01%, Films (Non-English) 54.53%, TV (English) 57.85%, TV (Non-English) 64.31%
- 국가별 파일과 연결된 비율: 98.04% (7,240행 중 7,098행). 연결되지 않은 142행은 Top 10에 든 국가 수를 0으로 처리

### 7-2. 잔류/이탈을 가르는 요인 (2.0-eda, 3.0-modeling)
- EDA에서 본 관계 (순위·조회수·시청 시간·Top 10에 든 국가 수): (분석 후 작성)
- 모델에서 본 중요 변수 (로지스틱 회귀 계수, 트리 모델 변수 중요도): (분석 후 작성)

### 7-3. 모델 성능 비교 (3.0-modeling)
- 학습 기간: (분석 후 작성) / 검증 기간: (분석 후 작성)

| 모델 | ROC-AUC | 정밀도 | 재현율 | F1 |
|---|---|---|---|---|
| 기준 모델 (순위만) | | | | |
| 로지스틱 회귀 | | | | |
| 트리 모델 | | | | |

### 7-4. 비즈니스 인사이트 (4.0-insight)
- 잔류 확률 구간(안정·경계·위험)별 실행 제안: (분석 후 작성)
- 오류의 비즈니스 비용 (마케팅비 낭비 / 기회 손실): (분석 후 작성)

### 7-5. 대표 사례: KPop Demon Hunters
- 실제 Top 10 이력: 마지막 Top 10 주 2026-11-08, 누적 69주 (첫 주와 연속 주수는 2주차에 작성)
- 모델 예측과 실제 비교: (분석 후 작성)

## 8. 한계
- 매출·구독자 데이터가 없어 ROI를 계산할 수 없다.
- 상관관계만 볼 수 있고 인과관계는 검증할 수 없다.
- 10위 밖 순위 정보가 없다.
- 2023년 6월에 순위 기준이 바뀌었다.
- 데이터 첫 주와 마지막 주에 걸친 작품은 실제 체류 기간이 잘려 있다.

## 9. 사용 도구
- `pandas`, `numpy`, `matplotlib`, `seaborn`, `scikit-learn`
- Jupyter Notebook, helpycode, Helpy Chat, Antigravity IDE, GitLab
- Streamlit (선택)
