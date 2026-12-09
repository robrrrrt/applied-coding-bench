# Linux edge-triggered epoll

EdgeReader(sock) registers a nonblocking socket with EPOLLIN | EPOLLET. read_ready(timeout) waits for readiness and returns all bytes currently available, draining until EAGAIN or EOF. A single edge can cover more than one receive buffer; do not wait for a second edge before draining it. When no event arrives return empty bytes. Keep the socket open and restore its original timeout when close() closes the epoll object. Exercise real Linux epoll; do not switch to level-triggering.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
