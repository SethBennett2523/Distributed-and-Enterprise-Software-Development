{
  description = "DaESD Camunda workers: Python dev shell with sops for secrets";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = { self, nixpkgs }:
    let
      systems = [ "aarch64-darwin" "x86_64-linux" "aarch64-linux" ];
      forAllSystems = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      devShells = forAllSystems (pkgs: {
        default = pkgs.mkShell {
          packages = [
            pkgs.python312
            pkgs.sops
            pkgs.age
            pkgs.ssh-to-age
            pkgs.gnumake
            pkgs.gitleaks
          ];
          # Docker / docker compose for the local Camunda are not provided here:
          # use your system's Docker Desktop, Docker Engine or Podman.

          shellHook = ''
            ${pkgs.lib.optionalString pkgs.stdenv.isLinux ''
              # pip wheels (pydantic-core) need libstdc++ and zlib on NixOS.
              export LD_LIBRARY_PATH="${pkgs.lib.makeLibraryPath [ pkgs.stdenv.cc.cc.lib pkgs.zlib ]}''${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
            ''}
            repo_root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
            venv="$repo_root/workers/.venv"
            req="$repo_root/workers/requirements.txt"

            if [ ! -x "$venv/bin/python" ] || ! "$venv/bin/python" -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))' 2>/dev/null; then
              echo "Creating workers/.venv with $(python3 --version)"
              rm -rf "$venv"
              python3 -m venv "$venv"
            fi
            source "$venv/bin/activate"

            # Reinstall only when requirements.txt changes.
            req_hash="$(sha256sum "$req" | cut -d' ' -f1)"
            if [ "$(cat "$venv/.requirements.sha256" 2>/dev/null)" != "$req_hash" ]; then
              echo "Installing workers/requirements.txt"
              pip install --quiet --disable-pip-version-check -r "$req" \
                && echo "$req_hash" > "$venv/.requirements.sha256"
            fi

            if [ ! -f "$repo_root/workers/credentials.env" ]; then
              echo "No workers/credentials.env: run 'make decrypt' for the cloud cluster, or use CAMUNDA_ENV=local."
            fi
          '';
        };
      });
    };
}
