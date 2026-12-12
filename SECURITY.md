# Security

OmniSave runs on your own computer. It has no server, stores no passwords and sends nothing anywhere
unless you connect Claude, in which case Claude receives the results of the tools it calls.

## Reporting a problem

Please report security issues privately with **Report a vulnerability** on this repository's
**Security** tab, not in a public issue. Include what you found, how to reproduce it, and which
version or commit you used. You should get a first reply within a week.

## What counts

- Anything that could send a user's saves, cookies or session anywhere they didn't choose
- The extension asking for more than `activeTab` and `scripting`, or running when not clicked
- The MCP server or `omnisave serve` writing files outside `OMNISAVE_DATA`, or reading files other than that folder and the exports you import
- `omnisave serve` answering anything other than `127.0.0.1`

Only the latest release is supported.
