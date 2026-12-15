# Security Policy

## Status

AgentTrust Protocol is an alpha MVP with **simulated escrow — no real money
moves through this code**. Known limitations (verifier sandboxing, key
custody in demo interfaces, unauthenticated REST API, tamper-evident rather
than tamper-proof logs) are documented in
[docs/THREAT_MODEL.md](docs/THREAT_MODEL.md). Please read it before deploying
anything based on this code.

## Reporting a vulnerability

Please report suspected vulnerabilities privately to the repository owner
through GitHub's private vulnerability reporting (Security tab → "Report a
vulnerability") rather than opening a public issue. Include:

- A description of the issue and its impact
- Steps to reproduce, ideally with a failing test
- The commit/version you tested

You should receive an acknowledgement within a few days. Please allow time
for a fix before public disclosure.

## Scope notes

- Demo-only behaviors labelled as such (server-generated keys returned once,
  simulated faucet) are known limitations, not vulnerabilities — but
  reports that they can be triggered outside demo contexts are welcome.
- Never commit real API keys, private keys, or credentials to this repo.
  If you find one, report it privately immediately.
