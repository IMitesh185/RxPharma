# Shop Network Access

The default binding is `127.0.0.1`. The local desktop does not need a token.
Do not expose this service to the public internet. A shop passcode grants shop-wide
access; it is not staff-level authorization.

## Phones (paired devices)

Phones used as scanners are paired; they never use the shop passcode.

1. On the shop PC, allow phones: `POST /network {"enabled": true}` (from Settings).
   This must come from the PC itself (127.0.0.1). It starts a second listener on the
   shop network, HTTPS only, on port 8766 (`RXPHARMA_LAN_PORT`). The loopback
   listener for the PC's own screen is unchanged.
2. On first use the server creates its own certificate in `tls/` (`RXPHARMA_TLS_DIR`).
   The private key is encrypted; its passphrase is sealed with DPAPI for the Windows
   account running the backend. Keep the folder readable only by that account.
3. Start pairing from a shop PC: `POST /devices/pairing`. The QR it returns carries
   the server's addresses, the SHA-256 of its certificate and a one-time code that
   expires after two minutes. The phone trusts the server only if the certificate it
   is shown matches that fingerprint.
4. The phone sends the code to `POST /pair` (the only public endpoint besides health,
   login and the capture page; attempts are rate limited) and receives a device key
   once. Only a SHA-256 of the key is stored (`sys_devices`), never in the event log.
5. Every request from the phone carries `Authorization: Device <key>`. The server
   attributes each command to that device and its owner, ignoring any actor or
   device the request names, and limits phones to scanner work
   (`kernel/devices.py`: `SCANNER_COMMANDS`, `SCANNER_QUERIES`, `SCANNER_PATHS`).
6. Remove a lost phone from a shop PC: `POST /devices/{id}/revoke`. Its key stops
   working immediately. Pairing and removal are recorded as `DevicePaired` /
   `DeviceRevoked` events, without the key.

Device keys survive a backend restart; passcode tokens do not.

Stations (`kernel/stations.py`, `api/station_api.py`): the QR names the station a phone
is for and `/pair` binds the device to it (`sys_station_links`). A phone's station is
read from that binding, never from the request, so it can only scan for, and follow
`station:<id>` notices of, its own station. Setting a screen's state, collecting and
acknowledging scans, and listing stations are for a shop PC only (loopback, or a
`station`-scope device); a phone is refused with 403. A phone's scan is only ever a
*proposal* on the screen's bill or an *answer* on the Counter: nothing reaches stock
without a person. Mat photos are limited to 40 MB, slot crops and the mat sheet are kept
for 24 h (20 mats) under `RXPHARMA_MATS_DIR`, and strip photos hold no patient data.
Trial logging (`meta.trial`) is opt-in on the phone.

While phones are allowed, the server also announces itself on the shop network as
`_rxpharma._tcp` (mDNS) with the first 16 hex characters of its certificate
fingerprint, so a phone can find it again after the PC's address changes. Trust
still comes only from the full fingerprint pin. Set `RXPHARMA_MDNS=0` to turn the
announcement off.

Windows Firewall must allow inbound TCP on the phone port. The rule covers every
network profile (shop routers are usually classed Public) but only the PC's own
subnet (`remoteip=localsubnet`); the pinned TLS certificate and device tokens still
guard the port. `GET /network` reports whether the rule `RxPharma phones` exists, and
`POST /network/firewall` (from the shop PC) asks Windows to add it with one
administrator prompt.

`GET /health` is also the version handshake: it reports the server's `api` level
and the lowest phone API it accepts (`minDeviceApi`). A phone that sends
`X-RxPharma-Device-Api` below that is refused with 426 and told to update.

## Passcode access (capture trial page)

For a phone capture station on the shop LAN:

1. Set the shop passcode locally with `.venv\Scripts\python.exe -m rxpharma.tools.access_cli`.
   Enter it directly into that terminal, never into chat or a command argument.
2. Provision a TLS certificate for the shop server's hostname, trusted by the client.
   Keep its private key readable only by the account running the backend.
3. Set `RXPHARMA_TLS_CERT` and `RXPHARMA_TLS_KEY` to the certificate and key paths.
4. Set `RXPHARMA_HOST` to the shop LAN interface and start
   `.venv\Scripts\python.exe -m rxpharma.api.main`.
5. Visit `https://<shop-hostname>:8765/capture` and sign in.

The entry point refuses LAN binding without TLS configuration. The API also refuses
unencrypted remote requests, except the non-sensitive health check. Forwarded
client headers are not trusted by the entry point. Do not enable proxy-header
trust without reviewing the localhost trust boundary.

All data, commands, image uploads, exports and operational triggers require a valid
Bearer token from remote clients. Only health, login and capture markup are public.
Tokens expire after 12 hours, are revoked by `POST /auth/logout`, and are discarded
on server restart. Login attempts are rate limited. Passcodes are salted hashes;
they are not stored in the business event log.

TLS setup and client certificate trust must be verified on the actual shop network.
The automated API tests do not certify the installed certificate or firewall.