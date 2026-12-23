# Security

- The app's window talks to a small server that listens only on `127.0.0.1`. Other computers can't reach it, and other websites can't press its buttons.
- The llama.cpp downloads are compared with fixed SHA-256 checksums. A different file is deleted.
- Use models only from sources you trust. A model file is read by llama.cpp, and a damaged or malicious file could cause problems.

**Found a weakness?** Please use "Report a vulnerability" in this repository's Security tab, not a public issue.
