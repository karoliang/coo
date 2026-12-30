# Mailbox protocol

Seats and loops talk through plain files, so any agent that can read a directory can take part and nothing depends on a chat session being alive.

- Location: `<mailbox_root>/<seat>/inbox/<timestamp>-<from>-<subject>.md`. A seat is `cto` or a repo's CEO seat.
- Header lines, then a blank line, then the body: `from`, `to`, `type` (`decision`, `info`, `rework`, `stamp`), `subject`.
- Write atomically (temp file, then rename). `tools/coo-mail.py send` does this.
- Reading moves a file to `<seat>/read/`. Nothing is deleted.
- One message per decision. No acknowledgements: only a decision gets a reply.
- Hub and spoke. Repos talk to their CEO or the CTO, never to each other. A cross-repo need is a ticket in the target repo with four lines: ask, why, done-when, link back.
- Bodies link the issue or PR; they never copy its context. Keep a message to 10 lines.
- Long bodies go by file, never inline in a shell command (backticks and `$()` in a body get executed).
- Loops write notes too: `spec-proposed-N`, `rework-stuck-N`, `autofill-failed-N` land in the repo's CEO inbox.
- A live nudge (terminal send) is optional and never the record. The record is the file, or an issue comment plus label.
