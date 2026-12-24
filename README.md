# 纸间编辑室

随便做着玩的，用作纪念。把选题、写稿和排小红书卡片放进了一个本地工作台，顺手加了公众号预览。

## 跑一下

用 Python 3.12、uv 和 Node.js 22.12+。Linux 上如需渲染图片，先装好 Noto CJK 中文字体。

```bash
uv sync --locked --python 3.12
source .venv/bin/activate
PLAYWRIGHT_BROWSERS_PATH=0 playwright install --only-shell chromium
pipeline init
npm ci --prefix frontend
npm run build --prefix frontend
pipeline serve
```

打开 [本地工作台](http://127.0.0.1:8000)。想直接看一版样稿，可以跑 `pipeline run --dry-run --mock-llm`。

模型、邮件、浏览器扩展和定时任务的设置都在[使用说明](docs/guide.md)。
