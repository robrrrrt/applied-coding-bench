# Linux rename event handling

RenameIndex(initial) maintains path -> file identity from recorded inotify moves. feed(events) accepts tuples (kind, cookie, path, identity), with kind from or to. A from removes that path immediately and retains its identity by cookie. A matching to moves that identity to its destination; an unmatched to uses the supplied identity for an incoming file. Events from different cookies can interleave and matching pairs can span feed calls. flush() forgets unmatched departures; they remain removed. Do not match by adjacency. The visible mapping is index.files. Initial input must not be mutated.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
