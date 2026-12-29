# Third-Party Notices

GeminiClearFrame executes external, unmodified release binaries as isolated subprocesses for visible corner watermark removal and does not claim those underlying algorithms as original work.

---

## 1. Image & Video Watermark Processing Binaries

- **Components:** `GeminiWatermarkTool` (v0.3.2) and `GeminiWatermarkTool-Video` (v0.6.5-demo)
- **Original Repository URLs:**
  - `https://github.com/allenk/GeminiWatermarkTool`
  - `https://github.com/allenk/VeoWatermarkRemover`
- **Original Copyright:** `Copyright (c) 2024 AllenK (Kwyshell)`
- **License:** MIT License

```text
MIT License

Copyright (c) 2024 AllenK (Kwyshell)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

---

## 2. Bundled & Runtime Libraries

- **FastAPI** — MIT License (`Copyright (c) 2018 Sebastián Ramírez`)
- **Starlette** — BSD 3-Clause License (`Copyright © 2018, Encode OSS Ltd.`)
- **Uvicorn** — BSD 3-Clause License (`Copyright © 2017-present, Encode OSS Ltd.`)
- **Pydantic** — MIT License (`Copyright (c) 2017 to present Pydantic Services Inc. and individual contributors.`)
- **python-multipart** — Apache License 2.0 (`Copyright Andrew Dunham`)
- **HTTPX** — BSD 3-Clause License (`Copyright © 2019, Encode OSS Ltd.`)
- **Upstream engine runtime dependencies** (inside downloaded release executables): NCNN (BSD 3-Clause), OpenCV (Apache 2.0), FFmpeg libraries (`libavcodec`/`libavformat`, LGPL/GPL as compiled in upstream release artifacts).
