"""기종별 복구 모드 진입 방법, '나의 찾기' 공식 절차, 법적 고지 등 콘텐츠 모음.

모든 텍스트는 한국어 UI에 그대로 노출된다.
"""
import re
from .config import LINKS

# ---------------------------------------------------------------------------
# 복구 모드(Recovery Mode) 진입 — 애플 공식 지원 문서(HT201263 등) 기준 절차
# ---------------------------------------------------------------------------

RECOVERY_KINDS = {
    # iPhone 8 / X 이후, iPhone SE(2·3세대) — 홈 버튼 없는 기종 + iPhone 8 계열
    "side": {
        "title": "측면 버튼 방식 (Face ID 기종 · iPhone 8/SE2 이후)",
        "models": "iPhone 8 · X · XS · 11 · 12 · 13 · 14 · 15 · 16 · SE(2·3세대)",
        "steps": [
            "iPhone을 케이블로 이 컴퓨터에 연결합니다. (케이블은 반드시 연결된 상태여야 합니다)",
            "볼륨 업 버튼을 눌렀다가 빠르게 뗍니다.",
            "볼륨 다운 버튼을 눌렀다가 빠르게 뗍니다.",
            "측면(전원) 버튼을 길게 누릅니다. Apple 로고가 나타나도 손을 떼지 마세요.",
            "화면에 「컴퓨터 아이콘 + 케이블」 그림(복구 모드)이 나타나면 버튼에서 손을 뗍니다.",
        ],
        "note": "암호를 입력해야 해서 다시 시작할 수 없는 상태에서도 이 버튼 조합으로 진입할 수 있습니다.",
    },
    # iPhone 7 / 7 Plus 전용
    "ip7": {
        "title": "iPhone 7 / 7 Plus 전용 방식",
        "models": "iPhone 7 · iPhone 7 Plus",
        "steps": [
            "iPhone을 케이블로 이 컴퓨터에 연결합니다.",
            "측면(전원) 버튼과 볼륨 다운 버튼을 동시에 길게 누릅니다.",
            "Apple 로고가 나타나도 계속 누르고 있습니다.",
            "복구 모드 화면(컴퓨터 아이콘 + 케이블)이 나타나면 두 버튼에서 손을 뗍니다.",
        ],
        "note": "iPhone 7은 홈 버튼이 감압식이라 복구 모드 조합이 다릅니다.",
    },
    # 홈 버튼 기종 (iPhone 6s / SE 1세대 이하)
    "home": {
        "title": "홈 버튼 방식 (iPhone 6s · SE 1세대 이하)",
        "models": "iPhone 6s · 6 · 5s · SE(1세대) 이하",
        "steps": [
            "iPhone을 케이블로 이 컴퓨터에 연결합니다.",
            "홈 버튼과 측면(또는 상단) 전원 버튼을 동시에 길게 누릅니다.",
            "Apple 로고가 나타나도 계속 누르고 있습니다.",
            "복구 모드 화면(컴퓨터 아이콘 + 케이블)이 나타나면 손을 뗍니다.",
        ],
        "note": "",
    },
}

_IPHONE_RE = re.compile(r"iPhone(\d+),(\d+)")


def classify_iphone(product_type: str) -> str:
    """ProductType(예: 'iPhone14,5' = iPhone 13) → 복구 진입 방식 키.

    - iPhone10,x 이상  = iPhone 8/X 이후 → 'side'
    - iPhone9,x        = iPhone 7/7+     → 'ip7'
    - 그 이하          = 홈 버튼 기종      → 'home'
    - 판별 불가(iPad 등) = 'side'를 기본으로 하되 UI에서 다른 방식도 함께 안내
    """
    m = _IPHONE_RE.match(product_type or "")
    if not m:
        return "side"
    major = int(m.group(1))
    if major >= 10:
        return "side"
    if major == 9:
        return "ip7"
    return "home"


def recovery_guide(product_type: str) -> dict:
    kind = classify_iphone(product_type)
    return {
        "product_type": product_type,
        "kind": kind,
        "guide": RECOVERY_KINDS[kind],
        "others": [v for k, v in RECOVERY_KINDS.items() if k != kind],
    }


# ---------------------------------------------------------------------------
# '나의 찾기' 끄기 — Apple 공식 경로 (본인 확인 필요)
# ---------------------------------------------------------------------------

FMIP_BANNER = (
    "'나의 찾기'는 도난·분실 방지용 Apple 계정 보호 기능입니다. "
    "이 프로그램은 Apple ID 확인 없이 강제로 끄거나 활성화 잠금(Activation Lock)을 "
    "우회하는 기능은 제공하지 않습니다. 본인 소유 기기라면 아래 공식 경로로 해제할 수 있습니다."
)

