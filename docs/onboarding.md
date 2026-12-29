# Connect to your Everyware peer

Everyware keeps your Freenet peer running while your computer is offline.
You use a private SSH tunnel to open its dashboard and apps on your own device.
Closing the tunnel leaves the peer running.

This guide is for invited Linux users with a dedicated peer. If you already set up this device, skip to [Connect again](#connect-again).

## Before you start

Ask your Everyware contact for a verified copy of the standalone
`everyware` script, your assigned account and server address. Agree on
a second channel for confirming the server fingerprint and the script
checksum, such as a call with your known contact.

Use a trusted single-user computer with Python 3.10 or later, OpenSSH
client tools and GNU install. The tunnel makes the full Freenet API
available to local processes. The host administrator can also access the
peer and its data. Keep your personal signing keys on your own device.

## 1. Install Connect

In a terminal, change to the folder containing the script you received.
Check the script against the checksum your contact supplied separately
before installing it. If you already have Connect, check its help first
and skip installation if it supports `setup`.

```sh
sha256sum everyware
```

Once the checksum matches, run

```sh
install -Dm755 everyware "$HOME/.local/bin/everyware"
"$HOME/.local/bin/everyware" setup --help
```

The examples use the full path so they work without changing your shell settings.
Keep this terminal open for the rest of setup.

## 2. Set up this device

Ask your contact for a private invitation when ready. It expires after
15 minutes. Anyone with the invitation can claim the peer. Keep it out
of shell commands, screenshots, tickets and chat logs.

```sh
"$HOME/.local/bin/everyware" setup
```

1. Paste the entire invitation at the hidden prompt and press Enter.
2. Check the displayed account, server address and ED25519 fingerprint
   with your contact over the second channel. Stop if anything differs.
3. Confirm with **y** and choose a passphrase for your new SSH key.

Setup registers the public key and pins the server key. The private key
stays on this computer. Your local files are `identity`, `identity.pub`,
`known_hosts` and `config.json` under `~/.config/everyware/` or
`$XDG_CONFIG_HOME/everyware/`. Keep them private. If setup is interrupted,
keep those files and ask your contact to verify the grant before retrying.
Setup will not overwrite an existing profile.

## Connect again

You can run `"$HOME/.local/bin/everyware" doctor` to check your local
tools and profile without contacting the server. To test the connection
and immediately close it, run `"$HOME/.local/bin/everyware" connect --check`.

```sh
"$HOME/.local/bin/everyware" connect
```

Enter your device key passphrase if prompted.

Wait for **Connected to Everyware at http://127.0.0.1:7509/**.
Keep the terminal open. Visit [your dashboard](http://127.0.0.1:7509/)
in a separate browser profile. Check for peer connections, then try
opening Atlas from the dashboard. A new peer may need time to connect.
You can complete this check without publishing anything.

If the tunnel drops, leave the terminal open. Connect retries automatically
up to ten times. Your app may need to refresh after reconnection. For a
passphrase-protected key, load it into your SSH agent before connecting.
Retries cannot prompt for a passphrase while the app owns the terminal.
If access is denied, the host key changes or retries run out, Connect exits
and stops the app. The initial connection and `--check` are single attempts.

To disconnect, close your app tabs and press **Ctrl-C** in the terminal.

### Open a terminal app

You can also open a local app and its tunnel together. Close the previous
tunnel first. If you have installed Tributary and riverctl, try

```sh
"$HOME/.local/bin/everyware" connect tributary --doctor --probe
```

This checks connectivity without opening your rooms. To start the client,
run `"$HOME/.local/bin/everyware" connect tributary`. Check the displayed
River profile and endpoint before confirming. Quitting the client closes
the tunnel. See [Run a local app](../README.md#run-a-local-app) for other
commands and ports.

## If something goes wrong

| What you see | What to do |
|---|---|
| Invitation expired or already used | Ask your contact to verify enrollment and issue a replacement if necessary. |
| Permission denied (publickey) | Check your device key fingerprint and account with your contact. |
| Host key verification failed or changed | Stop and verify the assigned IP and server fingerprint independently. Keep the old entry until the change is explained. |
| Address already in use | Stop your earlier tunnel or append `--port 17509` to the Connect command and visit [the alternate dashboard](http://127.0.0.1:17509/). |
| Tunnel dropped after changing networks | Run the connection block again. If SSH times out, check that your network permits outbound TCP 22. |
| Dashboard check failed | Ask your contact to check peer health. Keep the API private. |

For help, send your customer ID, the time with time zone, and the short
error message. Leave out private keys, passphrases, app content and raw
diagnostics. If your device or key is lost, ask for **immediate revocation**
through your agreed contact channel. Repeat setup with a new key after
revocation. Rotating the SSH key does not replace app credentials.

## Moving away

Before closing the peer, request an encrypted export and agree on downtime,
a verified recipient key and a deletion schedule. The export stops the peer
and includes its identity and sensitive node state. Back up browser data
and personal signing keys separately. Keep the original peer offline while
testing the restore, then confirm the transfer before authorizing deletion.
Deleting a peer cannot recall content already published to Freenet.
