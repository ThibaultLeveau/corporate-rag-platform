# Importing 100 files while chat remains available

## Reproduce on a test host

After `make install`, run `make measure-imports` with Docker Compose, free local ports 55484 and 18521, and cgroup v2 counters available in the containers. Wait for test volume removal between runs. The command starts a clean stack, creates two synthetic organizations and exercises HTTP over loopback. It never uses an installed account. Keep this workload off production services.

Three runs on December 13, 2026 on an Apple M5 Pro Mac with 64 GiB, arm64 Docker, 4 virtual CPUs and 8,308,359,168 bytes of memory available to the VM. One worker, PostgreSQL with pgvector, real extractors, French Tesseract with threshold 60 and deterministic models. Remote generation and embeddings, an HTTPS relay and WAN transfer are excluded.

## Results

Each batch holds 52,947,409 bytes across 15 extensions. The 52,920,883-byte PDF contains a 4,200 × 4,200 RGB image and text. Other files include a PNG, slides, spreadsheets, messages and small structured texts. All three transfers resumed after sign-out at 18 MiB. Each sent exactly 150 parts, with at most three concurrent requests. The server verified checksums before confirmation. No document was visible before that step. The two files named “Notice” required an independent copy. All three batches published 100 distinct documents with no duplicates when replaying operations 1 and 100. The downloaded PDF matched the initial SHA-256.

| Run | Staging (s) | Confirmation (s) | Total through publication (s) | Files/min | Answer p50 / p95 (ms) | Peak API / worker / database memory (MiB) | API / worker / database CPU (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 2.239 | 1.367 | 59.805 | 100.33 | 14.9 / 19.3 | 179.4 / 181.3 / 135.4 | 6.86 / 58.06 / 3.18 |
| 2 | 2.455 | 1.131 | 60.807 | 98.67 | 13.6 / 20.6 | 176.4 / 181.1 / 137.4 | 7.20 / 58.80 / 3.28 |
| 3 | 2.192 | 1.211 | 59.589 | 100.69 | 13.8 / 21.5 | 176.6 / 181.3 / 136.3 | 6.83 / 57.97 / 3.21 |

Elapsed time includes manifest, staging, confirmation and waiting for the last job with 500 ms polling. It excludes file preparation and final download verification. The `memory.peak` and `usage_usec` CPU counters cover the lifetime of each container. Peaks may occur at different times. The client and host VM are excluded. The other organization asked 15 questions per run at least 4.2 s apart. All 45 answers stated 27 minutes and every opened citation belonged to the expected document. With these small samples the nearest-rank p95 is the maximum. Latency excludes opening the citation.

## Choose limits

Three concurrent requests with 1 MiB parts are enough to keep the worker busy on this host. Worker computation dominates transfer time. Keep one worker for this profile. The test raises the file limit to 64 MiB in the importing organization only. Retain the initial 8 MiB limit for existing installations, 250 files, 256 MiB per batch and 5,120 MiB of storage per organization. Files other than PDFs and images and the legacy path remain capped at 8 MiB.

These runs do not establish maximum capacity, VPS performance or throughput for a full batch of heavy scans. Before raising limits, repeat on a test host comparable to the VPS, then with representative documents and authorized models. Check memory, CPU, private volume headroom, queue length, chat latency and relay errors. Reserve space for the system, models and backups. Reduce limits if the queue fails to drain or latency exceeds your target.
