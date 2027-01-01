# Handoff

Branch at integration: `research/native-runtime`. Starting commit: `98892c15eec9dfaa24ef87cd8611770d14b6835a`.

Offline analysis is isolated from the native launcher and research commands. Confirm current HEAD and working tree before resuming. The Python adapter was checked with the tracked parallel report. Windows end-to-end verification remains open.

Next check: follow [the offline example](PROJECT_MAP.md) and confirm 3869.1 concurrent NPU requests/s on the archived sample. Then run the original nb.cmd help command to check dispatch. Keep machine-specific logs outside this handoff.
