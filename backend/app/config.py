"""설정값. 환경변수로 바꿀 수 있고, 없으면 개발용 기본값을 씀."""
import os
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent


def _load_dotenv(path: Path) -> None:
    """backend/.env 파일이 있으면 읽어서 환경변수로 넣음 (이미 있는 값은 유지)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


_load_dotenv(BACKEND_DIR / ".env")

# 가족만 들어오게 하는 공유 토큰. 링크 끝에 ?t=<토큰> 으로 붙여서 공유함.
FAMILY_TOKEN = os.getenv("FAMILY_TOKEN", "dev-token")

DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BACKEND_DIR / 'family.db'}")

FRONTEND_DIR = Path(os.getenv("FRONTEND_DIR", ROOT_DIR / "frontend"))

# 알림 워커: events 테이블을 몇 초마다 확인할지. 0이면 워커를 끔(테스트용).
NOTIFY_INTERVAL_SEC = float(os.getenv("NOTIFY_INTERVAL_SEC", "5"))

# 웹 푸시 키. 둘 다 있어야 실제 푸시를 보냄. 만드는 법은 README 참고.
VAPID_PUBLIC_KEY = os.getenv("VAPID_PUBLIC_KEY", "")
VAPID_PRIVATE_KEY = os.getenv("VAPID_PRIVATE_KEY", "")
VAPID_SUBJECT = os.getenv("VAPID_SUBJECT", "mailto:family@example.com")
