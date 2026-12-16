"""pytest가 저장소 루트의 src 패키지를 찾도록 경로를 더한다."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
