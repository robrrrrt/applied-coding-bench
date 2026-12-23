# Windows path classification

classify(path) classifies Windows path syntax, independently of the host OS. Return one of device, unc, drive-absolute, drive-relative, root-relative, relative. Device prefixes are two separators then ? or . then a separator. Two initial separators otherwise indicate UNC. A letter and colon with a following separator is drive-absolute; without that separator it is drive-relative (including C:). A single initial separator is root-relative. Treat slash and backslash as separators. This is classification, not validation or path resolution; do not check filesystem existence.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
