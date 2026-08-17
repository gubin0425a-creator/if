# iRescue — 폰 잠금 해제 / 복원 도구 (iPhone + Android)

![logo](web/logo.png)

**4uKey 스타일의 작동하는 프로그램** — 소개 페이지가 아니라, 내 PC에서 실행해서 내 폰에 직접 연결해 씁니다.
한국어 웹 UI, 오픈소스 엔진 [pymobiledevice3](https://github.com/doronz88/pymobiledevice3)(iOS) + 공식 platform-tools adb/fastboot(Android) 기반.

| 기능 | iPhone | Android | 방식 |
|---|---|---|---|
| 비밀번호/PIN/패턴 분실, "사용할 수 없음" 화면 | ✅ | ✅ | 복구 모드 진입(기종별 버튼 조합 자동 안내) → 공장 초기화 (iPhone: 최신 iOS 복원 자동화 / Android: Recovery 메뉴 또는 `fastboot -w` 실행) |
| Face ID / 지문 인식 불가 | ✅ | ✅ | 동일 — 초기화 후 새로 등록 |
| 계정 잠금 해제 | ✅ 나의 찾기 (공식 경로) | ✅ FRP 구글 잠금 (공식 경로) | 암호 재설정(iforgot / 구글 계정 복구) → 클라우드에서 기기 제거 → 영수증 지참 공식 서비스, 4단계 마법사 내장 |
| 활성화 잠금 / FRP 상태 표시 | ✅ | ✅(데모) | 복원 후에도 계정 잠금이 남는다는 점까지 명확히 안내 |
| 복구 모드 진입/종료, 재시동, Fastboot 전환 | ✅ | ✅ | 소프트웨어 명령(페어링/디버깅 허용 기기) |
| 펌웨어 자동 선택·다운로드 | ✅ (ipsw.me) | 해당 없음 | 서명 중인 최신 iOS만 표시 |

> **정책 고지:** Apple ID / 구글 계정 확인 없이 나의 찾기·활성화 잠금·FRP를 **우회하는 기능은 제공하지 않습니다**
> — 도난 기기 양산 방지를 위한 의도적 설계입니다. 본인 소유 기기는 내장된 공식 경로로 해제됩니다.
> 초기화 시 **모든 데이터가 삭제**되며, 계정 잠금은 초기화 후에도 남습니다.

## 실행 방법

### 1) 데모 모드 (기기 없이 체험, 표준 라이브러리만 필요)

```bash
cd iphone_rescue
python3 run.py --demo
# 브라우저에서 http://127.0.0.1:9500 자동 오픈 — 가상 iPhone 13 + Galaxy S23 으로 전 과정 시연
```

### 2) 실제 기기 모드

**공통 준비**
```bash
cd iphone_rescue
python3 -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

**OS별 추가 준비물**
- **Windows**: iPhone용 → Microsoft Store **Apple Devices** 앱(또는 iTunes). Android용 → [platform-tools](https://developer.android.com/tools/releases/platform-tools) 다운로드 후 PATH 등록 + 폰에서 개발자 옵션 > USB 디버깅 켜기
- **macOS**: iPhone은 추가 설치 불필요. Android는 `brew install android-platform-tools`
- **Linux**: `sudo apt install usbmuxd android-tools-adb android-tools-fastboot`

### 사용 순서

**iPhone 암호 분실 (잠금 해제 탭)**
1. 경고문 동의 → 기종에 맞는 **복구 모드 버튼 조합** 가이드 확인(프로그램이 자동 감지)
2. 최신 iOS 펌웨어 다운로드 → **초기화 복원 시작** (로그 실시간 표시)
3. 완료 후 초기 설정 화면으로 부팅. '나의 찾기'가 켜져 있었다면 Apple ID 입력(활성화 잠금)

**Android 암호 분실 (잠금 해제 탭 → Android)**
1. 기종 선택 → **복구 모드 버튼 조합** 가이드(삼성 신/구형, Pixel, LG, 샤오미 구분) 따라 진입
2. 메뉴에서 **Wipe data/factory reset** (또는 Fastboot 모드면 버튼 하나로 `fastboot -w` 실행)
3. 완료 후 구글 계정 잠금(FRP) 화면이 뜨면 원래 구글 계정 로그인 — 모륨 → 계정 잠금 해제 탭

## 테스트

```bash
cd iphone_rescue
python3 -m unittest discover -s tests -v     # 31개 테스트
```

## 프로젝트 구조

```
iphone_rescue/
├── run.py                    # 실행 엔트리포인트 (--demo 옵션)
├── requirements.txt
├── rescue/
│   ├── server.py             # 내장 HTTP 서버 (stdlib), JSON API
│   ├── real_backend.py       # iPhone 제어 (pymobiledevice3 래핑)
│   ├── android_backend.py    # Android 제어 (adb/fastboot/USB 탐지)
│   ├── demo_backend.py       # 데모 iPhone 13
│   │   └ (DemoAndroidBackend: 데모 Galaxy S23 — android_backend.py 안)
│   ├── jobs.py               # 다운로드/복원/명령 실행 백그라운드 작업
│   ├── ipsw_api.py           # ipsw.me 서명 펌웨어 조회
│   ├── guides.py             # iPhone 복구 버튼 가이드·나의 찾기 공식 절차
│   └── android_guides.py     # Android 복구 버튼 가이드(브랜드별)·FRP 공식 절차
├── web/                      # 한국어 UI (HTML/CSS/JS, 의존성 無)
└── tests/                    # 단위+통합 테스트
```

## 자주 묻는 질문

**Q. 초기화하면 계정 잠금(활성화 잠금/FRP)도 사라지나요?**
A. 아니요, 남습니다. 계정 잠금은 Apple/Google 서버에 연결된 보호라서 초기화로 지워지지 않습니다. 복원 후 원래 계정으로 로그인하거나, 클라우드에서 기기 제거, 또는 계정 복구 후 로그인하세요 (계정 잠금 해제 탭에 단계별 안내).

**Q. 데이터를 지우지 않고 암호만 풀 수 있나요?**
A. 현대 iOS/Android 보안 구조상 불가능합니다(그렇게 주장하는 도구는 사기거나 특정 구형 취약점 이용). Apple/Google 공식 절차도 초기화입니다. 백업이 있었다면 초기화 후 복원하세요.

**Q. Android는 폰이 잠겨 있어 USB 디버깅을 못 켜요.**
A. 그게 정상입니다. 그래서 잠긴 기기는 **복구 모드 버튼 조합**(프로그램이 기종별 안내)으로 진입해 초기화합니다. ADB는 평상시 관리(재시동·복구 모드 전환 등)용입니다.
