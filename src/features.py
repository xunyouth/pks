"""변수 만들기 함수 모음: 노트북과 배치 채점이 같은 코드를 쓴다."""
from pathlib import Path

import numpy as np
import pandas as pd


def add_key(df: pd.DataFrame) -> pd.DataFrame:
    """작품 키(key)와 영화/TV 구분(cat2)을 만든다. 1.0과 같은 규칙."""
    s = df["season_title"]
    df = df.copy()
    df["key"] = s.mask(s == "N/A").fillna(df["show_title"])
    df["cat2"] = df["category"].str.split(" ").str[0]
    return df


def normalize_text(s: pd.Series) -> pd.Series:
    """대소문자·앞뒤 공백·중복 공백·곱은따옴표 차이를 맞춘 비교용 문자열."""
    out = s.fillna("").astype(str).str.strip()
    out = out.str.replace("[\u2018\u2019\u201c\u201d\u00b4]", "'", regex=True)
    out = out.str.replace(r"\s+", " ", regex=True)
    return out.str.casefold()


def add_canonical_key(df: pd.DataFrame) -> pd.DataFrame:
    """key(표시용 원문)는 두고, 표기 차이를 맞춘 key_norm을 더한다."""
    df = add_key(df)
    df["key_norm"] = normalize_text(df["key"])
    return df


def add_stay_label(df: pd.DataFrame, key_col: str = "key") -> pd.DataFrame:
    """다음 주 같은 category·key가 있으면 stay=1, 없으면 0.

    마지막 주는 다음 주가 없어 0이 되므로, 호출부에서 학습·분석 전에 제외한다.
    """
    df = df.copy()
    nxt = df[["week", "category", key_col]].drop_duplicates().copy()
    nxt["week"] = nxt["week"] - pd.Timedelta(days=7)
    nxt["stay"] = 1
    out = df.merge(nxt, on=["week", "category", key_col], how="left")
    out["stay"] = out["stay"].fillna(0).astype(int)
    return out


def add_history_features(df: pd.DataFrame, key_col: str = "key") -> pd.DataFrame:
    """전주 순위·조회수 변화율·연속 주수 등 이력 변수를 만든다.

    (category, key_col)별로 week 정렬 후 shift하므로 미래 값이 섞이지 않는다.
    전주가 바로 전 주(7일 전)가 아니면 전주 정보는 결측으로 둔다.
    key_col="key_norm"을 주면 표기 차이를 합친 작품 단위로 계산한다.
    """
    df = df.sort_values(["category", key_col, "week"]).reset_index(drop=True).copy()

    g = df.groupby(["category", key_col], sort=False)
    week_prev = g["week"].shift(1)
    gap_ok = (df["week"] - week_prev).dt.days.eq(7)
    df["rank_prev"] = g["weekly_rank"].shift(1).where(gap_ok)
    df["views_prev"] = g["weekly_views"].shift(1).where(gap_ok)

    gap_arr = (~gap_ok.fillna(False)).to_numpy()
    grp_id = df["category"].astype(str) + "|" + df[key_col].astype(str)
    new_group = grp_id.ne(grp_id.shift()).to_numpy()
    streak = np.ones(len(df), dtype=int)
    s = 1
    for i in range(len(df)):
        if new_group[i] or gap_arr[i]:
            s = 1
        else:
            s += 1
        streak[i] = s
    df["streak"] = streak

    df["rank_prev_fill"] = df["rank_prev"].fillna(11)
    df["is_new"] = df["rank_prev"].isna().astype(int)
    df["rank_delta"] = (df["rank_prev"] - df["weekly_rank"]).fillna(0)
    df["log_views_ratio"] = (np.log1p(df["weekly_views"]) - np.log1p(df["views_prev"])).fillna(0)
    df["log_streak"] = np.log1p(df["streak"])
    return df


