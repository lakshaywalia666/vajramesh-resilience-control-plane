from __future__ import annotations

import argparse
import json
from pathlib import Path

from .verification import VerificationError, verify_evidence


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify signed VajraMesh supply-chain evidence")
    parser.add_argument("--attestation", required=True, type=Path)
    parser.add_argument("--sbom", required=True, type=Path)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--public-key", required=True, type=Path)
    parser.add_argument("--cosign", required=True, type=Path)
    parser.add_argument("--live-digest")
    args = parser.parse_args()
    try:
        event = verify_evidence(
            attestation_path=args.attestation,
            sbom_path=args.sbom,
            bundle_path=args.bundle,
            public_key_path=args.public_key,
            cosign_path=args.cosign,
            live_digest=args.live_digest,
        )
    except VerificationError as exc:
        parser.exit(1, f"verification failed: {exc}\n")
    print(json.dumps(event, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
