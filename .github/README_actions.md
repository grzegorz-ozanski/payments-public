# ⚙️ GitHub Actions – CI Workflows & Utilities

This folder contains CI/CD configuration and custom scripts used to verify the correctness and reliability of the automation logic.

## 🧪 Workflows

- `workflows/run-linux.yml` — Main CI pipeline for Linux
- `workflows/run-windows.yml` — Main CI pipeline for Windows

Both verify cross-platform compatibility and ensure headless browser automation works reliably on different OSes.

## 🛠️ Scripts

Located in `scripts/`, these PowerShell scripts are used in the CI process:

- `compare-output.ps1` — Compares output with reference data and uses `Get-PaymentNotices` to summarize changes for the scheduled BROKEN email
- `compare-status.ps1` — Detects if job status has changed (e.g., FAILED → PASSED)
- `mask-env-secrets.ps1` — Hides sensitive data from logs

The BROKEN email lists each reason once. A new entry or a change from zero to a
nonzero balance triggers a new payment notice. A change back to zero triggers a
cleared balance notice. Both compare against the reference file. Login failures
and incomplete results have separate notices. The messages omit provider names,
locations, amounts, dates and error text. Use the run link to investigate.

## 🔐 Reference Data

To avoid publishing sensitive payment amounts, reference test output is stored in a **private repository** and downloaded during CI using a GitHub token (`TESTDATA_PAT` secret).  
This token must grant `read` access to the private testdata repository.

Temporary files such as `test_output.txt` are created during workflow runs and compared against the reference snapshot.

## 📍 Status Tracking

- `status/last-status.txt` — Stores the result of the last run for status-change detection
