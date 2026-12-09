# 3. Safety and secrets

## Secrets never go in Git

- API keys, API secrets, wallet private keys, seed phrases and passwords live **only** in an environment file on the
  machine that runs the bot, readable only by its owner (`chmod 600`).
- `.env` and `*.env` are in `.gitignore`. `.env.example` shows the variable **names** with empty values.
- Type secrets in with a hidden prompt rather than pasting them into a command (which shell history keeps). For
  example:

  ```bash
  sudo install -d -m 700 /etc/trading-bot && (umask 077; read -rp "Client ID: " id; read -rsp "Client secret: " s; echo; printf "DERIBIT_CLIENT_ID=%s\nDERIBIT_CLIENT_SECRET=%s\n" "$id" "$s" | sudo tee /etc/trading-bot/basis-carry.env >/dev/null)
  ```

- If a secret is ever committed, **rotate it immediately**. Deleting the commit isn't enough, because copies and
  forks keep it.

## Keys with the least power

- **Trade-only:** no withdrawal or transfer permission.
- **IP allowlist:** only your server's address, where the venue supports it.
- **Testnet keys for testnet.** Use a separate account and separate keys for real money.
- On self-custody venues (for example Hyperliquid), use an **API wallet** that can trade but not withdraw. Never put
  your main wallet's key on a server.

## Code-level guards in the example bot

- The exchange client **refuses any base URL except the testnet**. Going live is a deliberate code change.
- Error messages never include request parameters, which might carry identifiers.
- A file lock stops the cycle, the drill and the kill switch from running at the same time.
- Every cycle reconciles its own records against the exchange, and halts on any mismatch.

## Before you share your own fork

Search for and remove: server IP addresses, home-directory paths, usernames, email addresses, account IDs and any
`.env` files. A quick check:

```bash
git grep -nIE "BEGIN [A-Z ]*PRIVATE KEY|api[_-]?secret|seed phrase|[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}"
```
