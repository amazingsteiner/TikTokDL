# ZimPlug free-tier operating policy

User preference: operate within free allowances; do not intentionally incur charges.
Cloudflare R2 Standard is enabled. The bucket zimplug-media-review is private.
Monthly R2 free allowance (as of 2026-12-17): 10 GB-month Standard storage, 1,000,000 Class A operations, 10,000,000 Class B operations, free internet egress. These are account-wide allowances, not hard billing caps.
Internal targets: <=8 GB total stored, <=800,000 Class A and <=8,000,000 Class B per month. Before another import, check account-wide usage and storage. Pause if limits are approached. Never enable a paid product or upgrade without explicit authorization. Do not assume a billing guarantee.
Current selected archive ~2.08 GB. Store a single copy of each asset using deterministic keys; verify checksums. Do not upload reserve media. Review-only source media remains private until reuse is confirmed.
Workers: keep ingestion temporary and authenticated. Avoid per-object public Worker requests when practical; use client lazy loading, cached thumbnails and low-data playback for approved publication.