def add_history_features_v3(df: pd.DataFrame, key_col: str = "key_norm") -> pd.DataFrame:
    """v3용 이력 변수. 전체 타임라인(2021~)에서 계산한 뒤 분석 기간을 자른다.

    - true_cum_weeks: 이번 주 전까지 Top 10에 든 주 수(재진입해도 누적)
    - entry_no: 몇 번째 진입 구간인지(1이면 첫 진입)
    - weeks_since_prev: 직전 등장과의 간격(주). 첫 등장이면 결측
    - best_rank_before / prior_stay_rate: 이번 주 전까지 최고 순위·잔류율
    stay가 있어야 prior_stay_rate를 만들 수 있다.
    """
    df = add_history_features(df, key_col=key_col)
    df = df.sort_values(["category", key_col, "week"]).reset_index(drop=True)
    g = df.groupby(["category", key_col], sort=False)
    gap_days = (df["week"] - g["week"].shift(1)).dt.days
    df["weeks_since_prev"] = gap_days.div(7)
    df["true_cum_weeks"] = g.cumcount()
    df["_new_entry"] = gap_days.ne(7)
    df["entry_no"] = (df.groupby(["category", key_col], sort=False)["_new_entry"]
                      .cumsum().astype(int))
    df["best_rank_before"] = g["weekly_rank"].transform(
        lambda s: s.shift(1).expanding().min())
    if "stay" in df.columns:
        df["prior_stay_rate"] = g["stay"].transform(
            lambda s: s.shift(1).expanding().mean())
    return df.drop(columns="_new_entry")


def add_country_features(countries: pd.DataFrame, key_col: str = "key_norm") -> pd.DataFrame:
    """국가별 Top 10에서 같은 주의 국가 분포와 전주 대비 변화를 만든다.

    반환은 (week, cat2, key_col) 1행씩. 전주가 정확히 7일 전이 아니면
    전주 값은 결측으로 둔다. 국가 파일에는 조회수가 없어 순위만 쓴다.
    """
    c = countries.copy()
    cur = (c.groupby(["week", "cat2", key_col])
             .agg(n_countries=("country_name", "nunique"),
                  best_country_rank=("weekly_rank", "min"),
                  median_country_rank=("weekly_rank", "median"),
                  std_country_rank=("weekly_rank", "std"),
                  n_countries_top3=("weekly_rank", lambda x: int((x <= 3).sum())),
                  n_countries_top5=("weekly_rank", lambda x: int((x <= 5).sum())),
                  n_countries_rank1=("weekly_rank", lambda x: int((x == 1).sum())))
             .reset_index())
    cur["share_top3"] = cur["n_countries_top3"] / cur["n_countries"]
    cur["share_top5"] = cur["n_countries_top5"] / cur["n_countries"]
    cur["std_country_rank"] = cur["std_country_rank"].fillna(0)

    cur = cur.sort_values(["cat2", key_col, "week"]).reset_index(drop=True)
    g = cur.groupby(["cat2", key_col], sort=False)
    week_prev = g["week"].shift(1)
    gap_ok = (cur["week"] - week_prev).dt.days.eq(7)
    cur["n_countries_prev"] = g["n_countries"].shift(1).where(gap_ok)
    cur["best_country_rank_prev"] = g["best_country_rank"].shift(1).where(gap_ok)
    cur["median_country_rank_prev"] = g["median_country_rank"].shift(1).where(gap_ok)
    cur["n_countries_delta"] = cur["n_countries"] - cur["n_countries_prev"]
    return cur


def add_title_features(df: pd.DataFrame) -> pd.DataFrame:
    """시즌·파트 표기와 보정 런타임을 만든다.

    runtime 0·결측은 weekly_hours_viewed / weekly_views로 보정한다.
    이 실효 런타임은 원본 runtime과 상관 0.897로, TV의 0값을 메우는 용도다.
    """
    df = df.copy()
    st = df["season_title"].fillna("")
    season_word = st.str.extract(r"(?i)season\s*(\d+)")[0]
    season_s = st.str.extract(r"(?i)(?:^|[\s:])s(\d{1,2})\b")[0]
    df["season_no"] = pd.to_numeric(season_word.fillna(season_s), errors="coerce")
    df["part_no"] = pd.to_numeric(st.str.extract(r"(?i)part\s*(\d+)")[0], errors="coerce")
    df["is_limited"] = st.str.contains("(?i)limited series").astype(int)
    df["is_multi_part"] = df["part_no"].notna().astype(int)
    df["is_raw"] = (df["show_title"].str.match(r"(?i)^raw")
                    | st.str.match(r"(?i)^raw")).astype(int)

    implied_runtime = df["weekly_hours_viewed"] / df["weekly_views"]
    df["runtime_clean"] = df["runtime"].where(df["runtime"] > 0, implied_runtime)
    return df


