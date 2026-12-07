# Secrets and developer setup

The Camunda cluster credentials are kept in the repository **encrypted** with [sops](https://github.com/getsops/sops), as `workers/credentials.enc.env`. Only the people listed in `.sops.yaml` can decrypt them. The decrypted `workers/credentials.env` is gitignored and must never be committed.

If you only want to run the code against a local Camunda, you do not need any secrets: use `CAMUNDA_ENV=local` (see the README).

## How it fits together

| File | Committed? | Contains |
| --- | --- | --- |
| `.sops.yaml` | yes | Public keys of everyone who may decrypt |
| `workers/credentials.enc.env` | yes | Cluster settings, values encrypted |
| `workers/credentials.env` | **no** (gitignored) | Decrypted copy used by the workers |
| `workers/credentials.env.example` | yes | Template listing the variable names |
| `workers/local.env` | yes | Local Camunda settings, no secrets |

`workers/camunda_config.py` loads `credentials.env` when `CAMUNDA_ENV=cloud` (the default) and `local.env` when `CAMUNDA_ENV=local`. Variables already set in your shell win over the file.

## Getting set up (developers)

The supported setup is the Nix dev shell, on macOS, Linux, or Windows through WSL2. It provides Python 3.12, sops, age, ssh-to-age, make and gitleaks, and creates `workers/.venv` for you.

1. Install Nix (with flakes enabled), e.g. the [Determinate Systems installer](https://determinate.systems/nix-installer/). On Windows, install WSL2 with Ubuntu first and do everything inside it.
2. Optional: install [direnv](https://direnv.net/) and run `direnv allow` once in the repo. The shell then loads whenever you `cd` in. Without direnv, run `nix develop` in the repo root.
3. Send your SSH public key to whoever maintains `.sops.yaml`:

   ```bash
   cut -d' ' -f1-2 ~/.ssh/id_ed25519.pub
   ```

   No ed25519 key yet? Create one with `ssh-keygen -t ed25519`. RSA keys also work with sops but ed25519 is preferred.
4. Once your key has been added and `credentials.enc.env` re-encrypted (below), pull and run:

   ```bash
   make decrypt
   ```

   sops finds your private key at `~/.ssh/id_ed25519` automatically. If it lives elsewhere, set `SOPS_AGE_SSH_PRIVATE_KEY_FILE`. If the key has a passphrase, sops asks for it in the terminal. If you would rather not use your SSH key, create a separate age key (`age-keygen -o ~/.config/sops/age/keys.txt`) and send the `age1...` public key it prints instead.

Re-run `make decrypt` whenever `credentials.enc.env` changes.

## Maintaining the encrypted file

All commands run from the repo root inside the Nix shell.

**Create or replace it** from a plaintext file that lives *outside* the repository:

```bash
sops encrypt --filename-override workers/credentials.enc.env --output workers/credentials.enc.env /path/outside/repo/credentials.env
```

`--filename-override` makes sops apply the `.sops.yaml` rule for that path. Then delete the plaintext copy and commit `workers/credentials.enc.env`.

**Edit values** in place (opens `$EDITOR` on a decrypted temporary copy):

```bash
sops edit workers/credentials.enc.env
```

**Add or remove a person**: edit the comma-separated `age:` line in `.sops.yaml` (SSH `ssh-ed25519 ...` or `age1...` keys), then:

```bash
sops updatekeys workers/credentials.enc.env
```

Commit both files. Removing someone stops them decrypting future versions, but they may still have the old secret, so also rotate the client secret in the Console and `sops edit` the new value in.

## Safety nets

- `.gitignore` ignores `workers/credentials.env` and every other `workers/*.env`, except the example, `local.env` and the encrypted file.
- `.gitattributes` stops git changing line endings in `*.enc.env`, which would break the sops integrity check.
- Optional pre-commit secret scan: `pip install pre-commit && pre-commit install` enables gitleaks (`.pre-commit-config.yaml`). Inside the Nix shell you can also run `gitleaks git --staged` by hand.
- If a secret is ever committed in plain text, treat it as leaked: rotate it in the Console first, then clean the history.
