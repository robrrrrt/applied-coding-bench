# Repeated hour at DST transition

to_utc(local_iso, zone, fold) receives a naive local ISO datetime, IANA zone name and fold 0 or 1. Return an aware UTC datetime representing that occurrence. At an autumn repeated hour, fold distinguishes the earlier and later instant. Outside an ambiguous hour, fold=1 must not artificially add an hour. Keep microseconds. Inputs exclude nonexistent spring-forward local times.

Repair the implementation and add regression tests. Keep the public API and existing supported behavior. No third-party Python packages are required.
