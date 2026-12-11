# Local diagnostic receiver

Run `./start-macos.command` on macOS or `start-windows.cmd` on Windows. The first run creates a private receiver identity, token and TLS certificate under `~/.diagnostic-log/diagnostic_receiver`; subsequent runs preserve the existing identity. OpenSSL 3+ and Python 3 are required. The server discovers its current LAN address without embedding an IP in the app and stores encrypted logs by application and BUG number. Never commit private keys or plaintext tokens.
