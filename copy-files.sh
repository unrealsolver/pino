#!/usr/bin/bash
set -euo pipefail

repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

# Upload normalized event covers as the remote media directory owner.
rsync -rtO --info=progress2 --stats \
  --chmod=D2775,F664 \
  --include='*/' --include='*.webp' --exclude='*' \
  -e 'ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=10' \
  "$repo_dir/.pino/media/" pino-deploy@based.lt:/var/lib/pino/media/
