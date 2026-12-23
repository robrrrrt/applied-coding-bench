# Port persistence

The service returns to its old port after restart. Service(settings_path) owns an offline JSON configuration with a port and unrelated settings. start() binds an HTTP server to 127.0.0.1 using the saved port and returns the actual port; port 0 asks the OS to allocate one. change_port(port) must persist only that field, update the active configuration and, if currently running, stop and restart on the new port. When stopped it must remain stopped. A newly created Service must use the persisted value. stop() closes the listener and joins its server thread. Preserve unrelated JSON settings. Use only loopback networking.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
