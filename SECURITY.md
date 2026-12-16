# Security policy

InkSlab processes untrusted font binaries with Python font parsers.  It is a
research tool, not a sandbox.  Please do not run it with elevated privileges on
untrusted input.

## Supported versions

| Version | Security support |
|---|---|
| 0.1.x | current release line |

## Reporting a vulnerability

Do not open a public issue for a suspected vulnerability.  Use the repository's
GitHub **Security → Report a vulnerability** channel if it is enabled, or
contact the maintainer privately using the contact method on their GitHub
profile.  Include:

- the affected version / commit;
- the input file format and, if safe to share, a minimal reproducer;
- a description of the impact and the steps to reproduce;
- any suggested mitigation.

Please allow time for a fix before public disclosure.  If you cannot share the
input font, describe the table or outline condition that triggers the problem.

## Scope

Potential concerns include malformed TrueType tables, maliciously large glyph
counts, path-operation resource exhaustion, and report files written to
unexpected locations.  The project does not provide network services and does
not execute font bytecode or hinting programs; it removes hinting from the
generated output.
