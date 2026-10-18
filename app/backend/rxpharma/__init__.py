"""RxPharma backend — the single source of business logic.

Frozen logical architecture (stack-independent) implemented in Python:
  contracts  <-  kernel  <-  contexts/<name>  <-  adapters  <-  api (composition root)

Event-sourced core, CQRS at the IPC boundary, per-context modules, ports/adapters,
offline-first (localhost only). Dependencies point inward only.
"""

# What a phone (or another PC) checks before working with this server. Raise
# API_LEVEL when the device-facing API changes; raise MIN_DEVICE_API when an older
# phone app could no longer work safely with this server.
APP_VERSION = "0.1.0"
API_LEVEL = 1
MIN_DEVICE_API = 1
