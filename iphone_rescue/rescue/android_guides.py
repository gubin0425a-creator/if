"""안드로이드 기종별 복구(Recovery) 모드 진입/초기화 가이드와 FRP 공식 절차 콘텐츠."""

# ---------------------------------------------------------------------------
# 복구 모드 진입 & 공장 초기화 — 제조사 공식 지원 문서 기준
# ---------------------------------------------------------------------------

WIPE_MENU_STEPS = [
    "복구(Recovery) 메뉴가 뜨면 볼륨 버튼으로 「Wipe data/factory reset」으로 이동합니다.",
    "전원 버튼으로 선택합니다.",
    "「Yes」또는「Factory data reset」을 선택해 초기화를 확정합니다. (모든 데이터 삭제)",
    "완료되면 「Reboot system now」를 선택합니다. 초기 설정 화면으로 부팅됩니다.",
]

RECOVERY_GUIDES = {
    "samsung_new": {
        "title": "삼성 최신 모델 (Galaxy S20 이후 · 홈 버튼 없음)",
        "models": "Galaxy S20~S25, Note20, Z Flip/Fold 시리즈 등",
        "steps": [
            "기기 전원을 끕니다. (안 꺼지면 전원+볼륨 다운 15초로 강제 종료)",
            "USB 케이블로 이 컴퓨터와 연결합니다. (S20 이후 모델은 케이블 연결이 필수)",
            "볼륨 업 버튼 + 측면(전원) 버튼을 동시에 길게 누릅니다.",
            "SAMSUNG 로고가 나타나면 두 버튼을 떼면 Android Recovery 메뉴로 진입합니다.",
        ],
        "note": "일부 모델은 케이블을 연결하지 않으면 복구 모드가 열리지 않습니다.",
    },
    "samsung_old": {
        "title": "삼성 구형 모델 (홈/빅스비 버튼)",
        "models": "Galaxy S8~S10, Note8~10, A시리즈 구형 등",
        "steps": [
            "기기 전원을 끕니다.",
            "볼륨 업 + 빅스비 + 전원 버튼을 동시에 길게 누릅니다. (홈 버튼 모델은 볼륨 업 + 홈 + 전원)",
            "SAMSUNG 로고가 나타나면 전원 버튼만 떼고, 나머지는 복구 모드가 뜰 때까지 유지합니다.",
        ],
        "note": "",
    },
    "google": {
        "title": "Google Pixel",
        "models": "Pixel 3 이후 전 모델",
        "steps": [
            "전원을 끈 상태에서 전원 + 볼륨 다운을 길게 눌러 Fastboot(Bootloader) 화면으로 진입합니다.",
            "볼륨 버튼으로 「Recovery mode」를 가리키고 전원 버튼으로 선택합니다.",
            "'No command'(쓰러진 안드로이드) 화면이 나오면, 전원 버튼을 길게 누른 상태에서 볼륨 업을 한 번 눌렀다 뗍니다.",
            "Android Recovery 메뉴가 열립니다.",
        ],
        "note": "",
    },
    "lg": {
        "title": "LG",
        "models": "LG Velvet, V/G 시리즈 등",
        "steps": [
            "기기 전원을 끕니다.",
            "전원 + 볼륨 다운을 동시에 길게 누릅니다.",
            "LG 로고가 나타나면 전원 버튼만 잠시 떼었다가 다시 누릅니다(볼륨 다운은 계속 유지).",
            "'Factory data reset' 화면이 나타나면 볼륨 버튼으로 Yes를 선택하고 전원 버튼으로 확정합니다.",
        ],
        "note": "LG는 별도 리커버리 메뉴 없이 초기화 확인 화면으로 바로 진입하는 모델이 많습니다.",
    },
    "xiaomi": {
        "title": "샤오미/홍미/POCO",
        "models": "Xiaomi, Redmi, POCO 전 모델",
        "steps": [
            "기기 전원을 끕니다.",
            "전원 + 볼륨 업을 동시에 길게 누릅니다.",
            "Mi 로고가 뜨면 전원 버튼만 떼고 볼륨 업은 유지합니다.",
            "Mi Recovery(중국어/영어)가 뜨면 볼륨 버튼으로 「Wipe Data」→ 전원 버튼 선택.",
        ],
        "note": "메뉴가 중국어로 뜨면 상단에서 English로 바꿀 수 있는 모델이 있습니다.",
    },
    "other": {
        "title": "기타 제조사 (모토로라/노키아/기타)",
        "models": "대부분의 안드로이드폰에 통하는 일반 조합",
        "steps": [
            "기기 전원을 끕니다.",
            "전원 + 볼륨 업(또는 볼륨 다운)을 동시에 길게 눌러 봅니다.",
            "복구 모드가 안 뜨면 전원 + 볼륨 업 + 볼륨 다운 3개 동시를 시도합니다.",
            "그래도 안 되면 제조사 지원 페이지에서 '기종명 + 복구 모드'를 검색하세요.",
        ],
        "note": "",
    },
}


def brand_key_from_model(model: str, brand: str = "") -> str:
    """모델/브랜드 문자열 → 가이드 키."""
    s = f"{brand} {model}".lower()
    if "sm-" in s or "samsung" in s or "galaxy" in s or s.startswith("sch"):
        return "samsung_new"     # 세대 판별은 UI에서 구형 탭도 함께 보여줌
    if "pixel" in s or "google" in s:
        return "google"
    if "lg" in s or s.startswith("lm-") or s.startswith("lg-"):
        return "lg"
    if "xiaomi" in s or "redmi" in s or "poco" in s or s.startswith("mi "):
        return "xiaomi"
    return "other"


