# MediaLens Privacy & Provenance Policy

> *Understand Your Media. Protect Your Privacy. Preserve Its Provenance.*

---

## 1. Local-First Processing Guarantee

- MediaLens processes uploaded images and videos **100% locally** on your machine or local Docker container.
- Uploaded files are **never sent to external cloud APIs or third-party AI detectors**.
- Backend HTTP binds to `127.0.0.1` (`localhost`) by default with CORS restricted to localhost origins.

---

## 2. Non-Negotiable Provenance Preservation

MediaLens **never** removes, edits, conceals, or invalidates:

- **C2PA Content Credentials** (`HTTP 409 Conflict` is returned if cleanup is requested on a C2PA-signed file).
- **IPTC `DigitalSourceType`** (`trainedAlgorithmicMedia`, `compositeWithTrainedAlgorithmicMedia`, etc.).
- **AI-related XMP / EXIF / video container tags** (`Software`, `Description`, `Prompt`, `Model`, etc.).
- **Generator parameters in PNG text chunks** (Stable Diffusion, ComfyUI, NovelAI, Draw Things).
- **Visible AI watermarks** (Gemini / Veo corner detection is strictly read-only on extracted/cropped buffers; original pixels are never altered).
- **Invisible watermarks** such as Google SynthID (MediaLens neither detects nor removes SynthID).

---

## 3. Original File Protection

- Uploaded originals live in `data/uploads/<uuid>` and are opened read-only during inspection.
- Privacy cleanup copies the original to `data/outputs/<uuid>` before removing allowlisted tags with ExifTool.
- Original SHA-256 hashes and inspection records remain intact.
- If post-cleanup verification detects any change to AI provenance evidence or incomplete removal of requested tags, the output file is deleted immediately and never made downloadable.

---

## 4. Honest Detection Reporting

- MediaLens **never** labels a file as `"Real"`, `"Human-made"`, or `"Definitely not AI-generated"`.
- Files without detected indicators display:
  > *"No AI markers found. This does not prove the file is not AI-generated."*
- Visual watermark confidence scores reflect template correlation in corner regions only — never a probability that an entire image or video was AI-generated.

---

## 5. Data Retention & History Deletion

- Uploaded media, cleaned outputs, and extracted timeline frames automatically expire after **24 hours** (`PROVLOG_RETENTION_HOURS=24`, evaluated on inspection requests).
- On the **History** page, deleting a record keeps stored media files intact by default unless the user explicitly checks *"Also delete stored media & output files from disk"*.
