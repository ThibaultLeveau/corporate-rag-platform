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

## New measurements after processing changes

On 14 December 2026, three more runs used the same Mac, corpus, Docker configuration and deterministic models. Readers, access checks and scheduling have changed. The command now checks advertised limits before uploading and compares the JSON and CSV reports. All 100 paths retained their document and version 1 after replay. Each run resumed at 18 MiB, sent 150 parts in total and ended with 100 publications and zero staged bytes.

| Run | Upload (s) | Confirmation (s) | Total publication time (s) | Files/min | Work per file p50 / p95 (ms) | Questions | Answer p50 / p95 (ms) | Peak API / worker / database memory (MiB) | API / worker / database CPU (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 2.870 | 0.943 | 26.337 | 227.81 | 261.5 / 345 | 7 | 22.8 / 75.2 | 191.3 / 300.6 / 177.4 | 7.52 / 26.52 / 6.55 |
| 5 | 2.400 | 0.859 | 22.051 | 272.10 | 220.0 / 282 | 6 | 18.8 / 21.4 | 195.6 / 300.4 / 162.3 | 7.10 / 24.00 / 6.43 |
| 6 | 2.486 | 1.108 | 24.492 | 244.98 | 256.5 / 326 | 6 | 23.1 / 26.3 | 188.9 / 300.5 / 177.5 | 7.40 / 27.10 / 6.97 |

Per-file durations sum the measured stages in the report, excluding queue time. Median batch throughput rose from 100.33 to 244.98 files/min and median total time fell from 59.805 to 24.492 s. Peak worker memory rose from 181.3 to 300.6 MiB. Container counters in this series include the extended final checks with a pause to respect the download rate limit. Publication and chat timings exclude these checks. Other isolated tests were running on the host. The two series cannot attribute the difference to a specific change.

All 19 answers in the other organization gave 27 minutes with their own source. The 75.2 ms p95 was the slowest of the first run’s seven answers. After publication the test streamed and checked all 300 originals by SHA-256 and reopened the citation for the first nonempty passage of the correct version in each of the 300 documents. All 300 requests for those citations and six requests for reports from the other organization returned 404. Checking the first passage does not measure fidelity across every page. Use the annotated corpora for each family to assess that.

## Choose limits

Three concurrent requests with 1 MiB parts are enough to keep the worker busy on this host. Worker computation dominates transfer time. Keep one worker for this profile. The test raises the file limit to 64 MiB in the importing organization only. Retain the initial 8 MiB limit for existing installations, 250 files, 256 MiB per batch and 5,120 MiB of storage per organization. Files other than PDFs and images and the legacy path remain capped at 8 MiB.

These runs do not establish maximum capacity, VPS performance or throughput for a full batch of heavy scans. Before raising limits, repeat on a test host comparable to the VPS, then with representative documents and authorized models. Check memory, CPU, private volume headroom, queue length, chat latency and relay errors. Reserve space for the system, models and backups. Reduce limits if the queue fails to drain or latency exceeds your target.