def add_calendar_features(df: pd.DataFrame) -> pd.DataFrame:
    """주차의 월·연중 주 번호를 더한다. 연말 시즌 효과를 트리에 맡긴다."""
    df = df.copy()
    df["month"] = df["week"].dt.month
    df["week_of_year"] = df["week"].dt.isocalendar().week.astype(int)
    return df


def build_title_attributes(df: pd.DataFrame, runtime_col: str = "runtime") -> pd.DataFrame:
    """작품-카테고리 쌍 1개 = 1행인 작품 속성표를 만든다.

    주 단위 행(주×작품)을 작품 단위로 모아, 어떤 속성을 가진 작품이
    다음 주에도 남는지 비교할 때 쓴다. 원본 df는 바꾸지 않는다.
    runtime 0은 상영 시간으로 볼 수 없어 결측으로 두고 중앙값을 낸다.
    runtime_clean을 넘기면 hours/views로 보정한 런타임을 쓴다.
    시즌 수는 season_title이 주간 방송 회차를 담는 경우가 있어(Raw 91개)
    속성으로 쓰지 않는다.
    """
    d = df.sort_values(["category", "key", "week"]).copy()
    rows = []
    for (category, key), g in d.groupby(["category", "key"], sort=False):
        weeks = g["week"].reset_index(drop=True)
        gaps = weeks.diff().dt.days
        n_entries = 1 + int((gaps.iloc[1:] != 7).sum())
        streak = best = 1
        for gap in gaps.iloc[1:]:
            streak = streak + 1 if gap == 7 else 1
            best = max(best, streak)
        rows.append({
            "category": category,
            "cat2": g["cat2"].iloc[0],
            "key": key,
            "show_title": g["show_title"].iloc[0],
            "runtime_h": g[runtime_col].replace(0, np.nan).median(),
            "n_weeks": len(g),
            "first_week": weeks.iloc[0],
            "last_week": weeks.iloc[-1],
            "max_streak": best,
            "n_entries": n_entries,
            "stay_rate": g["stay"].mean(),
        })

    out = pd.DataFrame(rows)
    out["lang"] = np.where(out["category"].str.contains("Non-English"), "Non-English", "English")
    out["multi_week"] = (out["n_weeks"] >= 2).astype(int)
    cols = ["category", "cat2", "lang", "key", "show_title", "runtime_h", "n_weeks",
            "first_week", "last_week", "max_streak", "n_entries", "stay_rate", "multi_week"]
    return out[cols]


def build_quality_checks(global_df: pd.DataFrame, countries_df: pd.DataFrame,
                         start: str = "2023-06-18") -> pd.DataFrame:
    """원본 구조와 알려진 이슈를 한 표로 점검한다. 통과/확인만 표시한다."""
    start = pd.Timestamp(start)
    g = add_canonical_key(global_df) if "key_norm" not in global_df.columns else global_df.copy()
    c = add_canonical_key(countries_df) if "key_norm" not in countries_df.columns else countries_df.copy()

    checks = []

    def add(name: str, value, rule: str, ok: bool) -> None:
        checks.append({"점검": name, "결과": value, "기준": rule,
                       "판정": "통과" if ok else "확인"})

    weeks = pd.Series(sorted(g["week"].unique()))
    gaps = int((weeks.diff().dt.days.iloc[1:] != 7).sum())
    add("주차 간격", f"{g['week'].min().date()} ~ {g['week'].max().date()} ({len(weeks)}주)",
        "7일 간격, 빠진 주 없음", gaps == 0 and len(weeks) == 284)

    per_cat = g.groupby(["week", "category"]).size()
    add("주×카테고리 행 수", sorted(per_cat.unique().tolist()), "10행", per_cat.eq(10).all())
    add("중복(주·카테고리·작품·시즌)",
        int(g.duplicated(["week", "category", "show_title", "season_title"]).sum()), "0건",
        g.duplicated(["week", "category", "show_title", "season_title"]).sum() == 0)
    add("순위 범위", f"{int(g['weekly_rank'].min())}~{int(g['weekly_rank'].max())}", "1~10",
        g["weekly_rank"].between(1, 10).all())
    add("분석 기간 조회수 결측", int(g.loc[g["week"] >= start, "weekly_views"].isna().sum()),
        "0건", g.loc[g["week"] >= start, "weekly_views"].isna().sum() == 0)

    cweeks = c[c["week"] >= start].groupby("week")["country_name"].nunique()
    add("분석 기간 주당 국가 수", f"{cweeks.min()}~{cweeks.max()}개", "변동 없음", cweeks.nunique() == 1)
    add("국가 파일 중복(주·국가·카테고리·순위)",
        int(c.duplicated(["week", "country_name", "category", "weekly_rank"]).sum()), "0건",
        c.duplicated(["week", "country_name", "category", "weekly_rank"]).sum() == 0)

    variants = g.groupby(["category", "key_norm"])["key"].nunique()
    add("제목 표기 변형(전체)", int((variants > 1).sum()), "0건", variants.max() <= 1)

    gg = g.sort_values(["category", "key_norm", "week"]).copy()
    calc_cum = gg.groupby(["category", "key_norm"]).cumcount() + 1
    add("누적 주수 리셋 의심(전체)", int((gg["cumulative_weeks_in_top_10"] != calc_cum).sum()),
        "0건", (gg["cumulative_weeks_in_top_10"] == calc_cum).all())
    add("분석 기간 런타임 0", int(g.loc[g["week"] >= start, "runtime"].eq(0).sum()),
        "0건", g.loc[g["week"] >= start, "runtime"].eq(0).sum() == 0)
    return pd.DataFrame(checks)


