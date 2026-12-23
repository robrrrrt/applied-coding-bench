# FSEvents subtree rescan

apply_event(root, index, relative_path, flags) updates a file-content index from a recorded FSEvents event. Index keys are root-relative POSIX paths and values are UTF-8 file contents. When flags includes MustScanSubDirs (bit 1), reconcile the entire affected subtree: add/refresh nested regular files and remove vanished files. A deleted subtree still removes old entries. Other paths retain their prior values; directory a must not affect sibling ab. For ordinary events update/remove that one regular file. Never follow symlinks outside the root; symlinks are excluded. Return a new dictionary without mutating the supplied index. Inputs use relative paths without '..'.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
