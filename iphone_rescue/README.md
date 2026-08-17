# iRescue — 아이폰 잠금 해제 / 복원 도구

![logo](web/logo.png)

**4uKey 스타일의 작동하는 프로그램** — 소개 페이지가 아니라, 내 PC에서 실행해서 내 iPhone에 직접 연결해 씁니다.
오픈소스 엔진 [pymobiledevice3](https://github.com/doronz88/pymobiledevice3) 기반, 한국어 웹 UI.

| 기능 | 지원 | 방식 |
|---|---|---|
| 비밀번호 분실 / "iPhone을 사용할 수 없음" | ✅ | 복구 모드 진입 안내(기종별 버튼 조합) → 최신 iOS로 **공장 초기화 복원** (Apple 공식 절차 자동화) |
| Face ID 인식 불가/재설정 | ✅ | 동일——초기화 후 Face ID를 새로 등록 |
| 나의 찾기 끄기 | ✅ (공식 경로) | 기기에서 끄기 / Apple ID 암호 재설정(iforgot) / iCloud.com에서 기기 제거 / Apple 지원(영수증) — 4단계 마법사 내장 |
| 활성화 잠금 상태 확인 | ✅ | 복원 후 활성화 상태(활성화 잠금 여부) 표시 |
| 복구 모드 진입/종료, 재시동 | ✅ | 소프트웨어 명령(페어링된 기기) + 버튼 조합 가이드(잠긴 기기) |
| 펌웨어(IPSW) 자동 선택·다운로드 | ✅ | ipsw.me API로 현재 서명 중인 최신 iOS만 표시 |

> **정책 고지:** Apple ID 확인 없이 ‘나의 찾기’를 강제로 끄거나 활성화 잠금(Activation Lock)을
> **우회하는 기능은 제공하지 않습니다** — 도난 기기 양산 방지를 위한 의도적 설계입니다.
> 본인 소유 기기는 내장된 공식 경로(암호 재설정 → 끄기 / iCloud 제거 / 영수증 지참 Apple 지원)로 해결됩니다.
> 초기화 시 **모든 데이터가 삭제**되며, ‘나의 찾기’가 켜져 있었다면 복원 후에도 원래 Apple ID가 필요합니다.

## 실행 방법

### 1) 데모 모드 (기기 없이 체험, 표준 라이브러리만 필요)

```bash
cd iphone_rescue
python3 run.py --demo
# 브라우저에서 http://127.0.0.1:9500 자동 오픈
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
- **Windows**: Microsoft Store의 **Apple Devices** 앱(또는 iTunes) 설치 → USB 드라이버 제공
- **macOS**: 추가 설치 불필요 (usbmuxd 내장)
- **Linux**: `sudo apt install usbmuxd` 후 실행 중이어야 함

### 사용 순서 (암호 분실 iPhone 초기화)

1. **장치 상태** 탭: 케이블로 연결 → 모델 자동 인식
2. **잠금 해제** 탭: 경고문 동의 → ① 기종에 맞는 **복구 모드 버튼 조합** 가이드를 보고 진입(프로그램이 자동 감지)
3. ② 최신 펌웨어 선택 → 다운로드 (수 GB, 시간 소요)
4. ③ **초기화 복원 시작** → 로그 창에서 진행 상황 확인
5. 완료 후 iPhone이 "안녕하세요" 화면으로 부팅. '나의 찾기'가 켜져 있었다면 Apple ID 입력(=활성화 잠금)

## 테스트

```bash
cd iphone_rescue
python3 -m unittest discover -s tests -v
```

## 프로젝트 구조

```
iphone_rescue/
├── run.py                 # 실행 엔트리포인트 (--demo 옵션)
├── requirements.txt
├── rescue/
│   ├── server.py          # 내장 HTTP 서버 (stdlib), JSON API
│   ├── real_backend.py    # 실제 기기 제어 (pymobiledevice3 래핑)
│   ├── demo_backend.py    # 데모 모드 (가상 iPhone 13)
│   ├── jobs.py            # 다운로드/복원 백그라운드 작업
│   ├── ipsw_api.py        # ipsw.me 서명 펌웨어 조회
│   └── guides.py          # 기종별 복구 버튼 가이드·FMiP 공식 절차(한국어)
├── web/                   # 한국어 UI (HTML/CSS/JS, 의존성 無)
└── tests/                 # 단위+통합 테스트
```

## 자주 묻는 질문

**Q. 초기화하면 ‘나의 찾기(활성화 잠금)’도 사라지나요?**
A. 아니요, 남습니다. 활성화 잠금은 Apple 서버에 연결된 계정 보호라서 초기화로 지워지지 않습니다. 복원 후 원래 Apple ID로 로그인하거나, iCloud.com에서 기기를 계정에서 제거하세요 (암호를 잊었다면 iforgot에서 재설정 후 가능). 이 프로그램의 **나의 찾기 탭**에 단계별 안내가 있습니다.

**Q. 데이터를 지우지 않고 암호만 풀 수 있나요?**
A. Apple의 보안 구조상 불가능합니다(그렇게 주장하는 도구는 사기이거나 특정 구형 iOS 취약점 이용). Apple 공식 절차도 초기화입니다. 백업이 있었다면 초기화 후 복원하세요.

**Q. Face ID가 안 먹혀요.**
A. Face ID 모듈 하드웨어 문제가 아니라면, 잠금 해제(초기화) 후 새로 등록하면 됩니다. 하드웨어 문제면 Apple 지원 대상입니다.
