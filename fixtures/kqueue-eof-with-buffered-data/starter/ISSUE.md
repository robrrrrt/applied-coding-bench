# kqueue EOF with buffered data

read_to_eof(sock, timeout=2) owns no socket but must return all bytes until the peer has closed its writing side. Use a kqueue read filter and nonblocking I/O; an EV_EOF notification can accompany unread buffered bytes and must not discard them. Keep the caller's socket open and restore its original timeout/blocking mode on return or error. Raise TimeoutError if EOF has not arrived by the deadline. A successful empty stream returns empty bytes.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