def recovery_guide_for(brand_key: str) -> dict:
    key = brand_key if brand_key in RECOVERY_GUIDES else "other"
    g = dict(RECOVERY_GUIDES[key])
    g["key"] = key
    g["wipe_steps"] = WIPE_MENU_STEPS
    # 삼성이면 구형/신형을 함께 안내 (UI에서 others로 노출)
    if key == "samsung_new":
        g["others"] = [dict(RECOVERY_GUIDES["samsung_old"], key="samsung_old")]
    else:
        g["others"] = []
    return g


def all_brands() -> list:
    return [{"key": k, "title": v["title"]} for k, v in RECOVERY_GUIDES.items()]


# ---------------------------------------------------------------------------
# FRP (구글 계정 잠금) — 공식 경로
# ---------------------------------------------------------------------------

FRP_LINKS = {
    "google_recover": "https://accounts.google.com/signin/recovery?hl=ko",
    "google_frp_help": "https://support.google.com/accounts/answer/7682439?hl=ko",
    "samsung_service": "https://www.samsung.com/sec/support/service-centre/",
    "samsung_account": "https://account.samsung.com/",
}

FRP_BANNER = (
    "공장 초기화 보호(FRP)는 구글의 도난 방지 기능으로, 초기화된 기기에 원래 로그인돼 있던 "
    "구글 계정을 요구합니다. 이 프로그램은 계정 확인 없이 FRP를 우회하는 기능을 제공하지 않습니다 "
    "(도난 방지). 본인 소유 기기라면 아래 공식 경로로 해제할 수 있습니다."
)

FRP_PATHS = [
    {
        "id": "recover_account",
        "title": "① 본인 구글 계정 — 계정 복구 후 로그인",
        "summary": "내 계정인데 비밀번호를 모르는 경우",
        "steps": [
            "아래 링크에서 구글 계정을 복구합니다(휴대폰 번호 또는 보조 이메일로 본인 인증).",
            "비밀번호를 방금 변경했다면, 기기에 반영되기까지 24~72시간이 걸릴 수 있습니다. 잠금 화면에서 바로 안 될 때는 하루 기다린 뒤 다시 시도하세요.",
            "FRP 화면에서 복구한 구글 계정으로 로그인하면 기기가 열립니다.",
        ],
        "links": [
            {"label": "구글 계정 복구", "url": FRP_LINKS["google_recover"]},
            {"label": "FRP 공식 안내 (Google)", "url": FRP_LINKS["google_frp_help"]},
        ],
    },
    {
        "id": "previous_owner",
        "title": "② 중고로 샀다면 — 이전 소유자에게 계정 제거 요청",
        "summary": "FRP 화면에 낯선 계정 힌트가 보이는 경우",
        "steps": [
            "판매자에게 연락해 기기에 표시된 구글 계정으로 직접 로그인해 달라고 요청합니다.",
            "또는 이전 소유자가 자신의 구글 계정 '기기 관리'에서 해당 기기를 제거할 수 있습니다.",
            "연락이 안 되면 환불을 요청하세요 — 계정 없이는 합법적으로 풀 수 없습니다.",
        ],
        "links": [
            {"label": "구글 계정(기기 관리)", "url": "https://myaccount.google.com/device-activity"},
        ],
    },
    {
        "id": "samsung_service",
        "title": "③ 삼성 기기 — 삼성전자 서비스센터 (구매 증빙 지참)",
        "summary": "구매 영수증/개통 증빙이 있는 본인 기기",
        "steps": [
            "구매 영수증(모델명·일련번호 확인 가능한 증빙)과 신분증을 지참합니다.",
            "삼성전자 서비스센터를 방문해 'FRP 잠금 해제'를 요청하면 소유 확인 후 해제해 줍니다.",
            "가까운 서비스센터는 아래 링크에서 조회하세요.",
        ],
        "links": [
            {"label": "삼성 서비스센터 찾기", "url": FRP_LINKS["samsung_service"]},
        ],
    },
    {
        "id": "maker_carrier",
        "title": "④ 기타 제조사/통신사 지원",
        "summary": "삼성 외 기기는 제조사 고객센터나 개통 통신사에 문의",
        "steps": [
            "제조사 고객센터(샤오미/모토로라 등)에 구매 증빙을 제시하고 잠금 해제를 요청합니다.",
            "통신사 개통폰이라면 대리점/고객센터(114)에서 소유 확인 절차를 안내받을 수 있습니다.",
        ],
        "links": [
            {"label": "Google 기기 지원", "url": "https://support.google.com/?hl=ko"},
        ],
    },
]

ERASE_WARNINGS_ANDROID = [
    "이 과정은 기기 내의 모든 데이터(사진·연락처·앱)를 삭제합니다. 되돌릴 수 없습니다.",
    "초기화 후 구글 계정 잠금(FRP)이 걸리면, 기기에 로그인돼 있던 구글 계정이 필요합니다. (초기화로 FRP가 사라지지 않습니다)",
    "부트로더가 잠긴 기기는 fastboot 초기화가 거절될 수 있습니다. 이 경우 복구 모드 버튼 조합 방식을 사용하세요.",
    "반드시 본인 소유 기기에만 사용하세요.",
]
