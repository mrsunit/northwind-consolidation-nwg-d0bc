# One-Page Reflection (`NWG-D0BC`)

## What I Would Build Differently With 3 Months Instead of 12 Hours
With three months instead of twelve hours, I would build a full multi-entity ledger ingestion and reconciliation service with automated schema validation, configurable COA/FX rule engines, subledger-to-GL tie-out workflows, acquisition goodwill/NCI sub-schedules, and automated regression test suites covering edge cases and currency conventions.

## Where Scaling Breaks Down
Scaling breaks down when flat CSV/JSON files and in-memory lookups hit larger transaction volumes, frequent FX rate histories, multi-step intercompany netting across dozens of entities, and concurrent close cycles. Without database indexing, idempotent batch runs, and strict role-based approval trails, manual exception review becomes a bottleneck.

## What Was Underestimated in This Problem
What is easiest to underestimate in financial consolidation is subtle data ambiguity and adversarial/anomalous inputs: date/fiscal-year mismatches (such as India's FY vs. mid-year acquisition window), unmapped accounts or missing closing rates (like GBP/SGD closing), subledger variances, and prompt-injection text hidden inside descriptive fields. Treating missing inputs honestly (`null` rather than guessing) and preserving exact source lineage takes extra care compared to happy-path arithmetic.