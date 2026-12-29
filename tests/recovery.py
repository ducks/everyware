import hashlib
import io
import os
import subprocess as sp
from pathlib import Path

from archive import pack, unpack


def roundtrip(root, peer):
    os.environ["GNUPGHOME"] = str(root / "gnupg")
    Path(os.environ["GNUPGHOME"]).mkdir(mode=0o700)
    sp.run(["gpg", "--batch", "--passphrase", "", "--quick-generate-key",
            "Everyware disposable lab", "rsa2048", "encrypt", "1d"], check=True)
    listing = sp.check_output(["gpg", "--with-colons", "--list-keys"], text=True)
    recipient = next(row.split(":")[9] for row in listing.splitlines() if row.startswith("fpr:"))
    archive = root / "export.gpg"
    with sp.Popen(["scripts/vault", "seal", recipient, archive], stdin=sp.PIPE) as proc:
        pack(peer, proc.stdin)
        proc.stdin.close()
        assert proc.wait() == 0
    encrypted = archive.read_bytes()
    assert (peer / "data/secrets/transport_keypair").read_bytes() not in encrypted
    digest = hashlib.sha256(encrypted).hexdigest()
    assert sp.run(["scripts/vault", "open", archive, "0" * 64], stdout=sp.DEVNULL).returncode
    restored = root / "restored"
    restored.mkdir()
    with sp.Popen(["scripts/vault", "open", archive, digest], stdout=sp.PIPE) as proc:
        unpack(restored, proc.stdout)
        proc.stdout.read()
        assert proc.wait() == 0
    for name in ("data", "config"):
        for entry in (peer / name).rglob("*"):
            if entry.is_file():
                assert entry.read_bytes() == (restored / entry.relative_to(peer)).read_bytes()
    try:
        unpack(restored, io.BytesIO())
    except ValueError:
        pass
    else:
        raise AssertionError("accepted occupied restore target")
    sp.run(["gpgconf", "--kill", "gpg-agent"], check=True)
    return restored
