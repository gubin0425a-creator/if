"""공통 설정값."""
from pathlib import Path

APP_ID = "irescue"
APP_NAME = "iRescue"
APP_TITLE = "iRescue — 아이폰 잠금 해제 / 복원 도구"
VERSION = "0.1.0"

DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 9500

DATA_DIR = Path.home() / ".irescue"
IPSW_DIR = DATA_DIR / "ipsw"          # 다운로드한 펌웨어 보관
CACHE_DIR = DATA_DIR / "cache"        # ipsw.me 응답 캐시
for _d in (DATA_DIR, IPSW_DIR, CACHE_DIR):
    _d.mkdir(parents=True, exist_ok=True)

IPSW_ME_DEVICE_API = "https://api.ipsw.me/v4/device/{identifier}"

# Apple 공식 지원 링크 ('나의 찾기' 합법 절차용)
LINKS = {
    "iforgot": "https://iforgot.apple.com/password/verify/appleid?language=ko_KR",
    "icloud_find": "https://www.icloud.com/find",
    "appleid": "https://account.apple.com/",
    "activation_lock_support": "https://support.apple.com/ko-kr/HT201441",
    "activation_lock_request": "https://al-support.apple.com/",
    "apple_support_kr": "https://support.apple.com/ko-kr",
    "forgot_passcode_apple": "https://support.apple.com/ko-kr/HT204306",
    "pymobiledevice3": "https://github.com/doronz88/pymobiledevice3",
}

# 복구/DFU 모드 USB product-id (pymobiledevice3 irecv.Mode 값 = idProduct)
USB_APPLE_VENDOR = 0x05AC
USB_MODE_IDS = {
    0x1280: "recovery",
    0x1281: "recovery",
    0x1282: "recovery",
    0x1283: "recovery",
    0x1222: "recovery",  # WTF 모드도 복구 계열로 표시
    0x1227: "dfu",
}
