# Security and disclosure

Use GitHub private vulnerability reporting if available or contact the owner privately. Do not post tokens, customer files or reproducible secrets to public issues. Report the affected commit, role and minimum synthetic reproduction.

## Before deployment

Read [security controls](docs/security.md), restrict inbound ports and review the [deployment checklist](docs/deployment.md). Demo sessions are deliberately accessible without a password. Never put demo mode on the public Internet.

## Dependency review

The current Pillow release reported [GHSA-rr9w-vmjp-9cg9](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9) (CVE-2026-137940) during the runtime audit. The application opens PNG and JPEG using an explicit format allowlist and never evaluates ImageMath expressions or accepts TIFF. The CI audit makes a single named exception for this unreachable operation. Recheck on each update and remove the exception when a patched release is available. If file processing changes, reassess before shipping.