FMIP_PATHS = [
    {
        "id": "on_device",
        "title": "① 기기를 열 수 있는 경우 — 기기에서 직접 끄기",
        "summary": "화면 암호를 알고 있고 Apple ID 암호도 아는 경우",
        "steps": [
            "설정 앱을 열고 맨 위의 [내 이름(Apple 계정)]을 탭합니다.",
            "「나의 찾기」 → 「나의 iPhone 찾기」로 들어갑니다.",
            "「나의 iPhone 찾기」를 끕니다. 이때 Apple ID 암호를 입력하면 완료됩니다.",
        ],
        "links": [],
    },
    {
        "id": "reset_password",
        "title": "② Apple ID 암호를 잊은 경우 — 암호 재설정 후 끄기",
        "summary": "기기는 열 수 있지만 Apple ID 암호를 모르는 경우",
        "steps": [
            "아래 버튼으로 Apple의 공식 암호 재설정 페이지(iforgot.apple.com)를 엽니다.",
            "본인 인증(전화번호·신뢰 기기 등) 후 새 암호를 설정합니다.",
            "기기의 설정 > [내 이름] > 나의 찾기 에서 새 암호로 끕니다.",
            "신뢰할 수 있는 기기·번호가 모두 없다면 같은 페이지에서 '계정 복구'를 진행하세요(수일 소요될 수 있음).",
        ],
        "links": [
            {"label": "Apple ID 암호 재설정 (iforgot)", "url": LINKS["iforgot"]},
            {"label": "Apple 계정 관리", "url": LINKS["appleid"]},
        ],
    },
    {
        "id": "icloud_remove",
        "title": "③ 기기를 초기화했거나 기기가 없는 경우 — iCloud.com에서 제거",
        "summary": "이미 초기화해서 '활성화 잠금' 화면이 뜨거나, 기기가 손에 없는 경우",
        "steps": [
            "아래 버튼으로 iCloud.com의 「나의 찾기」에 Apple ID로 로그인합니다.",
            "상단 '모든 기기'에서 해당 iPhone을 선택합니다.",
            "「이 기기 지우기」 후 「계정에서 제거」를 선택하면 활성화 잠금이 해제됩니다.",
            "이후 기기를 켜고 Wi-Fi에 연결하면 정상적으로 활성화됩니다.",
        ],
        "links": [
            {"label": "iCloud.com 나의 찾기", "url": LINKS["icloud_find"]},
        ],
    },
    {
        "id": "apple_support",
        "title": "④ 중고 구매·계정 정보를 전혀 모르는 경우 — Apple 지원",
        "summary": "구매 영수증 등 소유 증빙이 있는 경우 Apple이 직접 해제",
        "steps": [
            "구매 영수증(일련번호/IMEI가 보이는 정식 영수증)을 준비합니다.",
            "Apple 지원 활성화 잠금 안내 페이지 또는 해제 요청 페이지에서 요청을 제출합니다.",
            "한국 Apple 지원(080-333-4000)으로도 상담할 수 있습니다.",
        ],
        "links": [
            {"label": "활성화 잠금 안내 (Apple 지원)", "url": LINKS["activation_lock_support"]},
            {"label": "활성화 잠금 해제 요청 (al-support)", "url": LINKS["activation_lock_request"]},
            {"label": "Apple 지원 (한국)", "url": LINKS["apple_support_kr"]},
        ],
    },
]

# ---------------------------------------------------------------------------
# 잠금 해제(초기화) 경고 문구
# ---------------------------------------------------------------------------

ERASE_WARNINGS = [
    "이 과정은 Apple 공식 '암호를 잊었을 때' 복원 절차와 동일하게 기기를 공장 초기화합니다.",
    "기기 안의 사진·연락처·앱 등 모든 데이터가 삭제되며 되돌릴 수 없습니다.",
    "초기화 후에도 '나의 찾기(활성화 잠금)'가 켜져 있었다면, 재활성화 때 원래 Apple ID 암호가 필요합니다. (초기화로 활성화 잠금이 사라지지 않습니다)",
    "반드시 본인 소유 기기에만 사용하세요. 타인 기기의 잠금 해제는 법적 책임이 따릅니다.",
]

LEGAL_NOTICE = (
    "본 프로그램은 오픈소스 라이브러리 pymobiledevice3 기반의 장치 관리 도구로, "
    "본인 소유 iPhone의 암호 분실 시 『공장 초기화를 통한 잠금 제거』와 복구 모드 진입/종료, "
    "기기 정보 확인을 지원합니다. Apple ID 확인 없이 나의 찾기·활성화 잠금을 우회하는 기능은 "
    "도난 기기 양산 방지를 위해 의도적으로 제공하지 않습니다. "
    "사용으로 인한 데이터 손실 및 모든 책임은 사용자 본인에게 있으며, "
    "타인의 기기에 대한 무단 접근은 관련 법령(정보통신망법 등)에 따라 처벌될 수 있습니다."
)
