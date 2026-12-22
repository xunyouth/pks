# Streamlit Cloud 전환 런북

## 1. 앱 배포
1. https://share.streamlit.io 접속 → GitHub `xunyouth`로 로그인.
2. **Create app** → Repository `xunyouth/pks`, Branch `main`, Main file path `app/app.py`.
3. App URL은 `netflix-top10-app`처럼 사용할 이름으로 지정.
4. **Advanced settings** → Python 3.12 선택.
5. Secrets에 아래 두 개만 넣는다. `SUPABASE_SERVICE_KEY`는 넣지 않는다.

```toml
SUPABASE_URL = "https://zllwdonvvqzujwujeeem.supabase.co"
SUPABASE_ANON_KEY = "<.streamlit/secrets.toml의 sb_publishable_... 값>"
```

6. **Deploy** 후 `https://<앱이름>.streamlit.app`이 열리는지, 「주간 채점」 탭에 12-13 데이터가 보이는지 확인.

## 2. 대시보드 URL 교체
- 새 Streamlit Cloud URL을 확정한다.
- `src/build_dashboard.py`의 `APP_URL`을 그 주소로 바꾼다.
- `python -m src.build_dashboard --week 2026-12-13` 실행.
- `powershell -ExecutionPolicy Bypass -File scripts\deploy_dashboard.ps1` 실행.
- 대시보드에서 선정 → `확률 계산` 링크가 Streamlit Cloud로 열리는지 확인.

## 3. 정리
- Render `netflix-top10-app` 서비스는 삭제해도 된다.
- Supabase `promo_picks`와 Vercel 정적 대시보드는 그대로 둔다.
- 12-23 09:00 자동 실행과 12-20 최종 제출물 생성 절차는 기존 런북 그대로 유지.

## 4. 발표 전 확인
- 발표 5~10분 전에 Streamlit Cloud 앱을 한 번 열어 예열한다.
- 앱의 「주간 채점」, 대시보드의 `확률 계산`·`일괄 계산`, 후보 선정 공유를 확인한다.
