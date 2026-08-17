#!/usr/bin/env python3
"""iRescue 실행 엔트리포인트.

사용법:
    python run.py                 # 실제 기기 모드 (iPhone 연결)
    python run.py --demo          # 데모 모드 (기기 없이 체험)
    python run.py --port 8080     # 포트 변경

실제 기기 조작(복구 모드 감지·초기화 복원)에는 pymobiledevice3가 필요합니다:
    pip install -r requirements.txt
"""
import argparse
import sys


def main():
    if sys.version_info < (3, 9):
        print("Python 3.9 이상이 필요합니다.")
        sys.exit(1)

    ap = argparse.ArgumentParser(description="iRescue — 아이폰 잠금 해제 / 복원 도구")
    ap.add_argument("--demo", action="store_true", help="기기 없이 기능을 시연하는 데모 모드")
    ap.add_argument("--host", default="0.0.0.0", help="바인딩 주소 (기본 0.0.0.0)")
    ap.add_argument("--port", type=int, default=9500, help="포트 (기본 9500)")
    ap.add_argument("--no-browser", action="store_true", help="브라우저 자동 열기 끄기")
    args = ap.parse_args()

    # 선택적 데스크톱 창 (pywebview 설치 시 네이티브 앱처럼 표시)
    use_webview = False
    if not args.demo:
        try:
            import importlib  # noqa: F401
            use_webview = importlib.util.find_spec("webview") is not None
        except Exception:
            use_webview = False

    from rescue.server import run
    if use_webview:
        import threading
        import webview  # type: ignore
        threading.Thread(target=run, kwargs=dict(
            host=args.host, port=args.port,
            mode="real", open_browser=False), daemon=True).start()
        webview.create_window("iRescue — 아이폰 잠금 해제·복원 도구",
                              f"http://127.0.0.1:{args.port}", width=1100, height=800)
        webview.start()
    else:
        run(host=args.host, port=args.port,
            mode="demo" if args.demo else "real",
            open_browser=not args.no_browser)


if __name__ == "__main__":
    main()
