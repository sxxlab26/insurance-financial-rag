#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""用本机 Edge 无头模式等待页面渲染完成后截图。

依赖：streamlit 安装时已带入 websockets；不需额外浏览器驱动。
用法：python scripts/capture_qa_screenshot.py
"""

import base64
import json
import subprocess
import time
import urllib.request
from pathlib import Path
from urllib.parse import quote

from websockets.sync.client import connect

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "qa_test_artifacts" / "qa_page_screenshot.png"
PROFILE = ROOT / "reports" / "qa_test_artifacts" / "edge_cdp_profile"
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
PORT = 9224
QUESTION = "中国太保2025年中期报告的保险服务收入是多少？"
URL = "http://127.0.0.1:8501/?q=" + quote(QUESTION) + "&auto=1"

WAIT_JS = """
new Promise(function(resolve) {
  var t0 = Date.now();
  var timer = setInterval(function() {
    var txt = document.body ? (document.body.innerText || '') : '';
    var frames = document.querySelectorAll('[data-testid="stDataFrame"]').length;
    if (txt.indexOf('来源引用') >= 0 && txt.indexOf('检索结果') >= 0 && txt.indexOf('答案') >= 0 && frames >= 3) {
      window.scrollTo(0, document.body.scrollHeight);
      var main = document.querySelector('.stMain');
      if (main) { main.scrollTop = main.scrollHeight; }
      clearInterval(timer); resolve('ready frames=' + frames);
    } else if (Date.now() - t0 > 120000) {
      clearInterval(timer); resolve('timeout');
    }
  }, 500);
})
"""


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        [
            str(EDGE), "--headless=new", "--disable-gpu", "--no-first-run",
            "--no-default-browser-check", "--hide-scrollbars",
            f"--remote-debugging-port={PORT}", f"--user-data-dir={PROFILE}",
            "--window-size=1600,4200", URL,
        ],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        targets = None
        for _ in range(120):
            try:
                targets = json.loads(urllib.request.urlopen(
                    f"http://127.0.0.1:{PORT}/json/list", timeout=1).read())
                if any(t.get("type") == "page" for t in targets):
                    break
            except Exception:
                time.sleep(0.25)
        if not targets:
            raise RuntimeError("无法连接 Edge 调试端口")
        target = next(t for t in targets if t.get("type") == "page")
        with connect(target["webSocketDebuggerUrl"], max_size=None, open_timeout=15) as ws:
            counter = [0]

            def call(method, params=None):
                counter[0] += 1
                mid = counter[0]
                ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
                while True:
                    msg = json.loads(ws.recv())
                    if msg.get("id") == mid:
                        return msg

            state = call("Runtime.evaluate", {
                "expression": WAIT_JS, "awaitPromise": True, "returnByValue": True,
            })
            value = state.get("result", {}).get("result", {}).get("value")
            print("页面状态:", value)
            shot = call("Page.captureScreenshot", {
                "format": "png", "captureBeyondViewport": True,
            })
            data = shot.get("result", {}).get("data")
            if not data:
                raise RuntimeError("截图失败: " + json.dumps(shot, ensure_ascii=False)[:300])
            OUT.write_bytes(base64.b64decode(data))
            print("截图已保存:", OUT, OUT.stat().st_size, "bytes")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()


if __name__ == "__main__":
    main()
