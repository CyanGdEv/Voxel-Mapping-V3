# Automatic per-park OS source reuse

Use a dedicated private machine or a private repository with a trusted self-hosted runner, only if your OS licence permits persistent storage. Do not use GitHub's shared cache for premium OS layers. The public repository's hosted export remains uncached for premium layers.

Set OS_DATA_HUB_API_KEY and OS_WORLD_EXPORT_PASSPHRASE in the environment. Optionally configure OS_SOURCE_CACHE_PASSPHRASE separately. Never place secrets on the command line.

```sh
python -m tools.run_encrypted_os_park --park alton-towers --encrypted output/alton-01.zip.enc --os-cache-dir /private/voxel-os-cache --authorised-cache-retention
python -m tools.run_encrypted_os_park --park alton-towers --encrypted output/alton-02.zip.enc --os-cache-dir /private/voxel-os-cache --authorised-cache-retention
```

MasterMap and NGD are stored independently, authenticated and encrypted, keyed by park and exact bounds. Complete valid cache hits make zero API requests for that source. Incomplete NGD is acquired fresh on the next run; MasterMap can still be reused. A hit never extends original acquisition age. Default expiry is seven days; choose a shorter period when required by your licence, or force refresh with --refresh-os-cache. Delete expired cache files according to your retention policy. Other evidence remains fresh unless the separate public elevation cache is configured. The native build and verification are not bypassed. If a source is missing, invalid, or expired, a fresh acquisition requires the API credential. No full-park speed or savings benchmark has yet been performed.

The optional private workflow requires a private repository, an isolated trusted self-hosted runner labelled voxel-private, a repository variable VOXEL_OS_CACHE_DIR naming persistent authorised storage outside the checkout, and the existing secrets. The public repository cannot run that job.
