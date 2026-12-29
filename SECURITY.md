# Security Policy

## Supported Versions

Security updates are provided for the latest release on the `main` branch of **GeminiClearFrame**.

| Version | Supported |
| --- | --- |
| `0.1.x` (`main`) | Yes |

## Reporting a Vulnerability

Please **do not** report security vulnerabilities through public GitHub issues.

Instead, report them privately using GitHub's **Private Vulnerability Reporting** in the repository's **Security** tab:

- [Report a vulnerability privately](https://github.com/shareefmx/GeminiClearFrame/security/advisories/new)

Please include as much of the following as possible:

- A clear description of the vulnerability and potential impact
- Steps to reproduce or a minimal proof-of-concept
- Affected component(s) (for example: local server host/origin checks, upload validation, engine SHA-256 verification, or subprocess handling)
- Any suggested fix or mitigation

You can expect an initial response acknowledging receipt within **72 hours**, followed by an assessment and coordinated fix timeline if the issue is confirmed.

## Security Model Notes

- GeminiClearFrame binds strictly to `127.0.0.1` and enforces localhost `Host`, `Origin`, and `Referer` validation.
- Processing engine archives in `engines.json` are verified against pinned SHA-256 checksums and extracted with Zip-Slip path checks before execution.
- Subprocesses are invoked with `shell=False` and validated arguments only.
