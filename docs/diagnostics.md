# Diagnostics

Diagnostic exports contain application/OS versions, masked device identifiers,
firmware, certificate fingerprint suffix, endpoint latency, device counts,
parser warnings, database schema, data coverage, and sanitized samples.

Exports never contain credentials, authorization headers, cookies, tokens,
complete serials, MAC addresses, the Windows username, or unrelated local paths.
An automated scan runs before a ZIP is finalized and aborts on suspicious data.

