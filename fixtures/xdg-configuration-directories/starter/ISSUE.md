# XDG configuration directories

config_paths(environment, home) returns configuration search directories in precedence order. Use XDG_CONFIG_HOME when nonempty and absolute, otherwise home/.config. Follow it with the colon-separated XDG_CONFIG_DIRS, default /etc/xdg when absent or empty. Ignore empty and relative entries in an explicitly provided list, preserving absolute entries in their original order. An explicit list containing no valid entries contributes none. Do not expand ~ or resolve paths against the current directory. Do not mutate the environment. Treat these as POSIX paths even when host tooling differs.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
