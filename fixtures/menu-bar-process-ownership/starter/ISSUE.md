# Menu-bar process ownership

The menu-bar controller must identify the server's own PID before offering process management. select_server_pid(owners, health_body) takes the numeric listener PIDs and a JSON health response. A valid response has status healthy or loading, keys default_model, engine_pool and mcp, and a positive integer pid. Return that PID only if it appears in owners. Never select the first listener merely because some health response is healthy. Reject missing/malformed/unrelated responses and booleans masquerading as integers by returning None. Do not send signals or adopt any process; this function only validates identity.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