def load_raw_data(raw_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    """원본 TSV 두 개를 읽어 week를 날짜로 바꾼다. 원본은 수정하지 않는다."""
    g = pd.read_csv(raw_dir / "all-weeks-global.tsv", sep="\t")
    c = pd.read_csv(raw_dir / "all-weeks-countries.tsv", sep="\t")
    g["week"] = pd.to_datetime(g["week"])
    c["week"] = pd.to_datetime(c["week"])
    return g, c


def build_enriched_data(global_df: pd.DataFrame, countries_df: pd.DataFrame,
                        start: str = "2023-06-18",
                        drop_last_week: bool = True) -> pd.DataFrame:
    """v3 학습·채점용 고도화 데이터를 원본에서 다시 만든다.

    6.0 노트북과 같은 순서로 전체 타임라인의 이력·국가 분포를 계산한 뒤
    분석 기간을 자른다. drop_last_week=True면 정답이 없는 마지막 주를 뺀다.
    batch 채점은 False로 두어 마지막 주(2026-12-06)까지 예측한다.
    """
    g = add_canonical_key(global_df)
    c = add_canonical_key(countries_df)

    g = add_stay_label(g, key_col="key_norm")
    country = add_country_features(c)
    g = add_history_features_v3(g, key_col="key_norm")
    g = add_title_features(g)
    g = add_calendar_features(g)

    last_week = g["week"].max()
    keep = g["week"] >= pd.Timestamp(start)
    if drop_last_week:
        keep &= g["week"] < last_week
    g = g[keep].copy()
    g = g.merge(country, on=["week", "cat2", "key_norm"], how="left")
    g["n_countries"] = g["n_countries"].fillna(0).astype(int)
    g["log_views"] = np.log1p(g["weekly_views"])
    return g


def build_matrix(df: pd.DataFrame, bundle: dict) -> np.ndarray:
    """저장된 모델 bundle 기준으로 모델 입력 행렬을 만든다.

    v3 bundle처럼 fill_values가 있으면 결측을 먼저 채운다. 학습 때와 같은
    규칙(첫 등장 이력 0/11/-1, 시즌 없음 0)을 배치에도 적용하기 위해서다.
    """
    d = df
    fills = bundle.get("fill_values") or {}
    if fills:
        d = df.copy()
        for col, value in fills.items():
            if col in d.columns:
                d[col] = d[col].fillna(value)
        for col in bundle["num_cols"]:
            if col in d.columns:
                d[col] = d[col].fillna(-1)

    num = d[bundle["num_cols"]].to_numpy()
    dum = pd.get_dummies(d["category"], drop_first=True).reindex(
        columns=bundle["dummy_cols"], fill_value=0)
    cum_bin = pd.cut(d["cumulative_weeks_in_top_10"], bins=bundle["cum_bins"],
                     labels=bundle["cum_labels"])
    cum_cols = [f"cum_{lab}" for lab in bundle["cum_labels"][1:]]
    cum_dum = pd.get_dummies(cum_bin, prefix="cum", drop_first=True).reindex(
        columns=cum_cols, fill_value=0)
    return np.hstack([num, dum.to_numpy(), cum_dum.to_numpy()])
